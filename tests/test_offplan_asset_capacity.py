"""Disk reserve is enforced before any source request or database mutation."""
from types import SimpleNamespace
import uuid
import pytest
import offplan_assets as assets


def test_low_disk_refuses_download_before_external_request(monkeypatch,tmp_path):
    monkeypatch.setenv('FILE_STORAGE_PATH',str(tmp_path))
    monkeypatch.setattr(assets.shutil,'disk_usage',lambda _:SimpleNamespace(free=assets.MIN_FREE-1))
    def unexpected(*args,**kwargs):
        pytest.fail('Low disk must not fetch a file or mutate the database')
    monkeypatch.setattr(assets.requests,'get',unexpected)
    monkeypatch.setattr(assets,'connection',unexpected)
    url='https://reelly-backend.s3.amazonaws.com/capacity-fixture.png'
    with pytest.raises(RuntimeError,match='catalogue_storage_low'):
        assets.download(str(uuid.uuid4()),assets.asset_key(url),url)
