"""Synthetic files and a local temporary destination only."""
import hashlib
import json
from types import SimpleNamespace

import pytest

import storage_local
from scripts.migrate_to_local import MigrationError, migrate_storage


class FakeBucket:
    def __init__(self):
        self.files = {'a/one/doc.pdf': b'first', 'b/doc.pdf': b'second', 'z.pdf': b'last'}
        self.requests = []
        self.blocked = None

    def list(self, path='', options=None):
        prefix = path + '/' if path else ''
        items = {}
        for key, data in self.files.items():
            if key.startswith(prefix):
                name, slash, _ = key[len(prefix):].partition('/')
                items[name] = {'name': name, 'id': None if slash else key,
                               'metadata': None if slash else {'size': len(data)}}
        # Server caps pages at one record, even for a larger requested limit.
        offset = (options or {}).get('offset', 0)
        return list(items.values())[offset:offset + 1]

    def download(self, key):
        self.requests.append(key)
        if key == self.blocked:
            raise FileNotFoundError(key)
        return self.files[key]


@pytest.fixture
def store(tmp_path, monkeypatch):
    root = tmp_path / 'files'
    monkeypatch.setattr(storage_local, 'FILE_STORAGE_PATH', str(root))
    monkeypatch.setattr(storage_local, 'FILE_STORAGE_URL', '/fake')
    bucket = FakeBucket()
    client = SimpleNamespace(storage=SimpleNamespace(
        list_buckets=lambda: [SimpleNamespace(name='demo')], from_=lambda name: bucket))
    return client, bucket, root


def test_storage_dry_run_traverses_but_never_writes_or_downloads(store):
    client, bucket, root = store
    result = migrate_storage(client, dry_run=True)
    assert result['seen'] == 3 and result['saved'] == 0
    assert bucket.requests == []
    assert not list(root.parent.iterdir())


def test_storage_resumes_after_partial_and_maps_same_leaf_names(store):
    client, bucket, root = store
    bucket.blocked = 'b/doc.pdf'
    with pytest.raises(MigrationError, match='Storage incomplete'):
        migrate_storage(client)
    bucket.blocked = None
    result = migrate_storage(client)
    assert result['seen'] == 3 and result['reused'] > 0
    records = [json.loads(p.read_text(encoding='utf8')) for p in root.parent.glob('.files.migration/*.json')]
    assert {r['key'] for r in records} == bucket.files.keys()
    assert len({r['storage_path'] for r in records}) == 3
    for r in records:
        data = bucket.files[r['key']]
        assert r['bucket'] == 'demo' and r['file_size'] == len(data)
        assert r['sha256'] == hashlib.sha256(data).hexdigest()
        assert r['file_url'] == '/fake/' + r['storage_path']
        assert (root / r['storage_path']).read_bytes() == data
    assert migrate_storage(client)['reused'] == 3
    assert len(list((root / 'documents').iterdir())) == 3
    bucket.files['z.pdf'] = b'changed'
    with pytest.raises(MigrationError):
        migrate_storage(client)
    assert len(list((root / 'documents').iterdir())) == 3


def test_storage_bad_listing_is_not_a_success(store):
    client, bucket, _ = store
    bucket.list = lambda *a, **k: [{'name': 'same.pdf', 'id': 'duplicate'}]
    with pytest.raises(MigrationError):
        migrate_storage(client, dry_run=True)


def test_storage_still_applies_type_guard(store):
    client, bucket, _ = store
    bucket.files = {'contract.php.pdf': b'fake'}
    with pytest.raises(MigrationError):
        migrate_storage(client)
    assert not bucket.requests


def test_storage_rejects_local_corruption_without_overwriting(store):
    client, _, root = store
    migrate_storage(client)
    saved = next((root / 'documents').iterdir())
    saved.write_bytes(b'modified')
    with pytest.raises(MigrationError):
        migrate_storage(client)
    assert saved.read_bytes() == b'modified'


def test_storage_distinct_buckets_and_missing_previous_source(store):
    client, bucket, root = store
    client.storage.list_buckets = lambda: [{'name': 'one'}, {'name': 'two'}]
    assert migrate_storage(client)['saved'] == 6
    client.storage.list_buckets = lambda: [{'name': 'two'}]
    with pytest.raises(MigrationError):
        migrate_storage(client)
    assert len(list((root / 'documents').iterdir())) == 6
