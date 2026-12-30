"""Exercise the restore entry point with synthetic backups and a Docker stand-in only."""

import gzip
import os
from pathlib import Path
import shutil
import subprocess

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'restore_test.sh'
BASH = shutil.which('bash')
if os.name == 'nt':
    git_bash = Path(os.environ.get('PROGRAMFILES', 'C:/Program Files')) / 'Git/bin/bash.exe'
    BASH = str(git_bash) if git_bash.is_file() else None
pytestmark = pytest.mark.skipif(not BASH, reason='Requires Bash or Git Bash')
SAMPLE = b"""-- PostgreSQL database cluster dump
CREATE ROLE alsaeb;
ALTER ROLE alsaeb WITH SUPERUSER LOGIN;
CREATE ROLE alsaeb_api;
GRANT alsaeb_api TO alsaeb WITH INHERIT TRUE GRANTED BY alsaeb;
CREATE DATABASE alsaeb;
\\connect alsaeb
CREATE TABLE public.leads(id int);
COPY public.example (content) FROM stdin;
CREATE ROLE alsaeb;
\\.
-- PostgreSQL database cluster dump complete
--
"""

# Bash functions intercept Docker before PATH lookup, including pipelines and cleanup traps.
DRIVER = r"""
export BACKUP_DIR="$PWD/daily backups"
export PG_CONTAINER=production-never-target
flock() { [[ "$FAKE_LOCK" = free ]]; }
docker() {
    # No real daemon or psql. Run the inner shell only after replacing its commands.
    printf '%s\n' "$*" | tr '\n' ' ' >> commands
    [ "$1" = run ] || return 70
    while [ $# -gt 0 ] && [ "$1" != '-c' ]; do shift; done
    shift
    program=$1; shift
    (
        initdb() { printf 'initdb %s\n' "$*" >> inner; }
        pg_ctl() { printf 'pg_ctl %s\n' "$*" >> inner; }
        psql() {
            printf 'psql %s\n' "$*" >> inner
            if [[ " $* " == *' -f - '* ]]; then
                cat > replay
                if [[ "$FAKE_SQL" = fail && " $* " = *' ON_ERROR_STOP=1 '* ]]; then
                    echo SENSITIVE_LINE >&2
                    return 3
                fi
            else
                printf '%s\n' "$FAKE_COUNTS"
            fi
        }
        shift
        set -eu
        eval "$program"
    )
}
source ./restore_test.sh
"""


def run_check(tmp_path, **env):
    backup = tmp_path / 'daily backups' / 'db_2026-12-23_0300.sql.gz'
    backup.parent.mkdir(exist_ok=True)
    if not backup.exists():
        backup.write_bytes(gzip.compress(SAMPLE))
    (tmp_path / SCRIPT.name).write_bytes(SCRIPT.read_bytes().replace(b'\r\n', b'\n'))
    result = subprocess.run(
        [BASH, '--noprofile', '--norc', '-c', DRIVER], cwd=tmp_path,
        env={
            **os.environ, 'BASH_ENV': '', 'FAKE_SQL': 'ok', 'FAKE_LOCK': 'free',
            'FAKE_COUNTS': '120|52|7|10|0|66', **env,
        },
        capture_output=True, text=True, encoding='utf-8', timeout=15,
    )
    log = tmp_path / 'commands'
    return result, log.read_text().splitlines() if log.exists() else []


def test_restore_cluster_isolated_even_when_dump_reconnects(tmp_path):
    result, calls = run_check(tmp_path)
    assert 'production-never-target' not in ' '.join(calls)
    assert result.returncode == 0, result.stderr
    assert calls[0].startswith('run ') and '--network=none' in calls[0]
    assert '--tmpfs' in calls[0] and '--pull=never' in calls[0]
    opts = calls[0].split(' postgres:16-alpine ')[0].split()
    assert not any(x in opts for x in ['-p', '-v', '--volume', '--mount'])
    assert '--rm' in calls[0] and '--user=postgres' in calls[0] and '--read-only' in calls[0]
    assert len(calls) == 1
    assert 'initdb -D /tmp/restore-data -U alsaeb ' in (tmp_path / 'inner').read_text()
    assert (tmp_path / 'replay').read_bytes() == SAMPLE.replace(b'CREATE ROLE alsaeb;\n', b'', 1)


@pytest.mark.parametrize('copies', [0, 2])
def test_inconsistent_bootstrap_role_stops_restore(tmp_path, copies):
    directory = tmp_path / 'daily backups'
    directory.mkdir()
    role = b'CREATE ROLE alsaeb;\n'
    archive = directory / 'db_2026-12-23_0300.sql.gz'
    content = gzip.compress(SAMPLE.replace(role, role * copies, 1))
    archive.write_bytes(content)
    result, _ = run_check(tmp_path)
    assert result.returncode != 0 and 'passed' not in result.stdout
    assert archive.read_bytes() == content


def test_truncated_sql_inside_valid_gzip_never_starts_restore(tmp_path):
    directory = tmp_path / 'daily backups'
    directory.mkdir()
    archive = directory / 'db_2026-12-23_0300.sql.gz'
    content = gzip.compress(SAMPLE.split(b'-- PostgreSQL database cluster dump complete')[0])
    archive.write_bytes(content)
    result, calls = run_check(tmp_path)
    assert result.returncode != 0 and not calls
    assert archive.read_bytes() == content


@pytest.mark.parametrize('counts', ['120|0|7|0|0|66', '120|52|0|0|0|66', '120|52|7|0|0|0', ''])
def test_empty_core_business_records_are_not_a_success(tmp_path, counts):
    result, _ = run_check(tmp_path, FAKE_COUNTS=counts)
    assert result.returncode != 0 and 'passed' not in result.stdout


def test_import_failure_does_not_continue_or_print_sensitive_rows(tmp_path):
    result, _ = run_check(tmp_path, FAKE_SQL='fail')
    assert result.returncode != 0
    assert 'SENSITIVE_LINE' not in result.stderr + result.stdout
    assert (tmp_path / 'inner').read_text().count('psql ') == 1


def test_bad_crc_does_not_fall_back_to_an_older_backup(tmp_path):
    directory = tmp_path / 'daily backups'
    directory.mkdir()
    prior = directory / 'db_2026-12-22_0300.sql.gz'
    prior.write_bytes(gzip.compress(SAMPLE))
    os.utime(prior, (1000, 1000))
    broken = directory / 'db_2026-12-23_0300.sql.gz'
    content = gzip.compress(SAMPLE)[:-4] + b'\x00\x00\x00\x00'
    broken.write_bytes(content)
    result, calls = run_check(tmp_path)
    assert result.returncode != 0 and not calls
    assert broken.read_bytes() == content and gzip.decompress(prior.read_bytes()) == SAMPLE


def test_never_reads_an_unfinished_backup(tmp_path):
    directory = tmp_path / 'daily backups'
    directory.mkdir()
    lock = directory / 'backup.lock'
    lock.touch()
    result, calls = run_check(tmp_path, FAKE_LOCK='busy')
    assert result.returncode != 0 and 'Backup in progress' in result.stderr
    assert lock.exists() and not calls


def test_restore_default_matches_the_scheduler():
    schedule = (SCRIPT.parent / 'backup.sh').read_text(encoding='utf-8')
    expected = 'BACKUP_DIR="${BACKUP_DIR:-/var/backups/alsaeb}"'
    assert expected in schedule and expected in SCRIPT.read_text(encoding='utf-8')
