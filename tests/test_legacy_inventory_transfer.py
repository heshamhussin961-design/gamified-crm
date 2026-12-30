"""Synthetic import checks. Set BARQ_IMPORT_TEST_DSN only for disposable localhost PG."""
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import psycopg2
import pytest
from psycopg2.extensions import parse_dsn

from scripts import migrate_to_local as transfer


class Source:
    def __init__(self, data):
        self.data = data

    def table(self, name):
        self.rows = self.data[name]
        self.keys = []
        return self

    def select(self, fields, count):
        assert fields == '*' and count == 'exact'
        return self

    def order(self, key):
        self.keys.append(key)
        return self

    def range(self, start, end):
        assert self.keys and end - start == 999
        self.page = self.rows[start:start + 101]
        return self

    def execute(self):
        return SimpleNamespace(data=self.page, count=len(self.rows))


def test_inventory_order():
    names = transfer.ALL_TABLES
    assert len(names) == len(set(names))
    for parent in ('listings', 'offplan_projects', 'offers'):
        assert names.index(parent) < names.index('offer_items')
    assert names.index('developers') < names.index('offplan_projects')
    if (Path(transfer.__file__).parents[1] / 'migrations/2026_11_07_offplan_source_catalog.sql').exists():
        assert names.index('offplan_projects') < names.index('offplan_catalog_assets')


@pytest.fixture
def db():
    dsn = os.environ.get('BARQ_IMPORT_TEST_DSN')
    if not dsn:
        pytest.skip('requires disposable local BARQ_IMPORT_TEST_DSN')
    cfg = parse_dsn(dsn)
    assert cfg.get('host') == '127.0.0.1' and cfg.get('user') == 'auditlocal'
    assert not {'hostaddr', 'service', 'options'} & cfg.keys()
    conn = psycopg2.connect(dsn)
    try:
        schema = 'inventory_' + uuid4().hex
        ddl = Path(transfer.__file__).parents[1] / 'migrations/2026_12_28_legacy_inventory_price_dates.sql'
        with conn.cursor() as cur:
            cur.execute(f'CREATE SCHEMA {schema}')
            cur.execute(f'SET search_path TO {schema}')
            cur.execute("""
                CREATE TABLE listings (id int PRIMARY KEY, price numeric, images jsonb);
                CREATE TABLE offplan_projects (id int PRIMARY KEY, external_id text UNIQUE);
                CREATE TABLE offer_items (listing_id int REFERENCES listings,
                    project_id int REFERENCES offplan_projects, PRIMARY KEY(listing_id, project_id));
            """)
            for _ in range(2):
                cur.execute(ddl.read_text(encoding='utf8'))
        conn.commit()
        yield conn
    finally:
        conn.close()


def test_preserves_dates_links_and_counts(db):
    timestamp = '2026-12-27T13:00:00+04:00'
    data = {
        'listings': [{'id': i, 'price': 105.75, 'images': ['/demo.jpg'],
                      'price_recorded_at': timestamp} for i in range(102)],
        'offplan_projects': [{'id': 23, 'external_id': 'demo', 'price_recorded_at': None}],
        'offer_items': [{'listing_id': 101, 'project_id': 23}],
    }
    assert transfer.migrate_tables(Source(data), db, data, dry_run=True) == 104
    assert transfer.migrate_tables(Source(data), db, data) == 104
    assert transfer.migrate_tables(Source(data), db, data) == 0
    with db.cursor() as cur:
        cur.execute("""SELECT l.price, l.images, l.price_recorded_at = %s::timestamptz,
                       p.price_recorded_at FROM offer_items i JOIN listings l ON l.id=i.listing_id
                       JOIN offplan_projects p ON p.id=i.project_id""", (timestamp,))
        assert cur.fetchall() == [(105.75, ['/demo.jpg'], True, None)]
    data['listings'][0]['price'] = 45
    with pytest.raises(transfer.MigrationError, match='collision'):
        transfer.migrate_tables(Source(data), db, data)
    with db.cursor() as cur:
        cur.execute('SELECT count(*) FROM listings WHERE price=105.75')
        assert cur.fetchone() == (102,)


@pytest.mark.parametrize('extra, reason', [
    ({'offplan_catalog_assets': []}, 'destination table missing'),
    ({'offplan_projects': [{'id': 1, 'legacy_field': 'demo'}]}, 'lacks columns'),
    ({'offplan_projects': [{'id': 1}, {'id': 1}]}, 'repeated'),
    ({'offplan_projects': [{'id': 1, 'external_id': 'x'},
                           {'id': 2, 'external_id': 'x'}]}, 'collision'),
    ({'offer_items': [{'listing_id': 1, 'project_id': 77}]}, '23503'),
])
def test_no_incomplete_commit(db, extra, reason):
    data = {'listings': [{'id': 1}], **extra}
    with pytest.raises(transfer.MigrationError, match=reason):
        transfer.migrate_tables(Source(data), db, data)
    with db.cursor() as cur:
        cur.execute('SELECT count(*) FROM listings')
        assert cur.fetchone() == (0,)


@pytest.mark.parametrize('table,original,changed', [
    ('listings', {'price': 150}, {'price': 0}),
    ('listings', {'price': 0}, {'price': None}),
    ('listings', {'images': ['/fixture-a']}, {'images': ['/fixture-b']}),
    ('offplan_projects', {'external_id': 'sample-a'}, {'external_id': 'sample-b'}),
    ('offplan_projects', {'price_recorded_at': None},
     {'price_recorded_at': '2026-10-02T00:00:00+04:00'}),
])
def test_preview_detects_changed_primary_key_without_writing(db, table, original, changed):
    original_row = {'id': 50, **original}
    initial = {table: [original_row]}
    assert transfer.migrate_tables(Source(initial), db, initial) == 1
    # Include a new row ahead of the existing row. A read-only transaction
    # catches an accidental INSERT even if it would have been rolled back.
    db.set_session(readonly=True)
    match = {table: [original_row]}
    assert transfer.migrate_tables(Source(match), db, match, dry_run=True) == 1
    different = {table: [{'id': 49, **original}, {'id': 50, **changed}]}
    with pytest.raises(transfer.MigrationError, match='collision'):
        transfer.migrate_tables(Source(different), db, different, dry_run=True)
    assert transfer.migrate_tables(Source(initial), db, initial, dry_run=True) == 1
    with db.cursor() as cur:
        cur.execute(transfer.sql.SQL('SELECT id FROM {}').format(transfer.sql.Identifier(table)))
        assert cur.fetchall() == [(50,)]


@pytest.mark.parametrize('dry_run', [True, False])
@pytest.mark.parametrize('drift', ['page-shift', 'edited-image', 'project-after-page'])
def test_detects_source_drift_with_unchanged_count(db, dry_run, drift):
    data = {
        'listings': [{'id': i, 'images': ['original']} for i in range(1, 103)],
        'offplan_projects': [{'id': 1, 'external_id': 'first'}],
        'offer_items': [{'listing_id': 101, 'project_id': 1}],
    }

    class MovingSource(Source):
        changed = False

        def range(self, start, end):
            if not self.changed:
                if self.rows is data['listings'] and start == 101:
                    if drift == 'page-shift':
                        self.rows[:] = self.rows[1:] + [{'id': 103, 'images': ['other']}]
                        self.changed = True
                    elif drift == 'edited-image':
                        self.rows[0]['images'] = ['updated']
                        self.changed = True
                if self.rows is data['offer_items'] and drift == 'project-after-page':
                    data['offplan_projects'][0]['external_id'] = 'different'
                    self.changed = True
            return super().range(start, end)

    source = MovingSource(data)
    db.set_session(readonly=dry_run)
    with pytest.raises(transfer.MigrationError, match='source changed'):
        transfer.migrate_tables(source, db, data, dry_run=dry_run)
    assert source.changed
    with db.cursor() as cur:
        cur.execute("""SELECT (SELECT count(*) FROM listings),
                       (SELECT count(*) FROM offplan_projects),
                       (SELECT count(*) FROM offer_items)""")
        assert cur.fetchone() == (0, 0, 0)


def test_stable_export_with_different_page_sizes_and_json_order(db):
    data = {'listings': [{'id': n, 'images': [{'a': 0, 'b': None}]} for n in range(105)]}

    class RepagedSource(Source):
        reads = 0

        def range(self, start, end):
            if start == 0:
                self.reads += 1
            super().range(start, end)
            if self.reads == 2:
                self.page = [{'images': [{'b': None, 'a': 0}], 'id': r['id']}
                             for r in self.page[:25]]
            return self

    source = RepagedSource(data)
    assert transfer.migrate_tables(source, db, data) == 105
    assert source.reads == 2
