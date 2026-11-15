"""Actual PostgreSQL: full old batches must not delay new paid enquiries."""
import uuid
from concurrent.futures import ThreadPoolExecutor

import lead_batches
from tests.test_lead_batches_postgres import batch_db, seed, pytestmark  # noqa: F401


def test_new_leads_rotate_even_with_full_old_batches_and_retry_once(batch_db):
    org, other, owner, agent, foreign, conn = batch_db
    second = str(uuid.uuid4())
    with conn() as c, c.cursor() as q:
        q.execute("INSERT INTO employees(id,organization_id,full_name,role) VALUES(%s,%s,'Second','sales_agent')", (second, org))
    seed(batch_db, 120)
    assert lead_batches.tick(org)['assigned'] == 100
    with conn() as c, c.cursor() as q:
        q.execute('SELECT id,assigned_to FROM leads WHERE organization_id=%s ORDER BY id', (org,))
        before = q.fetchall()
        q.execute('INSERT INTO lead_routing_policy(organization_id) VALUES(%s)', (org,))
        q.execute("INSERT INTO leads(organization_id,source) SELECT %s,'facebook_lead_ad' FROM generate_series(1,7)", (org,))
    with ThreadPoolExecutor(6) as pool:
        runs = list(pool.map(lambda _: lead_batches.tick(org), range(6)))
    assert sum(r['fresh_assigned'] for r in runs) == 7
    with conn() as c, c.cursor() as q:
        q.execute('SELECT id,assigned_to FROM leads WHERE organization_id=%s AND new_lead_received_at IS NULL ORDER BY id', (org,))
        assert q.fetchall() == before
        q.execute('SELECT count(*) FROM lead_work_batch_items WHERE organization_id=%s AND withdrawn_at IS NULL', (org,))
        assert q.fetchone()[0] == 100
        q.execute('SELECT employee_id,count(*) FROM lead_intake_assignments WHERE organization_id=%s GROUP BY employee_id', (org,))
        counts = dict(q.fetchall())
        assert sorted(counts.values()) == [3,4]
        assert str(foreign) not in map(str, counts)
        q.execute("INSERT INTO leads(organization_id,source) SELECT %s,'whatsapp' FROM generate_series(1,3)", (org,))
    assert lead_batches.tick(org)['fresh_assigned'] == 3
    assert lead_batches.tick(org)['fresh_assigned'] == 0
    with conn() as c, c.cursor() as q:
        q.execute('SELECT count(*) FROM lead_intake_assignments WHERE organization_id=%s GROUP BY employee_id', (org,))
        assert sorted(v[0] for v in q.fetchall()) == [5,5]
        q.execute("SELECT count(*) FROM activity_feed WHERE organization_id=%s AND event_type='lead_assigned'", (org,))
        assert q.fetchone()[0] == 10


def test_imports_old_dates_followups_owned_and_other_tenants_are_not_rerouted(batch_db):
    org, other, owner, agent, foreign, conn = batch_db
    with conn() as c, c.cursor() as q:
        q.execute('INSERT INTO lead_routing_policy(organization_id) VALUES(%s)', (org,))
        for source in ['excel_import','whatsapp_history','csv_import','bulk_import']:
            q.execute('INSERT INTO leads(organization_id,source) VALUES(%s,%s) RETURNING new_lead_received_at', (org,source))
            assert q.fetchone()[0] is None
        q.execute("INSERT INTO leads(organization_id,source,created_at) VALUES(%s,'facebook_lead_ad',now()-interval '20 days') RETURNING new_lead_received_at", (org,))
        assert q.fetchone()[0] is None
        q.execute("INSERT INTO leads(organization_id,source) VALUES(%s,'facebook_lead_ad') RETURNING new_lead_received_at", (other,))
        assert q.fetchone()[0] is None
        q.execute("INSERT INTO leads(organization_id,source,status) VALUES(%s,'whatsapp','interested') RETURNING new_lead_received_at", (org,))
        assert q.fetchone()[0] is None
        q.execute("INSERT INTO leads(organization_id,source,assigned_to) VALUES(%s,'manual',%s) RETURNING id", (org,owner))
        owned = q.fetchone()[0]
        q.execute("INSERT INTO leads(organization_id,source,is_active) VALUES(%s,'whatsapp',false)", (org,))
    assert lead_batches.tick(org)['fresh_assigned'] == 0
    with conn() as c, c.cursor() as q:
        q.execute('SELECT assigned_to FROM leads WHERE id=%s',(owned,))
        assert str(q.fetchone()[0]) == owner


def test_ads_first_inside_fresh_queue_and_inactive_rep_excluded(batch_db):
    org, _, _, _, _, conn = batch_db
    with conn() as c, c.cursor() as q:
        q.execute('INSERT INTO lead_routing_policy(organization_id) VALUES(%s)', (org,))
        q.execute("INSERT INTO employees(id,organization_id,full_name,role,is_active) VALUES(%s,%s,'Inactive','sales_agent',false)", (str(uuid.uuid4()),org))
        q.execute("INSERT INTO leads(organization_id,source) SELECT %s,'facebook_lead_ad' FROM generate_series(1,3)", (org,))
        q.execute("INSERT INTO leads(organization_id,source) SELECT %s,'manual' FROM generate_series(1,201)", (org,))
    assert lead_batches.tick(org)['fresh_assigned'] == 200
    with conn() as c, c.cursor() as q:
        q.execute("SELECT count(*) FROM leads WHERE organization_id=%s AND source='facebook_lead_ad' AND assigned_to IS NOT NULL",(org,))
        assert q.fetchone()[0] == 3
        q.execute("SELECT count(*) FROM lead_intake_assignments a JOIN employees e ON a.employee_id=e.id WHERE NOT e.is_active")
        assert q.fetchone()[0] == 0


def test_fresh_policy_does_not_allocate_old_backlog_or_open_old_batches(batch_db):
    org, _, _, _, _, conn = batch_db
    seed(batch_db, 75)
    with conn() as c, c.cursor() as q:
        q.execute('INSERT INTO lead_routing_policy(organization_id) VALUES(%s)', (org,))
        q.execute("INSERT INTO leads(organization_id,source) VALUES(%s,'facebook_lead_ad')", (org,))
    assert lead_batches.tick(org)['assigned'] == 1
    assert lead_batches.tick(org)['assigned'] == 0
    with conn() as c, c.cursor() as q:
        q.execute('SELECT count(*) FROM leads WHERE organization_id=%s AND new_lead_received_at IS NULL AND assigned_to IS NULL', (org,))
        assert q.fetchone()[0] == 85
        q.execute('SELECT count(*) FROM lead_work_batches WHERE organization_id=%s', (org,))
        assert q.fetchone()[0] == 0


def test_explicitly_excluded_test_account_receives_no_real_enquiry(batch_db):
    org, _, _, agent, _, conn = batch_db
    excluded = str(uuid.uuid4())
    with conn() as c, c.cursor() as q:
        q.execute("INSERT INTO employees(id,organization_id,full_name,role) VALUES(%s,%s,'Test account','sales_agent')", (excluded,org))
        q.execute('INSERT INTO lead_routing_policy(organization_id,excluded_employee_ids) VALUES(%s,%s::uuid[])', (org,[excluded]))
        q.execute("INSERT INTO leads(organization_id,source) SELECT %s,'facebook_lead_ad' FROM generate_series(1,3)", (org,))
    assert lead_batches.tick(org)['fresh_assigned'] == 3
    with conn() as c, c.cursor() as q:
        q.execute('SELECT employee_id,count(*) FROM lead_intake_assignments WHERE organization_id=%s GROUP BY employee_id',(org,))
        rows = q.fetchall()
        assert len(rows) == 1 and str(rows[0][0]) == agent and rows[0][1] == 3
