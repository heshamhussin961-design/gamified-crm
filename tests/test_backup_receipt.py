"""Run the scheduled backup CLI against a fixture directory with no live services."""

import gzip
import json
import os
from pathlib import Path
import random
import shutil
import subprocess

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'backup.sh'
BASH = shutil.which('bash')
if os.name == 'nt':
    git_bash = Path(os.environ.get('PROGRAMFILES', 'C:/Program Files')) / 'Git/bin/bash.exe'
    BASH = str(git_bash) if git_bash.is_file() else None
pytestmark = pytest.mark.skipif(not BASH, reason='Requires Bash or Git Bash')

DRIVER = r"""
export APP_DIR="$PWD" BACKUP_DIR="$PWD/backups"
printf 'FILE_STORAGE_PATH_HOST="%s"\nBACKUP_UPLOADS_DAY=8\n' "$PWD/uploads" > .env
printf 'BACKUP_REMOTE=%s\nBACKUP_PING_URL=https://example.invalid/ping\n' "$DEST" >> .env
flock() { return 0; }
date() {
    if [ "$1" = '+%F_%H%M' ]; then echo 2026-12-23_0300; else command date "$@"; fi
}
docker() {
    [ "$*" = "exec alsaeb-postgres pg_dumpall -U alsaeb" ] || return 90
    cat dump.sql
    return "$DUMP_STATUS"
}
rclone() {
    printf '%s\n' "$*" >> calls
    return "$REMOTE_STATUS"
}
python3() { return "$FILES_STATUS"; }
curl() { printf '%s\n' "$*" >> pings; }
source ./backup.sh
"""


def run_backup(tmp_path, *, content='valid', **kwargs):
    (tmp_path / SCRIPT.name).write_bytes(SCRIPT.read_bytes().replace(b'\r\n', b'\n'))
    (tmp_path / 'uploads').mkdir(exist_ok=True)
    dump = b'-- PostgreSQL database cluster dump\n'
    if content != 'tiny':
        dump += b'-- ' + random.Random(42).randbytes(24_000).hex().encode() + b'\n'
    if content != 'truncated':
        dump += b'-- PostgreSQL database cluster dump complete\n--\n'
    (tmp_path / 'dump.sql').write_bytes(dump)
    result = subprocess.run(
        [BASH, '--noprofile', '--norc', '-c', DRIVER], cwd=tmp_path,
        env={**os.environ, 'BASH_ENV': '', 'DUMP_STATUS': '0', 'REMOTE_STATUS': '0',
             'FILES_STATUS': '0', 'DEST': 'encrypted:crm', 'BACKUP_KEEP_DAYS': '14',
             'FORCE_UPLOADS': '0', **kwargs},
        capture_output=True, text=True, encoding='utf8', timeout=20,
    )
    receipt = tmp_path / 'uploads/_system/backup_status.json'
    return result, json.loads(receipt.read_text()) if receipt.is_file() else {}


def test_dump_failure_keeps_prior_backups_and_never_calls_rclone(tmp_path):
    folder = tmp_path / 'backups'
    folder.mkdir()
    old = folder / 'db_prior.sql.gz'
    old.write_bytes(b'previous')
    os.utime(old, (1000, 1000))
    result, receipt = run_backup(tmp_path, DUMP_STATUS='2')
    assert result.returncode != 0
    assert list(folder.glob('db_*.sql.gz')) == [old]
    assert old.read_bytes() == b'previous'
    assert not (tmp_path / 'calls').exists()
    assert not receipt['ok'] and receipt['remote'] and receipt['remote_uploaded'] is False
    assert receipt['db_bytes'] == 0 and receipt['copies'] == 1
    assert '/fail' in (tmp_path / 'pings').read_text()


def test_remote_copy_targets_only_validated_dump_and_receipt_is_readable(tmp_path):
    result, receipt = run_backup(tmp_path)
    assert result.returncode == 0, result.stderr
    [archive] = (tmp_path / 'backups').glob('db_*.sql.gz')
    assert gzip.decompress(archive.read_bytes()) == (tmp_path / 'dump.sql').read_bytes()
    assert receipt['db_bytes'] == archive.stat().st_size
    assert receipt['ok'] and receipt['remote'] and receipt['remote_uploaded'] is True
    assert receipt['copies'] == 1
    [cmd] = (tmp_path / 'calls').read_text().splitlines()
    assert archive.name in cmd and '--immutable' in cmd
    assert not list((tmp_path / 'backups').glob('.db_*'))
    assert not list((tmp_path / 'uploads/_system').glob('.backup_status.*'))
    assert '/fail' not in (tmp_path / 'pings').read_text()


@pytest.mark.parametrize('content', ['tiny', 'truncated'])
def test_invalid_dump_is_not_published_even_on_zero_exit(tmp_path, content):
    result, receipt = run_backup(tmp_path, content=content)
    assert result.returncode != 0
    assert not list((tmp_path / 'backups').glob('db_*.sql.gz'))
    assert not (tmp_path / 'calls').exists()
    assert not receipt['ok'] and not receipt['remote_uploaded']
    assert receipt['db_bytes'] == 0 and receipt['copies'] == 0


def test_failed_transfer_retains_local_and_previous_backups(tmp_path):
    folder = tmp_path / 'backups'
    folder.mkdir()
    old = folder / 'uploads_old.tar.gz'
    old.write_bytes(b'previous')
    os.utime(old, (1000, 1000))
    result, receipt = run_backup(tmp_path, REMOTE_STATUS='5')
    assert result.returncode != 0 and old.read_bytes() == b'previous'
    assert receipt['remote'] and not receipt['ok'] and not receipt['remote_uploaded']
    assert receipt['copies'] == 1 and receipt['db_bytes'] >= 10_000


def test_files_failure_is_independent_of_database_receipt(tmp_path):
    result, receipt = run_backup(tmp_path, FORCE_UPLOADS='1', FILES_STATUS='3')
    assert result.returncode != 0
    assert not receipt['ok'] and receipt['remote_uploaded'] is True
    assert '/fail' in (tmp_path / 'pings').read_text()


def test_local_only_is_explicit(tmp_path):
    result, receipt = run_backup(tmp_path, DEST='')
    assert result.returncode == 0 and receipt['ok']
    assert not receipt['remote'] and not receipt['remote_uploaded']
    assert not (tmp_path / 'calls').exists()


def test_same_minute_collision_does_not_replace_or_upload_previous_copy(tmp_path):
    folder = tmp_path / 'backups'
    folder.mkdir()
    existing = folder / 'db_2026-12-23_0300.sql.gz'
    existing.write_bytes(b'previous')
    result, receipt = run_backup(tmp_path)
    assert result.returncode != 0 and existing.read_bytes() == b'previous'
    assert not (tmp_path / 'calls').exists() and not receipt['remote_uploaded']


def test_receipt_publication_failure_blocks_rotation_and_success_ping(tmp_path):
    folder = tmp_path / 'backups'
    folder.mkdir()
    old = folder / 'db_old.sql.gz'
    old.write_bytes(b'previous')
    os.utime(old, (1000, 1000))
    uploads = tmp_path / 'uploads'
    uploads.mkdir()
    (uploads / '_system').write_text('blocked')
    result, _ = run_backup(tmp_path)
    assert result.returncode != 0 and old.read_bytes() == b'previous'
    assert '/fail' in (tmp_path / 'pings').read_text()


def test_bad_destination_cannot_claim_remote_success(tmp_path):
    result, receipt = run_backup(tmp_path, DEST='/tmp/local-copy')
    assert result.returncode != 0 and not receipt['remote_uploaded']
    assert not (tmp_path / 'calls').exists()


def test_success_locks_in_final_count_after_scoped_rotation(tmp_path):
    folder = tmp_path / 'backups'
    nested = folder / 'archive'
    nested.mkdir(parents=True)
    old = folder / 'db_old.sql.gz'
    archived = nested / 'db_keep.sql.gz'
    for item in [old, archived]:
        item.write_bytes(b'previous')
        os.utime(item, (1000, 1000))
    result, receipt = run_backup(tmp_path)
    assert result.returncode == 0 and receipt['copies'] == 1
    assert not old.exists() and archived.read_bytes() == b'previous'
