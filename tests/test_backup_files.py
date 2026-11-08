import json
from pathlib import Path
import subprocess
import pytest
from scripts.backup_files import backup


def test_backup_streams_copy_preserves_versions_and_verifies(tmp_path):
    source=tmp_path/'uploads';source.mkdir();(source/'large.pdf').write_bytes(b'original')
    state=tmp_path/'state.json';calls=[]
    result=backup(source,'crypt:backups',state,run=lambda cmd,**kw:calls.append(cmd))
    assert result['ok'] and result['phase']=='verified'
    assert [x[1] for x in calls]==['copy','cryptcheck']
    assert '--backup-dir' in calls[0] and '--one-way' in calls[1]
    assert all('sync' not in cmd and 'delete' not in cmd for cmd in calls)
    assert list(source.iterdir())==[source/'large.pdf']
    assert json.loads(state.read_text())['ok']


@pytest.mark.parametrize('fail_at',[1,2])
def test_failed_copy_or_integrity_check_is_never_success(tmp_path,fail_at):
    source=tmp_path/'uploads';source.mkdir();calls=[];state=tmp_path/'state.json'
    def run(cmd,**kw):
        calls.append(cmd)
        if len(calls)==fail_at:raise subprocess.CalledProcessError(1,cmd)
    with pytest.raises(subprocess.CalledProcessError):backup(source,'crypt:backups',state,run=run)
    result=json.loads(state.read_text())
    assert not result['ok'] and result['phase']=='failed'
    assert len(calls)==fail_at


def test_refuses_root_and_status_inside_uploads(tmp_path):
    with pytest.raises(ValueError):backup(Path(tmp_path.anchor),'crypt:backups',tmp_path/'status')
    with pytest.raises(ValueError):backup(tmp_path,'crypt:backups',tmp_path/'status')


def test_unencrypted_remote_uses_content_verification(tmp_path):
    source=tmp_path/'uploads';source.mkdir();calls=[]
    backup(source,'remote:backups',tmp_path/'status',encrypted=False,run=lambda cmd,**kw:calls.append(cmd))
    assert calls[-1][1]=='check' and '--download' in calls[-1]
