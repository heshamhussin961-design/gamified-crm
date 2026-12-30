"""Synthetic end-to-end scenarios for the file importer; no downloads or database."""
import io
import json
import sys
from types import SimpleNamespace

import pytest


class LocalProjects:
    def __init__(self, rows):
        self.rows = rows
        self.writes = []

    def table(self, table):
        assert table == 'offplan_projects'
        self.mode = 'select'
        self.bounds = slice(None)
        return self

    def select(self, *_, **_kwargs):
        return self

    def order(self, *_):
        return self

    def limit(self, n):
        self.bounds = slice(n)
        return self

    def range(self, start, end):
        self.bounds = slice(start, end + 1)
        return self

    def update(self, fields):
        self.mode, self.data = 'update', fields
        return self

    def insert(self, fields):
        self.mode, self.data = 'insert', fields
        return self

    def eq(self, key, value):
        assert key == 'id'
        self.identity = value
        return self

    def execute(self):
        if self.mode == 'select':
            return SimpleNamespace(data=[r.copy() for r in self.rows[self.bounds]], count=len(self.rows))
        self.writes.append((self.mode, self.data))
        if self.mode == 'insert':
            record = {'id': len(self.rows) + 1, **self.data}
            self.rows.append(record)
        else:
            record = next(row for row in self.rows if row['id'] == self.identity)
            record.update(self.data)
        return SimpleNamespace(data=[record.copy()])


@pytest.fixture
def sync(monkeypatch):
    class Output(io.StringIO):
        def reconfigure(self, **_kwargs):
            pass

    with monkeypatch.context() as imports:
        imports.setattr(sys, 'stdout', Output())
        imports.setattr(sys, 'path', sys.path.copy())
        from tools import sync_offplan_feed as feed
    monkeypatch.setattr(feed, '_alert', lambda *_: None)
    monkeypatch.setattr(feed, '_download_images', lambda *_: (['/files/new.png'], 1, 0))

    def run(db, rows, dry=False):
        monkeypatch.setitem(sys.modules, 'app', SimpleNamespace(db=db))
        monkeypatch.setattr(feed, '_fetch', lambda _: (json.dumps(rows), None))
        monkeypatch.setattr(sys, 'argv', ['sync', '--url', 'https://test.invalid'] + (['--dry-run'] if dry else []))
        return feed.main()
    return run


def test_partial_update_retains_previous_values_and_adds_images_only_once(sync):
    before = {'id': 10, 'name': 'Blue', 'city': 'Ajman', 'status': 'active',
              'amenities': ['Gym'], 'total_units': 150, 'images': ['/files/old.png']}
    db = LocalProjects([before.copy()])
    rows = [{'name': ' Blue ', 'city': '', 'image_url': 'https://test.invalid/pic'}]
    assert sync(db, rows) == 0
    assert db.writes == [('update', {'images': ['/files/old.png', '/files/new.png']})]
    assert sync(db, rows) == 0
    assert len(db.writes) == 1


def test_duplicate_names_merge_complementary_fields_and_reject_conflict(sync):
    db = LocalProjects([])
    assert sync(db, [{'name': ' A ', 'city': 'Ajman'}, {'name': 'a', 'total_units': 16}]) == 0
    assert len(db.rows) == 1
    assert db.rows[0]['city'] == 'Ajman' and db.rows[0]['total_units'] == 16
    assert sync(db, [{'name': 'A', 'city': 'Dubai'}, {'name': 'a', 'city': 'Sharjah'}]) == 1
    assert len(db.writes) == 1


def test_existing_homonyms_and_bad_numbers_never_overwrite(sync):
    db = LocalProjects([{'id': 1, 'name': 'A'}, {'id': 2, 'name': 'a'}])
    assert sync(db, [{'name': 'A', 'city': 'Dubai'}]) == 1
    assert not db.writes
    db = LocalProjects([{'id': 1, 'name': 'A', 'total_units': 8}])
    assert sync(db, [{'name': 'A', 'total_units': 'unknown'}]) == 1
    assert not db.writes
    assert sync(db, [{'name': 'A', 'total_units': 0}]) == 0
    assert db.writes == [('update', {'total_units': 0})]


def test_existing_project_beyond_5000_and_sparse_json(sync):
    db = LocalProjects([{'id': i, 'name': str(i)} for i in range(5001)])
    assert sync(db, [{'name': '0'}, {'name': '5000', 'price_from': 600000,
                                   'amenities': ['Gym', 'Pool']}]) == 0
    assert db.writes == [('update', {'price_from': 600000, 'amenities': ['Gym', 'Pool']})]


def test_preview_no_download_failed_download_preserves_images(sync, monkeypatch):
    from tools import sync_offplan_feed as feed
    db = LocalProjects([{'id': 1, 'name': 'A', 'images': ['/files/old.png']}])
    rows = [{'name': 'A', 'images': ['https://test.invalid/pic']}]
    monkeypatch.setattr(feed, '_download_images', lambda *_: pytest.fail('preview should not download'))
    assert sync(db, rows, dry=True) == 0
    monkeypatch.setattr(feed, '_download_images', lambda *_: ([], 0, 1))
    assert sync(db, rows) == 1
    assert not db.writes


def test_truncated_database_page_cannot_insert_a_duplicate(sync):
    class MissingPage(LocalProjects):
        def execute(self):
            if self.mode != 'select':
                return super().execute()
            return SimpleNamespace(data=[], count=1)

    db = MissingPage([{'id': 1, 'name': 'A'}])
    assert sync(db, [{'name': 'A', 'price_from': 5}]) == 1
    assert not db.writes
