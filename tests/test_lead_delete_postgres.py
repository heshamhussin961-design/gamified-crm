"""Flask -> real PostgREST -> PostgreSQL, in an explicitly disposable database."""
import inspect
import os
import time
import uuid
from pathlib import Path

import jwt
import psycopg2
import pytest
from flask import Flask, request
from postgrest import SyncPostgrestClient

pytestmark = pytest.mark.skipif(not os.getenv('LEAD_DELETE_TEST_URL'),
                               reason='Explicit isolated PostgREST required')
SECRET = 'isolated-lead-delete-regression-secret-20261116'
CHILDREN = ('actions_log', 'lead_notes', 'lead_status_history', 'whatsapp_messages',
            'lead_intake_assignments')


@pytest.fixture(scope='module')
def deletion_store():
    dsn = os.environ['COMPANY_WORKFLOW_TEST_DSN']
    with psycopg2.connect(dsn) as conn, conn.cursor() as q:
        q.execute('SELECT current_database()')
        assert q.fetchone()[0].startswith('crm_delete_test_'), 'Disposable database required'
        q.execute('''CREATE ROLE delete_test_api NOLOGIN;
            CREATE TABLE organizations(id uuid PRIMARY KEY);
            CREATE TABLE employees(id uuid PRIMARY KEY, organization_id uuid);
            CREATE TABLE leads(id uuid PRIMARY KEY, organization_id uuid, assigned_to uuid);
            CREATE TABLE actions_log(id uuid PRIMARY KEY, organization_id uuid,
                lead_id uuid REFERENCES leads(id));
            CREATE TABLE quests(id uuid PRIMARY KEY, organization_id uuid,
                lead_id uuid REFERENCES leads(id), status text, xp_reward integer);
            CREATE TABLE lead_intake_assignments(organization_id uuid, employee_id uuid,
                lead_id uuid PRIMARY KEY REFERENCES leads(id));
            CREATE TABLE activity_feed(id uuid PRIMARY KEY, organization_id uuid, metadata jsonb);
            CREATE TABLE deletion_blocker(lead_id uuid REFERENCES leads(id));
            CREATE TABLE system_error_logs(id uuid DEFAULT gen_random_uuid(),
                organization_id uuid, error_message text, error_stack text, endpoint text,
                method text, user_id uuid, ip_address text, user_agent text,
                created_at timestamptz DEFAULT now());''')
        for table in CHILDREN[1:4]:
            q.execute(f'''CREATE TABLE {table}(id uuid PRIMARY KEY, organization_id uuid,
                lead_id uuid REFERENCES leads(id) ON DELETE CASCADE)''')
        migration = Path(__file__).parents[1] / 'migrations/2026_11_16_lead_delete_integrity.sql'
        if os.getenv('LEAD_DELETE_TEST_BEFORE_FIX') != '1':
            q.execute(migration.read_text(encoding='utf-8'))
        for table in ('leads', 'quests', 'activity_feed', 'system_error_logs', *CHILDREN):
            q.execute(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY')
            q.execute(f'''CREATE POLICY tenant ON {table} USING
                (organization_id = (current_setting('request.jwt.claims',true)::json->>'organization_id')::uuid)''')
        q.execute('GRANT USAGE ON SCHEMA public TO delete_test_api')
        q.execute('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO delete_test_api')
        q.execute("NOTIFY pgrst, 'reload schema'")
    yield dsn


@pytest.fixture
def deletion_case(deletion_store, monkeypatch):
    import app as server
    import alerting
    import core
    import modules.leads as leads
    import modules.system_health as health

    dsn = deletion_store
    org, other, employee = (str(uuid.uuid4()) for _ in range(3))
    selected = [str(uuid.uuid4()) for _ in range(2)]
    foreign = str(uuid.uuid4())
    with psycopg2.connect(dsn) as c, c.cursor() as q:
        q.execute('INSERT INTO organizations VALUES(%s),(%s)', (org, other))
        q.execute('INSERT INTO employees VALUES(%s,%s)', (employee, org))
        for lead_id, tenant in [*( (v, org) for v in selected), (foreign, other)]:
            q.execute('INSERT INTO leads VALUES(%s,%s,%s)', (lead_id, tenant, employee))
            for table in CHILDREN:
                if table == 'lead_intake_assignments':
                    q.execute('INSERT INTO lead_intake_assignments VALUES(%s,%s,%s)', (tenant, employee, lead_id))
                else:
                    q.execute(f'INSERT INTO {table} VALUES(%s,%s,%s)', (str(uuid.uuid4()), tenant, lead_id))
            q.execute("INSERT INTO quests VALUES(%s,%s,%s,'completed',50)", (str(uuid.uuid4()), tenant, lead_id))
            q.execute('INSERT INTO activity_feed VALUES(%s,%s,jsonb_build_object(\'lead_id\',%s::text))',
                      (str(uuid.uuid4()), tenant, lead_id))
        # An unrelated event, plus a foreign tenant reference, must survive cleanup.
        q.execute("INSERT INTO activity_feed VALUES(%s,%s,'{}'),(%s,%s,jsonb_build_object('lead_id',%s::text))",
                  (str(uuid.uuid4()), org, str(uuid.uuid4()), other, selected[0]))

    real = SyncPostgrestClient(os.environ['LEAD_DELETE_TEST_URL'])
    real.auth(jwt.encode({'role': 'delete_test_api', 'organization_id': org,
                          'exp': int(time.time()) + 300}, SECRET, algorithm='HS256'))
    for attempt in range(30):
        try:
            real.table('leads').select('id').limit(1).execute()
            break
        except Exception:
            if attempt == 29: raise
            time.sleep(.2)
    monkeypatch.setattr(leads, 'db', real)
    monkeypatch.setattr(server, 'db', real)
    monkeypatch.setattr(health, 'db', real)
    monkeypatch.setattr(leads, 'hidden_lead_owner_ids', lambda _: set())
    monkeypatch.setattr(core, 'get_tenant', lambda: org)
    monkeypatch.setattr(alerting, 'send', lambda *a, **k: None)
    flask = Flask(__name__)
    flask.after_request(server.record_server_error_response)
    flask.register_error_handler(Exception, server.handle_global_exception)
    flask.add_url_rule('/api/leads/<lead_id>', view_func=inspect.unwrap(leads.admin_delete_lead), methods=['DELETE'])
    flask.add_url_rule('/api/leads/delete-multiple', view_func=inspect.unwrap(leads.admin_delete_multiple_leads), methods=['POST'])

    @flask.before_request
    def actor():
        request.user_id = employee

    yield dsn, flask.test_client(), org, other, selected, foreign
    real.session.close()


@pytest.mark.parametrize('bulk', [False, True])
def test_deletion_cleans_children_and_preserves_tasks_and_other_tenant(deletion_case, bulk):
    dsn, client, org, other, selected, foreign = deletion_case
    ids = selected if bulk else selected[:1]
    response = (client.post('/api/leads/delete-multiple', json={'ids': ids}) if bulk
                else client.delete('/api/leads/' + ids[0]))
    assert response.status_code == 200, response.json
    with psycopg2.connect(dsn) as c, c.cursor() as q:
        for table in ('leads', *CHILDREN):
            key = 'id' if table == 'leads' else 'lead_id'
            q.execute(f'SELECT count(*) FROM {table} WHERE {key}=ANY(%s::uuid[])', (ids,))
            assert q.fetchone()[0] == 0, table
        q.execute('SELECT count(*) FROM quests WHERE organization_id=%s AND lead_id IS NULL AND status=\'completed\' AND xp_reward=50', (org,))
        assert q.fetchone()[0] == len(ids)
        q.execute("SELECT count(*) FROM activity_feed WHERE organization_id=%s AND metadata->>'lead_id'=ANY(%s)", (org, ids))
        assert q.fetchone()[0] == 0
        q.execute('SELECT count(*) FROM activity_feed WHERE organization_id=%s', (other,))
        assert q.fetchone()[0] == 2
        q.execute('SELECT count(*) FROM leads WHERE id=%s', (foreign,))
        assert q.fetchone()[0] == 1
        q.execute('SELECT count(*) FROM system_error_logs WHERE organization_id=%s', (org,))
        assert q.fetchone()[0] == 0


@pytest.mark.parametrize('bulk', [False, True])
def test_failed_delete_rolls_back_every_row_and_records_one_error(deletion_case, bulk):
    from datetime import datetime, timezone
    from modules.system_health import _server_errors

    dsn, client, org, _, selected, _ = deletion_case
    with psycopg2.connect(dsn) as c, c.cursor() as q:
        q.execute('INSERT INTO deletion_blocker VALUES(%s)', (selected[0],))
    response = (client.post('/api/leads/delete-multiple', json={'ids': selected}) if bulk
                else client.delete('/api/leads/' + selected[0]))
    assert response.status_code == 500
    with psycopg2.connect(dsn) as c, c.cursor() as q:
        for table in ('leads', 'quests', *CHILDREN):
            key = 'id' if table == 'leads' else 'lead_id'
            q.execute(f'SELECT count(*) FROM {table} WHERE {key}=ANY(%s::uuid[])', (selected,))
            assert q.fetchone()[0] == 2, table
        q.execute("SELECT count(*) FROM activity_feed WHERE organization_id=%s AND metadata->>'lead_id'=ANY(%s)", (org, selected))
        assert q.fetchone()[0] == 2
        q.execute('SELECT error_message,error_stack FROM system_error_logs WHERE organization_id=%s', (org,))
        errors = q.fetchall()
        assert len(errors) == 1
        assert '23503' in errors[0][0] and 'APIError' in errors[0][1]
    assert _server_errors(datetime.now(timezone.utc))['last_24h'] == 1


@pytest.mark.parametrize('bulk', [False, True])
def test_foreign_tenant_lead_is_not_deleted(deletion_case, bulk):
    dsn, client, _, _, _, foreign = deletion_case
    response = (client.post('/api/leads/delete-multiple', json={'ids': [foreign]}) if bulk
                else client.delete('/api/leads/' + foreign))
    assert response.status_code == 200
    with psycopg2.connect(dsn) as c, c.cursor() as q:
        q.execute('SELECT count(*) FROM leads WHERE id=%s', (foreign,))
        assert q.fetchone()[0] == 1
