"""Real transactions and worker boundaries in a disposable schema, no customer sends."""
import os
import time
import uuid
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg2
from psycopg2 import sql
import pytest

import wa_inbound_only as incoming

pytestmark = pytest.mark.skipif(not os.getenv('WA_INBOUND_TEST_DSN'), reason='Explicit isolated PostgreSQL required')


@pytest.fixture
def channel(monkeypatch):
    dsn = os.environ['WA_INBOUND_TEST_DSN']
    schema = 'wa_inbound_test_' + uuid.uuid4().hex
    org, account, foreign = (str(uuid.uuid4()) for _ in range(3))
    admin = psycopg2.connect(dsn)
    with admin, admin.cursor() as q:
        q.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        q.execute(sql.SQL('SET LOCAL search_path TO {},pg_catalog').format(sql.Identifier(schema)))
        q.execute('''CREATE TABLE organizations(id uuid PRIMARY KEY);
        CREATE TABLE wa_accounts(id uuid PRIMARY KEY,organization_id uuid,status text,bot_enabled bool,owner_employee_id uuid);
        CREATE TABLE leads(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),organization_id uuid,phone text,phone_clean text,name text,source text,status text,quality text,last_contact_at timestamptz,UNIQUE(organization_id,phone_clean));
        CREATE TABLE wa_chats(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),organization_id uuid,account_id uuid,chat_jid text,name text,phone text,is_group bool,lead_id uuid,unread int,last_message_at timestamptz,ai_status text,ai_summary text);
        CREATE TABLE wa_messages(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),organization_id uuid,account_id uuid,chat_id uuid,direction text,body text,type text,media_url text,wa_msg_id text,ts timestamptz,prev_hash text,row_hash text);
        CREATE TABLE whatsapp_messages(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),organization_id uuid,lead_id uuid,direction text,message_text text,message_type text,media_url text,wa_message_id text,created_at timestamptz,wa_status text);''')
        q.execute((Path(__file__).parents[1] / 'migrations/2026_11_12_wa_inbound_only.sql').read_text())
        q.execute('INSERT INTO organizations VALUES(%s),(%s)', (org, foreign))
        q.execute("INSERT INTO wa_accounts VALUES(%s,%s,'connected',true,null)", (account, org))
    @contextmanager
    def connect():
        c = psycopg2.connect(dsn, options='-c search_path=' + schema + ',pg_catalog')
        try:
            with c:
                yield c
        finally:
            c.close()
    def query(text, params=()):
        with connect() as c, c.cursor() as q:
            q.execute(text, params)
            return q.fetchall() if q.description else []
    monkeypatch.setattr(incoming, 'connection', connect)
    monkeypatch.setenv('WA_INBOUND_ONLY_ACCOUNT_ID', account)
    monkeypatch.setenv('WA_INBOUND_NOT_BEFORE', str(time.time() - 60))
    monkeypatch.setenv('WA_SEND_ONLY_QUAL', '1')
    event = {'account_id': account, 'chat_jid': '971500000001@s.whatsapp.net', 'from': '971500000001', 'wa_msg_id': 'source-1', 'body': 'Hello, I need an apartment in Dubai', 'timestamp': time.time() - 2}
    try:
        yield org, foreign, event, query
    finally:
        assert schema.startswith('wa_inbound_test_') and len(schema) == 48
        with admin, admin.cursor() as q:
            q.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
        admin.close()


def providers(monkeypatch, callback=None, failure=False):
    import company_agent_runtime as runtime
    import wa_gateway
    calls = []
    def model(name, text, **kwargs):
        calls.append(('model', name, text))
        if callback:
            callback(kwargs['session'])
        return 'Which area do you prefer', 0.01
    def send(path, payload):
        calls.append(('send', path, payload))
        return {'ok': False, 'error': 'timeout'} if failure else {'ok': True, 'message_id': 'actual-wa-reply'}
    monkeypatch.setattr(runtime, 'run', model)
    monkeypatch.setattr(runtime, 'last_run_meta', lambda: {'state': 'ok'})
    monkeypatch.setattr(runtime, 'budget_ok', lambda: True)
    monkeypatch.setattr(wa_gateway, '_post', send)
    return calls


def test_new_customer_atomic_both_views_dedupe_and_tenant_fence(channel):
    org, foreign, event, query = channel
    with pytest.raises(ValueError):
        incoming.ingest(foreign, event)
    assert incoming.ingest(org, event)['bot'] == 'queued'
    assert incoming.ingest(org, event) == {'duplicate': True}
    assert query('SELECT count(*) FROM leads')[0][0] == 1
    assert query('SELECT body,wa_msg_id FROM wa_messages') == [(event['body'], event['wa_msg_id'])]
    assert query('SELECT message_text,wa_message_id,wa_status FROM whatsapp_messages') == [(event['body'], event['wa_msg_id'], 'received')]
    assert query('SELECT count(*) FROM wa_chats WHERE lead_id IS NOT NULL')[0][0] == 1


def test_success_has_actual_transport_id_and_no_duplicate_send(channel, monkeypatch):
    org, _, event, query = channel
    calls = providers(monkeypatch)
    incoming.ingest(org, event)
    assert incoming.process_one(org)
    assert incoming.process_one(org) is False
    assert [c[0] for c in calls] == ['model', 'send']
    assert query('SELECT status,reply_message_id,cost_usd FROM wa_inbound_jobs')[0][:2] == ('accepted', 'actual-wa-reply')
    assert query("SELECT wa_message_id FROM whatsapp_messages WHERE direction='outbound'") == [('actual-wa-reply',)]
    assert query("SELECT wa_msg_id FROM wa_messages WHERE direction='outbound'") == [('actual-wa-reply',)]
    # Gateway echoes cannot create a second row or human takeover.
    assert incoming.ingest(org, {**event, 'direction': 'outbound', 'wa_msg_id': 'actual-wa-reply'}) == {'duplicate': True}
    assert query('SELECT human_hold FROM wa_inbound_states') == [(False,)]


def test_unknown_send_keeps_draft_without_faking_sent_or_retry(channel, monkeypatch):
    org, _, event, query = channel
    calls = providers(monkeypatch, failure=True)
    incoming.ingest(org, event)
    incoming.process_one(org)
    assert query('SELECT status,reply FROM wa_inbound_jobs') == [('needs_review', 'Which area do you prefer')]
    assert query("SELECT count(*) FROM whatsapp_messages WHERE direction='outbound'")[0][0] == 0
    incoming.ingest(org, {**event, 'wa_msg_id': 'source-2'})
    incoming.process_one(org)
    assert [c[0] for c in calls] == ['model', 'send']


def test_optout_manual_handover_history_groups_record_without_reply(channel, monkeypatch):
    org, _, event, query = channel
    calls = providers(monkeypatch)
    for index, extra in enumerate([
        {'timestamp': time.time() - 86401},
        {'is_group': True, 'chat_jid': '123@g.us'},
        {'body': 'stop'},
        {'body': 'A subsequent message'},
        {'direction': 'outbound', 'body': 'human response'},
    ]):
        result = incoming.ingest(org, {**event, 'wa_msg_id': str(index), **extra})
        assert result.get('bot') != 'queued'
    incoming.process_one(org)
    assert calls == []
    assert query('SELECT count(*) FROM wa_messages')[0][0] == 5
    assert query('SELECT count(*) FROM whatsapp_messages')[0][0] == 4


def test_human_reply_during_generation_stops_send(channel, monkeypatch):
    org, _, event, query = channel
    def handover(session):
        incoming.ingest(org, {**event, 'direction': 'outbound', 'wa_msg_id': 'human', 'body': 'I will take this'})
    calls = providers(monkeypatch, callback=handover)
    incoming.ingest(org, event)
    incoming.process_one(org)
    assert [c[0] for c in calls] == ['model']
    assert query('SELECT status,error_code FROM wa_inbound_jobs') == [('observe_only', 'handover_before_send')]


def test_unknown_model_never_replays_and_input_stays_saved(channel, monkeypatch):
    org, _, event, query = channel
    def fail(session):
        session['uncertain'] = True
        raise TimeoutError()
    calls = providers(monkeypatch, callback=fail)
    incoming.ingest(org, event)
    incoming.process_one(org)
    incoming.process_one(org)
    assert query('SELECT status,error_code FROM wa_inbound_jobs') == [('needs_review', 'provider_outcome_unknown')]
    assert [c[0] for c in calls] == ['model']
    assert query('SELECT count(*) FROM whatsapp_messages')[0][0] == 1


def test_crm_record_failure_rolls_back_entire_event(channel):
    org, _, event, query = channel
    query('ALTER TABLE whatsapp_messages ADD CONSTRAINT force_failure CHECK(false)')
    with pytest.raises(psycopg2.errors.CheckViolation):
        incoming.ingest(org, event)
    for table in ('leads', 'wa_messages', 'wa_chats', 'wa_inbound_jobs'):
        assert query('SELECT count(*) FROM ' + table)[0][0] == 0


def test_concurrent_retries_make_only_one_job_and_both_messages(channel):
    org, _, event, query = channel
    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(lambda _: incoming.ingest(org, event), range(4)))
    assert sum(bool(o.get('duplicate')) for o in outcomes) == 3
    for table in ('leads', 'wa_messages', 'whatsapp_messages', 'wa_inbound_jobs'):
        assert query('SELECT count(*) FROM ' + table)[0][0] == 1


def test_disabled_account_and_unresolved_phone_log_without_model(channel, monkeypatch):
    org, _, event, query = channel
    calls = providers(monkeypatch)
    query('UPDATE wa_accounts SET bot_enabled=false')
    assert incoming.ingest(org, event)['bot'] == 'observe_only'
    query('UPDATE wa_accounts SET bot_enabled=true')
    assert incoming.ingest(org, {**event, 'chat_jid': '123456789@lid', 'from': '123456789', 'wa_msg_id': 'lid'})['bot'] == 'observe_only'
    incoming.process_one(org)
    assert calls == []
    assert query('SELECT count(*) FROM wa_messages')[0][0] == 2
    assert query('SELECT count(*) FROM leads')[0][0] == 1


def test_expired_queued_message_is_not_sent_the_next_day(channel, monkeypatch):
    org, _, event, query = channel
    calls = providers(monkeypatch)
    incoming.ingest(org, event)
    query("UPDATE wa_inbound_jobs SET created_at=now()-interval '25 hours'")
    incoming.process_one(org)
    assert calls == []


def test_media_reference_and_original_body_survive_in_both_crm_views(channel):
    org, _, event, query = channel
    incoming.ingest(org, {**event, 'type': 'document', 'media_url': '/media/valid.pdf'})
    assert query('SELECT media_url FROM wa_messages') == [('/api/wa/media/valid.pdf',)]
    assert query('SELECT media_url FROM whatsapp_messages') == [('/api/wa/media/valid.pdf',)]


def test_reconnect_retains_fresh_inbound_until_connected(channel, monkeypatch):
    org, _, event, query = channel
    calls = providers(monkeypatch)
    incoming.ingest(org, event)
    query("UPDATE wa_accounts SET status='disconnected'")
    assert incoming.process_one(org) is False
    assert query('SELECT status FROM wa_inbound_jobs') == [('queued',)]
    assert calls == []
    query("UPDATE wa_accounts SET status='connected'")
    incoming.process_one(org)
    assert [c[0] for c in calls] == ['model', 'send']


def test_budget_reservation_rejection_has_no_transport_and_keeps_inbound(channel, monkeypatch):
    org, _, event, query = channel
    def reject(session):
        raise RuntimeError('سقف صرف المساعد الحالي لا يكفي لهذا الطلب')
    calls = providers(monkeypatch, callback=reject)
    incoming.ingest(org, event)
    incoming.process_one(org)
    assert query('SELECT error_code FROM wa_inbound_jobs') == [('daily_budget_limit',)]
    assert [c[0] for c in calls] == ['model']
    assert query('SELECT count(*) FROM whatsapp_messages')[0][0] == 1


def test_customer_catalogue_capability_and_partial_round_cost_are_preserved(channel, monkeypatch):
    org, _, event, query = channel
    def reject_after_read(session):
        assert session['enable_catalog'] is True
        assert session['catalog_audience'] == 'customer'
        assert not session.get('enable_team_handoff') and not session.get('enable_account_form')
        error = RuntimeError('سقف صرف المساعد الحالي لا يكفي لهذا الطلب')
        error.provider_completed_cost_usd = 0.025
        raise error
    calls = providers(monkeypatch, callback=reject_after_read)
    incoming.ingest(org, event)
    assert incoming.process_one(org)
    assert incoming.process_one(org) is False
    state, reason, cost = query('SELECT status,error_code,cost_usd FROM wa_inbound_jobs')[0]
    assert state == 'failed' and reason == 'daily_budget_limit' and float(cost) == 0.025
    assert [c[0] for c in calls] == ['model']
