"""Integration checks on an explicitly provisioned, disposable PostgreSQL test server."""
from decimal import Decimal
import os
from pathlib import Path
import uuid

import psycopg2
from psycopg2 import sql
import pytest

import company_breaks as rest
import company_workflow_store as store
from company_workflows import WorkflowError

pytestmark=pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'),reason='Dedicated test PostgreSQL required')


@pytest.fixture
def isolate(monkeypatch):
    dsn=os.environ['COMPANY_WORKFLOW_TEST_DSN']
    primary=psycopg2.connect(dsn)
    primary.autocommit=True
    namespace='office_fixture_'+uuid.uuid4().hex
    schema=sql.Identifier(namespace)
    org, other, owner, manager, foreign = (str(uuid.uuid4()) for _ in range(5))
    try:
        with primary.cursor() as cur:
            cur.execute(sql.SQL('CREATE SCHEMA {}').format(schema))
            cur.execute(sql.SQL('SET search_path TO {},pg_catalog').format(schema))
            cur.execute('CREATE TABLE organizations(id uuid PRIMARY KEY)')
            cur.execute('CREATE TABLE employees(id uuid PRIMARY KEY, organization_id uuid, role text,is_active boolean)')
            for f in ['2026_11_06_company_agent_workflows.sql','2026_12_27_company_agent_breaks.sql']:
                cur.execute((Path(__file__).parents[1]/'migrations'/f).read_text(encoding='utf-8'))
            cur.execute('INSERT INTO organizations VALUES (%s),(%s)',(org,other))
            cur.execute("""INSERT INTO employees VALUES (%s,%s,'owner',true),
                       (%s,%s,'manager',true),(%s,%s,'owner',true)""",(owner,org,manager,org,foreign,other))
        monkeypatch.setenv('LOCAL_PG_DSN',psycopg2.extensions.make_dsn(dsn,options=f'-csearch_path={namespace},pg_catalog'))
        yield org,other,owner,manager,foreign,primary
    finally:
        with primary.cursor() as cur:
            cur.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(schema))
        primary.close()


def test_chat_ends_before_timer_and_new_jobs_wait_without_duplicates(isolate):
    org,other,owner,manager,foreign,c=isolate
    for not_owner in (foreign,manager):
        with pytest.raises(WorkflowError) as denied:
            rest.change(org,not_owner,'salma',5)
        assert denied.value.status==403
    with rest.chat_slot(org,'salma') as waiting:
        assert not waiting
        assert rest.change(org,owner,'salma',5)['phase']=='pending'
        rest.advance()
        with rest.chat_slot(org,'salma') as second:
            assert second
        assert rest.states(org,manager)['salma']=={'phase':'pending','minutes':5,'canManage':False}
        assert rest.states(other,foreign)['salma']['phase']=='ready'
        inputs={'chat_origin':{'agent':'salma','targets':['salma']}}
        request=str(uuid.uuid4())
        job,new=store.create(org,owner,request,'Synthetic task',Decimal('.80'),inputs)
        assert new and store.claim() is None
        assert not store.create(org,owner,request,'Synthetic task',Decimal('.80'),inputs)[1]
    rest.advance()
    started=rest.states(org,owner)['salma']
    assert started['phase']=='active' and started['until']
    assert rest.change(org,owner,'salma',15)==started and store.claim() is None
    with c.cursor() as cur:
        cur.execute("UPDATE company_agent_breaks SET started_at=clock_timestamp()-interval '6 minutes' WHERE organization_id=%s",(org,))
    assert rest.states(org,owner)['salma']['phase']=='ready'
    assert store.claim()['id']==job['id']
    assert store.claim() is None


def test_step_finishes_then_break_can_end_early(isolate):
    org,_,owner,_,_,_=isolate
    store.create(org,owner,str(uuid.uuid4()),'fixture',Decimal('.8'))
    job=store.claim()
    step={'id':'work','agent':'salma','title':'task','instruction':'internal','depends_on':[],'deliverable':'text'}
    store.save_plan(job,{'steps':[step]},Decimal('.01'))
    store.start_step(job,'work')
    assert rest.change(org,owner,'salma',10)['phase']=='pending'
    rest.advance()
    assert rest.states(org,owner)['salma']['phase']=='pending'
    store.finish_step(job,'work',{'reply':'safe'},Decimal('.01'),{})
    rest.advance()
    assert rest.states(org,owner)['salma']['phase']=='active'
    assert rest.change(org,owner,'salma',0)['phase']=='ready'
    with rest.chat_slot(org,'salma') as waiting:
        assert not waiting
