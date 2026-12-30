"""Real PostgREST ordering and current-batch visibility in a disposable database."""
import inspect
import os
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import psycopg2
import pytest
import requests
from flask import request
from postgrest import SyncPostgrestClient

pytestmark = pytest.mark.skipif(not os.getenv('LEAD_LIST_TEST_URL'), reason='Explicit isolated PostgREST required')


@pytest.fixture(scope='module')
def store():
    dsn = os.environ['COMPANY_WORKFLOW_TEST_DSN']
    ids = [str(uuid.uuid4()) for _ in range(7)]
    org, agent, colleague, newest, older, unrelated, batch = ids
    with psycopg2.connect(dsn) as c, c.cursor() as q:
        q.execute('''CREATE TABLE organizations(id uuid PRIMARY KEY);
          CREATE TABLE employees(id uuid PRIMARY KEY,organization_id uuid,role text,is_active bool DEFAULT true);
          CREATE TABLE projects(id uuid PRIMARY KEY,name text,slug text);
          CREATE TABLE leads(id uuid PRIMARY KEY,organization_id uuid,assigned_to uuid,status text DEFAULT 'new',
            is_active bool DEFAULT true,created_at timestamptz,assigned_at timestamptz,updated_at timestamptz,
            project_id uuid REFERENCES projects(id),contact_count integer DEFAULT 0);
          CREATE TABLE lead_notes(lead_id uuid,note_text text,created_at timestamptz,is_pinned bool);''')
        for column in ('name phone email quality source source_detail released_at offplan_project_id ad_campaign_id '
                       'facebook_form_id budget bedrooms property_type developer preferred_location nationality '
                       'language notes ai_summary lead_score created_by followup_deadline last_contact_at utm_source utm_medium utm_campaign').split():
            q.execute('ALTER TABLE leads ADD COLUMN ' + column + ' text')
        root = Path(__file__).parents[1]
        q.execute((root/'migrations/2026_11_13_lead_batches.sql').read_text())
        q.execute((root/'migrations/2026_11_16_fresh_lead_routing.sql').read_text())
        q.execute('INSERT INTO organizations VALUES(%s)', (org,))
        q.execute("INSERT INTO employees(id,organization_id,role) VALUES(%s,%s,'sales_agent'),(%s,%s,'sales_agent')", (agent,org,colleague,org))
        q.execute("INSERT INTO lead_routing_policy(organization_id,fresh_enabled_at) VALUES(%s,now()-interval '1 day')", (org,))
        q.execute('INSERT INTO lead_work_batches(id,organization_id,employee_id) VALUES(%s,%s,%s)', (batch,org,agent))
        # Old customer was reassigned NOW. The genuinely newer enquiry came
        # earlier today and must remain above it, even in the mobile batch view.
        q.execute("INSERT INTO leads(id,organization_id,assigned_to,created_at,assigned_at,updated_at) VALUES(%s,%s,%s,now()-interval '1 hour',now()-interval '1 hour',now()-interval '1 hour')", (newest,org,agent))
        q.execute("INSERT INTO leads(id,organization_id,assigned_to,created_at,assigned_at,updated_at,work_batch_id) VALUES(%s,%s,%s,now()-interval '30 days',now(),now(),%s)", (older,org,agent,batch))
        q.execute('INSERT INTO lead_work_batch_items(organization_id,batch_id,lead_id) VALUES(%s,%s,%s)', (org,batch,older))
        q.execute("INSERT INTO leads(id,organization_id,assigned_to,created_at,assigned_at) VALUES(%s,%s,%s,now(),now())", (unrelated,org,colleague))
        q.execute("NOTIFY pgrst, 'reload schema'")
    for _ in range(30):
        r = requests.get(os.environ['LEAD_LIST_TEST_URL']+'/leads?select=id,projects(id)', timeout=2)
        if r.status_code == 200:
            break
        time.sleep(.2)
    assert r.status_code == 200, r.text
    yield dsn, ids


@pytest.mark.parametrize('thread_tenant', [True, False])
def test_newest_first_for_representative_all_and_mobile_batch(store, monkeypatch, thread_tenant):
    from flask import Flask
    import core
    import lead_batches
    from modules import leads
    dsn, (org, agent, colleague, newest, older, unrelated, batch) = store

    @contextmanager
    def connection():
        with psycopg2.connect(dsn) as c:
            yield c

    monkeypatch.setattr(lead_batches, 'connection', connection)
    monkeypatch.setenv('DEFAULT_ORG_ID', org)
    monkeypatch.setenv('LEAD_BATCHES_ENABLED', '1')
    monkeypatch.setattr(core, 'get_tenant', lambda: org if thread_tenant else None)
    monkeypatch.setattr(core, '_org_for_user', lambda actor: org if actor in (agent, colleague) else None)
    monkeypatch.setattr(core, 'hidden_lead_owner_ids', lambda _: set())
    monkeypatch.setattr(leads.contact_privacy, 'masking_enabled', lambda: False)
    monkeypatch.setattr(leads, 'db', SyncPostgrestClient(os.environ['LEAD_LIST_TEST_URL']))
    app = Flask(__name__)

    def read(qs='', page=1, size=25, actor=agent):
        with app.test_request_context('/api/leads?' + qs):
            request.user_id = actor
            request.page, request.per_page = page, size
            request.page_range = ((page-1)*size, page*size-1)
            response = app.make_response(inspect.unwrap(leads.get_leads)())
            assert response.status_code == 200, response.get_json()
            return [r['id'] for r in response.get_json()['data']['leads']]

    assert read() == [newest, older]
    assert read('group=batch') == [newest, older]
    assert read('group=batch_followups') == []
    assert read('group=new_inbound') == [newest]
    assert read('group=new_inbound', page=115) == [newest]
    assert read('group=batch_followups', page=115) == []
    assert read('group=batch', page=1, size=1) == [newest]
    assert read('group=batch', page=2, size=1) == [older]
    assert read('sort=assigned_at&dir=desc') == [older, newest]
    assert read('group=batch', actor=colleague) == [unrelated]
