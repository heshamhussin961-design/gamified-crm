"""Restoration, isolation and rollback against an isolated PostgreSQL schema."""
import os
import pytest
from psycopg2.extras import Json
import market_data as market
from tools.server_sources import archive_market_history as archive
from tests.test_market_postgres import db
from tests.test_market_data import dari_csv

pytestmark = pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'), reason='Requires isolated PostgreSQL test DSN')


def seed(db):
    org, other, connect = db
    rows = market.parse_dari(dari_csv())
    # Preserve Arabic, escaped newlines, duplicate-looking rows and precision.
    rows[0]['project'] = 'مشروع\tA\nB'
    ids=[]
    for day, digest, count in [('01','a',2),('02','b',2),('03','c',1)]:
        r=market.import_snapshot(org,'dari',rows[:count],captured_at='2026-01-'+day+'T00:00:00+00:00',digest=digest*64,coverage='full_export',source_total=count)
        ids.append(r['snapshot_id'])
    market.import_snapshot(other,'dari',rows,captured_at='2026-01-01T00:00:00+00:00',digest='a'*64,coverage='full_export',source_total=2)
    market.import_snapshot(org,'dxbinteract',rows,captured_at='2026-01-01T00:00:00+00:00',digest='d'*64,source_total=2)
    return ids


def test_archive_is_lossless_current_and_other_company_unchanged(db):
    org,other,connect=db; ids=seed(db)
    before=market.search(org,{})
    with connect() as c,c.cursor() as q: raw=archive.copy_rows(q,org,ids[0])
    result=archive.compact(org,apply=True)
    assert len(result['snapshots'])==2
    assert market.search(org,{})==before
    assert market.search(other,{})['totals']['total']==2
    with connect() as c,c.cursor() as q:
        q.execute('SELECT count(*) FROM market_sales');assert q.fetchone()[0]==5
        q.execute('SELECT summary->%s FROM market_snapshots WHERE id=%s',(archive.KEY,ids[0]))
        assert archive.decode(q.fetchone()[0])==raw
    assert archive.compact(org,apply=True)['snapshots']==[]
    assert archive.restore(org,ids[0],apply=True)['rows']==2
    with connect() as c,c.cursor() as q: assert archive.copy_rows(q,org,ids[0])==raw
    assert market.search(org,{})==before


def test_preview_does_not_replace_rows_and_wrong_tenant_cannot_restore(db):
    org,other,connect=db;ids=seed(db)
    assert len(archive.compact(org)['snapshots'])==2
    with connect() as c,c.cursor() as q:
        q.execute('SELECT count(*) FROM market_sales');assert q.fetchone()[0]==9
    archive.compact(org,True)
    with pytest.raises(ValueError,match='No archive'): archive.restore(other,ids[0],True)


def test_verification_failure_rolls_back_all_replacements(db,monkeypatch):
    org,other,connect=db;seed(db)
    def broken(*args):raise ValueError('failed comparison')
    monkeypatch.setattr(archive,'equivalent',broken)
    with pytest.raises(ValueError,match='failed comparison'): archive.compact(org,True)
    with connect() as c,c.cursor() as q:
        q.execute('SELECT count(*) FROM market_sales');assert q.fetchone()[0]==9
        q.execute('SELECT count(*) FROM market_snapshots WHERE summary ? %s',(archive.KEY,));assert q.fetchone()[0]==0


def test_corrupt_archive_is_rejected_without_writing_rows(db):
    org,other,connect=db;ids=seed(db);archive.compact(org,True)
    with connect() as c,c.cursor() as q:
        q.execute('SELECT summary->%s FROM market_snapshots WHERE id=%s',(archive.KEY,ids[0]));payload=q.fetchone()[0]
        payload['compressed_sha256']='0'*64
        q.execute('UPDATE market_snapshots SET summary=%s WHERE id=%s',(Json({archive.KEY:payload}),ids[0]))
    with pytest.raises(ValueError,match='checksum'):archive.restore(org,ids[0],True)
    with connect() as c,c.cursor() as q:
        q.execute('SELECT count(*) FROM market_sales WHERE snapshot_id=%s',(ids[0],));assert q.fetchone()[0]==0
