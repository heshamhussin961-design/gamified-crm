import hashlib
import json
import pytest
from deploy.saas.snapshot import verify_snapshot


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
