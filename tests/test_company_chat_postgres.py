"""Opt-in real PostgreSQL checks in a disposable schema; no live customer rows or provider calls."""
import os,uuid
from pathlib import Path
from contextlib import contextmanager
import pytest,psycopg2
from psycopg2 import sql
import company_chat_store as chat
import company_workflow_store as workflow
from company_workflows import WorkflowError

pytestmark=pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'),reason='Requires explicit isolated PostgreSQL test DSN')

@pytest.fixture
def isolated_chat(monkeypatch):
    dsn=os.environ['COMPANY_WORKFLOW_TEST_DSN'];schema='saeb_chat_test_'+uuid.uuid4().hex
    org,actor,org2,actor2=(str(uuid.uuid4()) for _ in range(4))
    admin=psycopg2.connect(dsn)
    with admin,admin.cursor() as q:
        q.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        q.execute(sql.SQL('SET LOCAL search_path TO {},pg_catalog').format(sql.Identifier(schema)))
        q.execute('CREATE TABLE organizations(id uuid PRIMARY KEY)')
        q.execute('CREATE TABLE employees(id uuid PRIMARY KEY,organization_id uuid,role text,is_active boolean)')
        q.execute("CREATE TABLE bot_conversations(current_bot text DEFAULT 'khaled')")
        q.execute((Path(__file__).parents[1]/'migrations/2026_11_06_company_chat_receipts.sql').read_text(encoding='utf-8'))
        q.execute('INSERT INTO organizations VALUES(%s),(%s)',(org,org2))
        q.execute("INSERT INTO employees VALUES(%s,%s,'owner',true),(%s,%s,'owner',true)",(actor,org,actor2,org2))
    @contextmanager
    def connect():
        conn=psycopg2.connect(dsn,options='-c search_path='+schema+',pg_catalog')
        try:
            with conn:yield conn
        finally:conn.close()
    monkeypatch.setattr(chat,'connection',connect)
    try:yield org,actor,org2,actor2,connect
    finally:
        # Only the exact test-created schema; never a production table.
        assert schema.startswith('saeb_chat_test_') and len(schema)==47
        with admin,admin.cursor() as q:q.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
        admin.close()

def test_paid_request_receipt_survives_crash_without_replay(isolated_chat):
    org,actor,_,_,_=isolated_chat;rid=str(uuid.uuid4())
    with chat.claim(org,actor,'dareen',rid,'fp') as old:assert old is None
    with pytest.raises(WorkflowError,match='لم تتأكد'),chat.claim(org,actor,'dareen',rid,'fp'):
        pytest.fail('Unknown paid request was repeated')
    with pytest.raises(WorkflowError,match='مراجعة'),chat.claim(org,actor,'dareen',str(uuid.uuid4()),'other'):
        pytest.fail('Unresolved paid request was bypassed')

def test_completed_reply_is_idempotent_scoped_and_retains_full_history(isolated_chat):
    org,actor,org2,actor2,_=isolated_chat;rid=str(uuid.uuid4())
    with chat.claim(org,actor,'yusuf',rid,'fp'):
        chat.complete(org,actor,'yusuf',rid,'خلي سلمى تبحث',{'reply':'اتسجل','workflow_id':'test-workflow'})
    with chat.claim(org,actor,'yusuf',rid,'fp') as old:assert old['workflow_id']=='test-workflow'
    assert len(chat.history(org,actor,'yusuf'))==2
    assert chat.history(org2,actor2,'yusuf')==[]
    with pytest.raises(WorkflowError):chat.receipt(org2,actor2,rid)
    with pytest.raises(WorkflowError):chat.history(org,actor2,'yusuf')
    with pytest.raises(WorkflowError),chat.claim(org,actor,'yusuf',rid,'changed'):
        pytest.fail('Different request reused receipt')

def test_concurrent_persona_calls_are_serialized(isolated_chat):
    org,actor,_,_,_=isolated_chat
    with chat.claim(org,actor,'salma',str(uuid.uuid4()),'fp'),pytest.raises(WorkflowError,match='لسه شغال'),chat.claim(org,actor,'salma',str(uuid.uuid4()),'another'):
        pytest.fail('Concurrent call entered')

def test_known_failure_is_saved_and_can_be_reviewed_without_repeating(isolated_chat):
    org,actor,_,_,_=isolated_chat;rid=str(uuid.uuid4())
    with chat.claim(org,actor,'mirna',rid,'fp'):chat.fail(org,actor,rid,'bad input',400)
    with chat.claim(org,actor,'mirna',rid,'fp') as old:assert old['error_status']==400
    assert chat.receipt(org,actor,rid)['status']=='failed'
    with chat.claim(org,actor,'mirna',str(uuid.uuid4()),'valid') as old:assert old is None
