"""Actual PostgreSQL contracts in an isolated disposable schema, never company rows."""
import os,uuid
from contextlib import contextmanager
from pathlib import Path
import pytest
import psycopg2
from psycopg2 import sql
import market_data as market
from tests.test_market_data import dari_csv

pytestmark=pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'),reason='Requires explicit isolated PostgreSQL DSN')


@pytest.fixture
def db(monkeypatch):
    dsn=os.environ['COMPANY_WORKFLOW_TEST_DSN'];namespace='saeb_market_test_'+uuid.uuid4().hex
    org,other=str(uuid.uuid4()),str(uuid.uuid4());admin=psycopg2.connect(dsn)
    with admin,admin.cursor() as q:
        q.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(namespace)))
        q.execute(sql.SQL('SET LOCAL search_path TO {},pg_catalog').format(sql.Identifier(namespace)))
        q.execute('CREATE TABLE organizations(id uuid PRIMARY KEY)');q.execute('INSERT INTO organizations VALUES(%s),(%s)',(org,other))
        q.execute((Path(__file__).parents[1]/'migrations/2026_11_11_market_data.sql').read_text())
    @contextmanager
    def connect():
        c=psycopg2.connect(dsn,options='-c search_path='+namespace+',pg_catalog')
        try:
            with c:yield c
        finally:c.close()
    monkeypatch.setattr(market,'connection',connect)
    try:yield org,other,connect
    finally:
        assert namespace.startswith('saeb_market_test_') and len(namespace)==49
        with admin,admin.cursor() as q:q.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(namespace)))
        admin.close()


def test_import_is_atomic_idempotent_and_company_scoped(db):
    org,other,c=db;rows=market.parse_dari(dari_csv())
    kwargs=dict(captured_at='2026-01-01T00:00:00+00:00',digest='a'*64,coverage='full_export',source_total=2)
    receipt=market.import_snapshot(org,'dari',rows,**kwargs)
    assert receipt['created'] and not market.import_snapshot(org,'dari',rows,**kwargs)['created']
    assert market.search(org,{})['totals']['total']==2 and market.search(other,{})['totals']['total']==0
    assert market.search(org,{'date_from':'2026-11-10'})['totals']['total']==0
    assert market.search(org,{'offset':1,'limit':1})['rows'][0]['row_no']==2
    trend=market.search(org,{})['trend']
    assert len(trend)==1 and trend[0]['month']=='2026-11' and trend[0]['volume']==2
    assert market.choices(org)['project']==['Gardenia Bay'] and market.choices(other)['project']==[]
    assert market.status(other)['sources'][0]['snapshot'] is None
    rows[0]['price_aed']=-1
    with pytest.raises(psycopg2.IntegrityError):market.import_snapshot(org,'dari',rows,**{**kwargs,'digest':'b'*64})
    assert market.status(org)['sources'][0]['snapshot']['content_sha256']=='a'*64


def test_latest_snapshot_replaces_aggregate_without_destroying_history(db):
    org,other,c=db;rows=market.parse_dari(dari_csv())
    kwargs=dict(captured_at='2026-01-01T00:00:00+00:00',digest='a'*64,coverage='full_export',source_total=2)
    market.import_snapshot(org,'dari',rows,**kwargs)
    market.import_snapshot(org,'dari',rows[:1],**{**kwargs,'captured_at':'2026-01-02T00:00:00+00:00','digest':'b'*64,'source_total':1})
    assert market.search(org,{})['totals']['total']==1
    with c() as con,con.cursor() as q:
        q.execute('SELECT count(*) FROM market_sales');assert q.fetchone()[0]==3


def test_daily_dubai_preserves_previous_days_and_replaces_same_day(db):
    org,other,c=db;rows=market.parse_dari(dari_csv())
    for day,digest,count,captured in [('2026-11-09','a',2,'2026-01-01'),('2026-11-10','b',2,'2026-01-02'),('2026-11-10','c',1,'2026-01-03')]:
        items=[{**r,'sale_date':day} for r in rows[:count]]
        market.import_snapshot(org,'dxbinteract',items,captured_at=captured+'T00:00:00+00:00',digest=digest*64,source_total=2)
    assert market.search(org,{})['totals']['total']==3
    assert market.search(org,{'date_from':'2026-11-10'})['totals']['total']==1
    assert market.status(org)['sources'][1]['stored_rows']==3
    assert market.search(other,{})['totals']['total']==0
