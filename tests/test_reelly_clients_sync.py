import json
import os
import uuid

import pytest

from tools.server_sources import reelly_clients as sync
from tests.test_offplan_postgres import catalogue  # noqa: F401


def item(pid, name='Test tower', day=1):
    return {'id':pid,'name':name,'updated_at':f'2026-12-{day:02d}T08:00:00Z','developer':'Test developer',
            'construction_status':'under_construction','sale_status':'on_sale','price_currency':'AED','min_price':200,
            'location':{'country':'United Arab Emirates','district':'Test district','region':'Dubai Emirate'}}


def pages(monkeypatch, values):
    def fetch(session,url,params):
        if url==sync.BASE:
            offset=params['offset']
            return {'count':len(values),'results':values[offset:offset+1],
                    'next':sync.BASE+f'?offset={offset+1}' if offset+1<len(values) else None}
        return next(x for x in values if str(x['id'])==url.rsplit('/',1)[-1]) | {'payment_plans':[{'name':'One'}]}
    monkeypatch.setattr(sync,'fetch',fetch)


@pytest.mark.parametrize('bad', ['duplicate','wrong_count','unexpected_next','wrong_card','trial','other_market'])
def test_reject_unproven_coverage_before_any_crm_write(tmp_path,monkeypatch,bad):
    values=[item(1),item(1 if bad=='duplicate' else 2)]
    if bad=='other_market':values[0]['location']['country']='Cyprus'
    pages(monkeypatch,values)
    original=sync.fetch
    def fetch(session,url,params):
        result=original(session,url,params)
        if url==sync.BASE:
            if bad=='wrong_count':result['count']=3
            if bad=='unexpected_next':result['next']='https://example.org/api/v2/clients/projects?offset=1'
        elif bad=='wrong_card':result['id']=444
        return result
    monkeypatch.setattr(sync,'fetch',fetch)
    with pytest.raises(sync.Incomplete):
        sync.stage(None,tmp_path,{},2100 if bad=='trial' else 0)


@pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'),reason='Requires isolated PostgreSQL')
def test_postgres_atomic_receipt_replay_no_duplicates(catalogue,monkeypatch,tmp_path):  # noqa: F811
    org,other,connect=catalogue
    monkeypatch.setattr(sync,'connection',connect)
    monkeypatch.setenv('SALMA_REELLY_DIR',str(tmp_path))
    with pytest.raises(sync.Incomplete,match='key_required'):
        sync.run(org)
    (tmp_path/(org+'.full-catalog.key')).write_text('isolated-test-key')
    pages(monkeypatch,[item(1),item(2)])
    first=sync.run(org)
    assert (first['added'],first['imported'],first['distinct_projects'])==(2,2,2)
    monkeypatch.setattr(sync,'fetch',lambda *args:pytest.fail('successful day contacted provider again'))
    assert sync.run(org)==first

    from offplan_catalog import details
    row=details(org,'1')
    assert row['original']['sections']['payment_plan']['data']==[{'name':'One'}]
    assert details(other,'1') is None
    original_id=row['id']
    # A subsequent day's changed card and unchanged card must reuse the same CRM records.
    future=tmp_path/'future';future.mkdir()
    pages(monkeypatch,[item(1,'Renamed tower',2),item(2)])
    seen=sync.stage(None,future,{'2':sync.revision(item(2))},2)
    assert not (future/'2').exists()
    run_id=str(uuid.uuid4())
    second=sync.commit_catalogue(org,run_id,'2026-12-10T12:00:00Z',future,seen)
    assert (second['added'],second['updated'],second['unchanged'])==(0,1,1)
    assert details(org,'1')['id']==original_id
    with connect() as conn,conn.cursor() as q:
        q.execute('SELECT count(*),count(distinct source_id) FROM offplan_projects WHERE organization_id=%s',(org,))
        assert q.fetchone()==(2,2)
        q.execute("SELECT status,summary FROM offplan_sync_runs WHERE id=%s",(run_id,))
        assert q.fetchone()==('complete',second)
    # A missing unchanged ID at final verification rolls back the changed record too.
    data=json.loads((future/'1').read_text());data['detail']['name']='Should roll back'
    (future/'1').write_text(json.dumps(data))
    with pytest.raises(sync.Incomplete,match='db_verification'):
        sync.commit_catalogue(org,str(uuid.uuid4()),'2026-12-11T12:00:00Z',future,{**seen,3:None})
    assert details(org,'1')['name']=='Renamed tower'

