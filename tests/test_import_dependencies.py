"""Synthetic PG tests of the catalog's exceptional identity and import dependency."""
from uuid import UUID

import pytest

from scripts import migrate_to_local as transfer
from tests.test_legacy_inventory_transfer import Source, db  # noqa: F401

KEY = str(UUID(int=9876))


def test_campaign_lead_dependency(db):
    with db.cursor() as cur:
        cur.execute("""
            CREATE TABLE ad_campaigns (id uuid PRIMARY KEY);
            CREATE TABLE leads (id uuid PRIMARY KEY, ad_campaign_id uuid REFERENCES ad_campaigns);
        """)
    db.commit()
    data = {'leads': [{'id': KEY, 'ad_campaign_id': KEY}], 'ad_campaigns': [{'id': KEY}]}
    selected = [t for t in transfer.EXTENDED_TABLES if t in data]
    assert transfer.migrate_tables(Source(data), db, selected) == 2
    assert transfer.migrate_tables(Source(data), db, selected) == 0


def board(conn, index='UNIQUE INDEX scores ON leaderboard(employee_id, period)'):
    with conn.cursor() as cur:
        cur.execute("CREATE TABLE leaderboard (employee_id uuid, period text, rank int)")
        cur.execute("CREATE " + index)
    conn.commit()


def test_rankings_accept_only_proven_identity(db):
    board(db)
    data = {'leaderboard': [{'employee_id': KEY, 'period': 'year', 'rank': 7},
                            {'employee_id': KEY, 'period': 'month', 'rank': 4}]}
    assert transfer.migrate_tables(Source(data), db, data, True) == 2
    assert transfer.migrate_tables(Source(data), db, data) == 2
    assert transfer.migrate_tables(Source(data), db, data) == 0
    data['leaderboard'][0]['rank'] = 9
    for dry in (True, False):
        with pytest.raises(transfer.MigrationError, match='collision'):
            transfer.migrate_tables(Source(data), db, data, dry)
    with db.cursor() as cur:
        cur.execute('SELECT rank FROM leaderboard ORDER BY period')
        assert cur.fetchall() == [(4,), (7,)]


@pytest.mark.parametrize('index', [
    'INDEX scores ON leaderboard(employee_id, period)',
    'UNIQUE INDEX scores ON leaderboard(employee_id, period) WHERE rank>0',
    'UNIQUE INDEX scores ON leaderboard(employee_id, lower(period))',
    'UNIQUE INDEX scores ON leaderboard(employee_id, period, rank)',
])
def test_rankings_do_not_guess_keys(db, index):
    board(db, index)
    with pytest.raises(transfer.MigrationError, match='no primary key'):
        transfer.migrate_tables(Source({'leaderboard': []}), db, ['leaderboard'])


def test_ambiguous_local_rankings_stop_even_during_preview(db):
    board(db)
    with db.cursor() as cur:
        cur.execute('INSERT INTO leaderboard VALUES (%s,NULL,4)', (KEY,))
    db.commit()
    with pytest.raises(transfer.MigrationError, match='null identity'):
        transfer.migrate_tables(Source({'leaderboard': []}), db, ['leaderboard'], True)


@pytest.mark.parametrize('field', ['employee_id', 'period', 'duplicate'])
def test_source_rankings_must_be_complete_and_unique(db, field):
    board(db)
    entry = {'employee_id': KEY, 'period': 'month', 'rank': 3}
    other = dict(entry)
    if field != 'duplicate':
        other[field] = None
    data = {'leaderboard': [entry, other]}
    for dry in (True, False):
        with pytest.raises(transfer.MigrationError, match='missing or repeated'):
            transfer.migrate_tables(Source(data), db, data, dry)


@pytest.mark.parametrize('changed', [{'employee_id': KEY.replace('-', '')}, {'period': 1}])
def test_distinct_json_that_casts_to_the_same_key_is_rejected(db, changed):
    board(db)
    item = {'employee_id': KEY, 'period': '1', 'rank': 5}
    data = {'leaderboard': [item, dict(item, **changed)]}
    for dry in (True, False):
        with pytest.raises(transfer.MigrationError, match='noncanonical'):
            transfer.migrate_tables(Source(data), db, data, dry)
