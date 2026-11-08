import hashlib
import json
import pytest
from deploy.saas.snapshot import verify_snapshot
from deploy.saas import snapshot


def fixture(tmp_path):
    names=['database.dump','roles.sql','uploads.tar','configuration/status.json','source/app.py','ui/index.html']
    hashes={}
    for name in names:
        path=tmp_path/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'synthetic snapshot')
        hashes[name]=hashlib.sha256(path.read_bytes()).hexdigest()
    receipt={'complete':True,'files':hashes};(tmp_path/'receipt.json').write_text(json.dumps(receipt));return receipt


def test_recovery_rejects_modified_database(tmp_path):
    fixture(tmp_path);(tmp_path/'database.dump').write_bytes(b'changed')
    with pytest.raises(ValueError,match='checksum'):verify_snapshot(tmp_path)


def test_recovery_rejects_manifest_path_escape(tmp_path):
    receipt=fixture(tmp_path);receipt['files']['../outside']='invalid';(tmp_path/'receipt.json').write_text(json.dumps(receipt))
    with pytest.raises(ValueError,match='checksum'):verify_snapshot(tmp_path)


def test_recovery_requires_all_components_and_complete_marker(tmp_path):
    receipt=fixture(tmp_path);receipt['complete']=False;(tmp_path/'receipt.json').write_text(json.dumps(receipt))
    with pytest.raises(ValueError,match='incomplete'):verify_snapshot(tmp_path)
    receipt['complete']=True;receipt['files'].pop('uploads.tar');(tmp_path/'receipt.json').write_text(json.dumps(receipt))
    with pytest.raises(ValueError,match='components'):verify_snapshot(tmp_path)


def test_backup_with_missing_runtime_preserves_running_company(monkeypatch,tmp_path):
    instance=tmp_path/'company';instance.mkdir()
    destination=tmp_path/'backup'
    monkeypatch.setattr(snapshot,'state_of',lambda _: (instance,{'app_image':'sha256:'+'a'*64},{}))
    def missing(_image):raise RuntimeError('Runtime unavailable')
    monkeypatch.setattr(snapshot,'retain_image',missing)
    monkeypatch.setattr(snapshot,'run',lambda *_args,**_kwargs:pytest.fail('Services must stay running'))
    with pytest.raises(RuntimeError,match='unavailable'):
        snapshot.backup(instance,destination)
    assert not destination.exists()


def test_recovery_with_missing_runtime_creates_no_partial_target(monkeypatch,tmp_path):
    source=tmp_path/'backup';source.mkdir();receipt=fixture(source)
    state=source/'configuration/status.json';state.write_text(json.dumps({'app_image':'sha256:'+'a'*64}))
    receipt['files']['configuration/status.json']=hashlib.sha256(state.read_bytes()).hexdigest()
    (source/'receipt.json').write_text(json.dumps(receipt))
    def missing(_image):raise RuntimeError('Runtime unavailable')
    monkeypatch.setattr(snapshot,'retain_image',missing)
    target=tmp_path/'recovery-company'
    with pytest.raises(RuntimeError,match='unavailable'):
        snapshot.recover(source,target,18118)
    assert not target.exists()
