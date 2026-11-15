"""Real transactions, two tenants, concurrency and whole-batch rollover."""
import os
import uuid
from pathlib import Path
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import psycopg2
from psycopg2 import sql
import pytest
import lead_batches as batches
from company_workflows import WorkflowError

pytestmark = pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'), reason='Explicit isolated PostgreSQL required')


@pytest.fixture
def batch_db(monkeypatch):
    dsn = os.environ['COMPANY_WORKFLOW_TEST_DSN']
    schema = 'batch_test_' + uuid.uuid4().hex
    org, other, owner, employee, second = (str(uuid.uuid4()) for _ in range(5))
    admin = psycopg2.connect(dsn)
    with admin, admin.cursor() as q:
        q.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        q.execute(sql.SQL('SET LOCAL search_path TO {},pg_catalog').format(sql.Identifier(schema)))
        q.execute('''CREATE TABLE organizations(id uuid PRIMARY KEY);
          CREATE TABLE employees(id uuid PRIMARY KEY,organization_id uuid,full_name text,role text,is_active bool DEFAULT true,is_locked bool DEFAULT false,last_lead_assigned_at timestamptz);
          CREATE TABLE leads(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),organization_id uuid,assigned_to uuid,status text DEFAULT 'new',is_active bool DEFAULT true,
            assigned_at timestamptz,updated_at timestamptz,created_at timestamptz DEFAULT now(),source text,ad_campaign_id uuid,campaign_id uuid,facebook_form_id text,utm_medium text);
          CREATE TABLE lead_status_history(organization_id uuid,lead_id uuid,employee_id uuid,new_status text,changed_at timestamptz DEFAULT now());
          CREATE TABLE actions_log(organization_id uuid,lead_id uuid,employee_id uuid,action text,details jsonb,created_at timestamptz DEFAULT now());''')
        q.execute('''CREATE TABLE activity_feed(id uuid DEFAULT gen_random_uuid(),organization_id uuid,employee_id uuid,event_type text,title text,message text,icon text,is_public bool,metadata jsonb);''')
        q.execute((Path(__file__).parents[1]/'migrations/2026_11_13_lead_batches.sql').read_text())
        q.execute((Path(__file__).parents[1]/'migrations/2026_11_16_fresh_lead_routing.sql').read_text().replace('public.', schema + '.'))
        q.execute('INSERT INTO organizations VALUES(%s),(%s)', (org, other))
        q.execute("INSERT INTO employees(id,organization_id,full_name,role) VALUES(%s,%s,'Owner','owner'),(%s,%s,'Agent','sales_agent'),(%s,%s,'Foreign','sales_agent')", (owner, org, employee, org, second, other))
    @contextmanager
    def connection():
        conn = psycopg2.connect(dsn, options='-c search_path='+schema+',pg_catalog')
        try:
            with conn:
                yield conn
        finally:
            conn.close()
    monkeypatch.setattr(batches, 'connection', connection)
    monkeypatch.setenv('LEAD_BATCHES_ENABLED', '1')
    monkeypatch.setenv('DEFAULT_ORG_ID', org)
    import sales_targets, core
    monkeypatch.setattr(sales_targets, 'ENFORCE', False)
    monkeypatch.setattr(core, 'hidden_lead_owner_ids', lambda actor: set())
    monkeypatch.setattr(core, 'agent_is_observing', lambda: False)
    monkeypatch.setattr(core, 'send_push_to_employee', lambda *a, **k: None)
    try:
        yield org, other, owner, employee, second, connection
    finally:
        with admin, admin.cursor() as q:
            q.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
        admin.close()


def seed(db, n=150):
    org, other, owner, agent, second, conn = db
    with conn() as c, c.cursor() as q:
        q.execute("INSERT INTO leads(organization_id,source,created_at) SELECT %s,'manual',now()-interval '1 day' FROM generate_series(1,%s)", (org, n))
        q.execute("INSERT INTO leads(organization_id,source) SELECT %s,'facebook_lead_ad' FROM generate_series(1,10)", (org,))
        q.execute("INSERT INTO leads(organization_id,source) VALUES(%s,'facebook_lead_ad')", (other,))


def results(db, count):
    org, _, _, agent, _, conn = db
    with conn() as c, c.cursor() as q:
        q.execute('''INSERT INTO lead_status_history(organization_id,lead_id,employee_id,new_status)
          SELECT i.organization_id,i.lead_id,%s,'interested' FROM lead_work_batch_items i
          JOIN lead_work_batches b ON b.id=i.batch_id WHERE b.organization_id=%s AND b.status='active'
          AND i.outcome IS NULL ORDER BY i.lead_id LIMIT %s''', (agent, org, count))
        q.execute("UPDATE leads SET status='interested' WHERE id IN (SELECT lead_id FROM lead_status_history)")


def test_all_fifty_results_roll_over_once_and_keep_followups(batch_db):
    org, other, owner, agent, second, conn = batch_db
    seed(batch_db)
    assert batches.tick(org)['assigned'] == 50
    with conn() as c, c.cursor() as q:
        q.execute("SELECT count(*) FROM leads WHERE organization_id=%s AND assigned_to=%s AND source='facebook_lead_ad'", (org, agent))
        assert q.fetchone()[0] == 10
    results(batch_db, 49)
    assert batches.tick(org)['assigned'] == 0
    row = batches.overview(org, agent)['batches'][0]
    assert (row['total'], row['recorded']) == (50, 49)
    results(batch_db, 1)
    with ThreadPoolExecutor(6) as pool:
        counts = list(pool.map(lambda _: batches.tick(org)['assigned'], range(6)))
    assert sum(counts) == 50
    with conn() as c, c.cursor() as q:
        q.execute("SELECT count(*) FROM leads WHERE organization_id=%s AND assigned_to=%s AND status='interested'", (org, agent))
        assert q.fetchone()[0] == 50
        q.execute('SELECT count(*) FROM lead_work_batches WHERE organization_id=%s', (org,))
        assert q.fetchone()[0] == 2
        q.execute("SELECT count(*),sum((metadata->>'count')::int) FROM activity_feed WHERE organization_id=%s AND employee_id=%s", (org,agent))
        assert q.fetchone() == (2,100)
        q.execute('SELECT count(*) FROM leads WHERE organization_id=%s AND assigned_to IS NOT NULL', (other,))
        assert q.fetchone()[0] == 0
    assert len(batches.queue_ids(org, agent, followups=True)) == 1
    with pytest.raises(WorkflowError):
        batches.overview(org, second)
    with pytest.raises(WorkflowError):
        batches.overview(other, agent, second)


def test_old_history_and_messages_do_not_count_and_partial_batch_waits(batch_db):
    org, _, _, agent, _, conn = batch_db
    seed(batch_db, 3)
    with conn() as c, c.cursor() as q:
        q.execute("INSERT INTO lead_status_history SELECT organization_id,id,%s,'contacted',now()-interval '1 day' FROM leads", (agent,))
        q.execute("INSERT INTO actions_log SELECT organization_id,id,%s,'whatsapp_sent','{}',now() FROM leads", (agent,))
    assert batches.tick(org)['assigned'] == 13
    assert batches.tick(org)['assigned'] == 0
    row = batches.overview(org, agent)['batches'][0]
    assert (row['total'], row['recorded']) == (13, 0)
    results(batch_db, 13)
    assert batches.tick(org)['assigned'] == 0
    assert batches.overview(org, agent)['batches'][0]['id'] == row['id']


def test_reassigned_item_is_replaced_without_reclaiming_it(batch_db):
    org, _, owner, agent, _, conn = batch_db
    seed(batch_db)
    batches.tick(org)
    with conn() as c, c.cursor() as q:
        q.execute('UPDATE leads SET assigned_to=%s WHERE id=(SELECT lead_id FROM lead_work_batch_items LIMIT 1) RETURNING id', (owner,))
        moved = q.fetchone()[0]
    assert batches.tick(org)['assigned'] == 1
    assert batches.overview(org, agent)['batches'][0]['total'] == 50
    with conn() as c, c.cursor() as q:
        q.execute('SELECT assigned_to FROM leads WHERE id=%s', (moved,))
        assert str(q.fetchone()[0]) == owner
