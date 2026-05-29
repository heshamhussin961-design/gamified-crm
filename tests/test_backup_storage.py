"""Tests for scripts/backup_storage.py (multi-bucket Supabase Storage backup)."""

import importlib.util
import os
import types
import zipfile

_HERE = os.path.dirname(__file__)
_SCRIPT = os.path.join(_HERE, '..', 'scripts', 'backup_storage.py')


def _load_module():
    spec = importlib.util.spec_from_file_location('backup_storage', _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _FakeStorageBucket:
    def __init__(self, files):
        self._files = files  # {path: bytes}

    def list(self, path=None):
        # flat layout: every file lives at the root, each has an 'id'
        if path:
            return []
        return [{'name': p, 'id': f'id-{p}'} for p in self._files]

    def download(self, fp):
        return self._files[fp]


class _FakeStorage:
    def __init__(self, buckets):
        self._buckets = buckets  # {bucket_name: {path: bytes}}

    def list_buckets(self):
        return [types.SimpleNamespace(name=n) for n in self._buckets]

    def from_(self, name):
        return _FakeStorageBucket(self._buckets.get(name, {}))


class _FakeClient:
    def __init__(self, buckets):
        self.storage = _FakeStorage(buckets)


def test_resolve_buckets_explicit_list():
    mod = _load_module()
    client = _FakeClient({})
    assert mod._resolve_buckets(client, 'a,b , c') == ['a', 'b', 'c']


def test_resolve_buckets_single():
    mod = _load_module()
    assert mod._resolve_buckets(_FakeClient({}), 'docs') == ['docs']


def test_resolve_buckets_all_discovers():
    mod = _load_module()
    client = _FakeClient({'docs': {}, 'images': {}})
    assert sorted(mod._resolve_buckets(client, 'all')) == ['docs', 'images']


def test_main_writes_zip(monkeypatch, tmp_path):
    mod = _load_module()
    client = _FakeClient({'docs': {'a.pdf': b'PDF', 'b.png': b'PNG'}})
    monkeypatch.setattr(mod, 'create_client', lambda url, key: client, raising=False)
    monkeypatch.setenv('SUPABASE_URL', 'http://fake')
    monkeypatch.setenv('SUPABASE_SERVICE_KEY', 'fake')

    rc = mod.main(['--bucket', 'docs', '--out', str(tmp_path)])
    assert rc == 0
    zips = list(tmp_path.glob('docs_backup_*.zip'))
    assert len(zips) == 1
    with zipfile.ZipFile(zips[0]) as zf:
        assert set(zf.namelist()) == {'a.pdf', 'b.png'}


def test_main_multi_bucket_namespaces(monkeypatch, tmp_path):
    mod = _load_module()
    client = _FakeClient({'docs': {'a.pdf': b'A'}, 'images': {'x.png': b'X'}})
    monkeypatch.setattr(mod, 'create_client', lambda url, key: client, raising=False)
    monkeypatch.setenv('SUPABASE_URL', 'http://fake')
    monkeypatch.setenv('SUPABASE_SERVICE_KEY', 'fake')

    rc = mod.main(['--bucket', 'all', '--out', str(tmp_path)])
    assert rc == 0
    zips = list(tmp_path.glob('storage_backup_*.zip'))
    assert len(zips) == 1
    with zipfile.ZipFile(zips[0]) as zf:
        assert set(zf.namelist()) == {'docs/a.pdf', 'images/x.png'}
