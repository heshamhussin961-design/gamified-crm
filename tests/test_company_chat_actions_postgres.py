"""Real PostgreSQL action isolation, concurrent execution and durable crash fences."""
import os
import uuid
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
import psycopg2
from psycopg2 import sql
import pytest
import company_chat_actions as actions
from company_workflows import WorkflowError

pytestmark=pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'),reason='Explicit private PostgreSQL required')


@pytest.fixture
def isolated_actions(monkeypatch):
    dsn=os.environ['COMPANY_WORKFLOW_TEST_DSN'];schema='saeb_actions_test_'+uuid.uuid4().hex
    org,actor,org2,actor2,rid=(str(uuid.uuid4()) for _ in range(5))
    admin=psycopg2.connect(dsn)
    with admin,admin.cursor() as q:
        q.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        q.execute(sql.SQL('SET LOCAL search_path TO {},pg_catalog').format(sql.Identifier(schema)))
        q.execute('CREATE TABLE organizations(id uuid PRIMARY KEY)')
        q.execute('CREATE TABLE employees(id uuid PRIMARY KEY,organization_id uuid,role text,is_active boolean)')
        q.execute('CREATE TABLE company_chat_messages(organization_id uuid,actor_id uuid,persona text,request_id uuid,message jsonb)')
        q.execute((Path(__file__).parents[1]/'migrations/2026_11_08_company_chat_actions.sql').read_text(encoding='utf-8'))
        q.execute('INSERT INTO organizations VALUES(%s),(%s)',(org,org2))
        q.execute("INSERT INTO employees VALUES(%s,%s,'owner',true),(%s,%s,'owner',true)",(actor,org,actor2,org2))
    @contextmanager
    def connect():
        conn=psycopg2.connect(dsn,options='-c search_path='+schema+',pg_catalog')
        try:
            with conn:yield conn
        finally:conn.close()
    monkeypatch.setattr(actions,'connection',connect)
    try:yield org,actor,org2,actor2,rid,connect
    finally:
        assert schema.startswith('saeb_actions_test_') and len(schema)==50
        with admin,admin.cursor() as q:q.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
        admin.close()


def test_action_and_receipt_are_actor_and_tenant_scoped(isolated_actions):
    org,actor,org2,actor2,rid,_=isolated_actions
    result=actions.prepare(org,actor,'dareen',rid,{'full_name':'Private Name','password':'must-not-persist'})
    assert 'password' not in str(result)
    assert actions.get(org,actor,rid)['status']=='draft'
    with pytest.raises(WorkflowError):actions.get(org2,actor2,rid)
    with pytest.raises(WorkflowError):actions.get(org,actor2,rid)
    with pytest.raises(WorkflowError):actions.prepare(org,actor,'yusuf',rid,{})


def test_concurrent_duplicate_has_exactly_one_auth_side_effect(client,isolated_actions,monkeypatch):
    import app,core
    org,actor,_,_,rid,connect=isolated_actions
    actions.prepare(org,actor,'yusuf',rid,{})
    started=Event();finish=Event();calls=[]
    def create(data):
        calls.append(data.copy());started.set();assert finish.wait(10)
        return core.success_response({'id':str(uuid.uuid4()),'full_name':'Private Person','email':'private@example.test','role':'sales_agent'},'created',201)
    monkeypatch.setattr(app,'create_employee_record',create)
    data={'full_name':'Private Person','email':'private@example.test','role':'sales_agent','password':'synthetic-secret-value'}
    def invoke():
        with app.app.app_context():return actions.execute(org,actor,rid,data)
    with ThreadPoolExecutor(2) as pool:
        first=pool.submit(invoke)
        try:
            assert started.wait(10)
            duplicate=pool.submit(invoke).result(5)
            assert duplicate['status']=='running' and duplicate['replayed']
        finally:finish.set()
        assert first.result(10)['status']=='succeeded'
    assert len(calls)==1
    with connect() as conn,conn.cursor() as q:
        q.execute('SELECT row_to_json(company_chat_actions)::text FROM company_chat_actions')
        assert 'synthetic-secret' not in str(q.fetchall())
        q.execute('SELECT count(*) FROM company_chat_messages');assert q.fetchone()[0]==1


def test_reduced_role_is_rechecked_before_execution(isolated_actions):
    org,actor,_,_,rid,connect=isolated_actions
    actions.prepare(org,actor,'barq',rid,{})
    with connect() as conn,conn.cursor() as q:q.execute("UPDATE employees SET role='accountant' WHERE id=%s",(actor,))
    with pytest.raises(WorkflowError):actions.execute(org,actor,rid,{})


def test_crashed_running_action_cannot_be_replayed(isolated_actions):
    org,actor,_,_,rid,connect=isolated_actions
    actions.prepare(org,actor,'noor',rid,{})
    with connect() as conn,conn.cursor() as q:q.execute("UPDATE company_chat_actions SET status='running' WHERE id=%s",(rid,))
    assert actions.execute(org,actor,rid,{})['replayed']
