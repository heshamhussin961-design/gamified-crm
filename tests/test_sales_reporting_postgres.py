"""Flask → real PostgREST → PostgreSQL in a fresh, disposable loopback database."""
from contextlib import closing
from datetime import date
from decimal import Decimal
import os
from pathlib import Path
import time
from types import SimpleNamespace
from urllib.parse import urlparse
from uuid import uuid4

import psycopg2
import pytest
import requests
from postgrest import SyncPostgrestClient

pytestmark = pytest.mark.skipif(not os.getenv('SALES_REPORT_TEST_URL'),
                                reason='Dedicated sales PostgREST fixture required')

SCHEMA = """
CREATE TABLE organizations(id uuid PRIMARY KEY);
CREATE TABLE employees(
    id uuid PRIMARY KEY, organization_id uuid NOT NULL, role text, full_name text, email text,
    is_active boolean DEFAULT true, is_locked boolean DEFAULT false, title text, job_title text,
    phone text, hire_date date, level int, total_xp int, total_deals int, total_messages int, total_calls int
);
CREATE TABLE teams(id uuid PRIMARY KEY, organization_id uuid, is_private boolean, is_active boolean);
CREATE TABLE leads(
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), organization_id uuid NOT NULL, assigned_to uuid,
    created_at timestamptz, updated_at timestamptz, status text, source text, utm_campaign text,
    is_active boolean DEFAULT true
);
CREATE TABLE transactions(
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), organization_id uuid NOT NULL,
    agent_id uuid REFERENCES employees(id), lead_id uuid REFERENCES leads(id), type text DEFAULT 'sale',
    amount numeric(15,2), commission_amount numeric(15,2), commission_rate numeric(5,2),
    property_title text, contract_date date, status text DEFAULT 'pending',
    created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now(),
    approved_at timestamptz, approved_by uuid, due_date date, payment_method text,
    collected_date date, payment_status text DEFAULT 'due', collected_amount numeric(15,2) DEFAULT 0
);
CREATE TABLE revenues(
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), organization_id uuid NOT NULL, created_by uuid,
    transaction_id uuid REFERENCES transactions(id), lead_id uuid, category text, label text,
    amount numeric(15,2), entry_date date, payment_method text, status text
);
CREATE TABLE expenses(
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), organization_id uuid, created_by uuid, category text,
    expense_date date, amount numeric(15,2), status text
);
CREATE TABLE actions_log(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), organization_id uuid,
    employee_id uuid, action text, xp_earned int, created_at timestamptz);
CREATE TABLE kpi_targets(id uuid PRIMARY KEY, organization_id uuid, agent_id uuid, metric text,
    period text, target_value numeric);
CREATE TABLE personal_records(id uuid PRIMARY KEY, organization_id uuid, employee_id uuid,
    subject_type text, date_of_birth date, nationality text, address text, personal_email text,
    emergency_name text, emergency_phone text);
CREATE TABLE ad_campaigns(id uuid PRIMARY KEY, organization_id uuid, spent numeric);
CREATE TABLE admin_audit_log(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), organization_id uuid,
    admin_id uuid, action text, target_type text, target_id uuid, ip_address text, user_agent text, details jsonb);
"""


@pytest.fixture
def sales_db(client, fake_supabase, monkeypatch):
    import alerting
    import app
    import core
    import db_client
    import report_dates
    from modules import accounting, reports

    dsn = os.environ['COMPANY_WORKFLOW_TEST_DSN']
    endpoint = os.environ['SALES_REPORT_TEST_URL']
    assert urlparse(dsn).hostname == urlparse(endpoint).hostname == '127.0.0.1'
    assert urlparse(dsn).path == '/crm_sales_test_saeb'
    org, foreign, owner, rep = (str(uuid4()) for _ in range(4))
    migration = Path(__file__).parents[1] / 'migrations/2026_12_23_transaction_finance.sql'
    # The launcher discards this entire DB. DDL must be committed so PostgREST
    # can discover it and the transaction trigger can run on API writes.
    with closing(psycopg2.connect(dsn)) as conn:
        with conn, conn.cursor() as q:
            q.execute("SELECT current_database(),to_regclass('public.transactions')")
            assert q.fetchone() == ('crm_sales_test_saeb', None)
            q.execute(SCHEMA)
            q.execute(migration.read_text(encoding='utf8'))
            q.execute('INSERT INTO organizations VALUES (%s),(%s)', (org, foreign))
            q.execute("""INSERT INTO employees(id,organization_id,role,full_name) VALUES
                         (%s,%s,'owner','Owner'),(%s,%s,'sales_agent','Agent')""", (owner, org, rep, org))
            q.execute("""INSERT INTO leads(organization_id,assigned_to,created_at,status,source) VALUES
                         (%s,%s,'2026-12-31 20:00+00','closed_won','manual'),
                         (%s,%s,'2027-01-01 19:59:59.999999+00','new','manual'),
                         (%s,%s,'2027-01-01 20:00+00','new','manual'),
                         (%s,NULL,'2027-01-01 12:00+00','new','other')""",
                      (org, rep, org, rep, org, rep, foreign))
            q.execute("""INSERT INTO actions_log(organization_id,employee_id,action,xp_earned,created_at)
                         VALUES (%s,%s,'call_made',7,'2026-12-31 20:00+00'),
                                (%s,%s,'call_made',9,'2027-01-01 20:00+00')""", (org, rep, org, rep))
            q.execute("""INSERT INTO expenses(organization_id,category,expense_date,amount,status)
                         VALUES (%s,'ads','2027-01-01',7.75,'paid'),
                                (%s,'ads','2027-01-01',999,'cancelled')""", (org, org))
            q.execute("""INSERT INTO transactions(organization_id,contract_date,status,amount,
                         commission_amount,collected_amount,payment_status) VALUES
                         (%s,'2027-01-01','approved',9999,900,900,'collected')""", (foreign,))
            q.execute("""GRANT USAGE ON SCHEMA public TO qa_read;
                         GRANT SELECT ON ALL TABLES IN SCHEMA public TO qa_read;
                         GRANT INSERT, UPDATE ON transactions, revenues TO qa_read;
                         GRANT INSERT ON admin_audit_log TO qa_read;
                         NOTIFY pgrst, 'reload schema';""")
        rest = SyncPostgrestClient(endpoint)
        try:
            for attempt in range(40):
                try:
                    # A plain SELECT can succeed before PostgREST has loaded
                    # the column metadata required by the first INSERT.
                    spec = requests.get(endpoint.rstrip('/') + '/', timeout=2)
                    spec.raise_for_status()
                    assert 'post' in spec.json()['paths']['/transactions']
                    rest.table('transactions').select('id').limit(1).execute()
                    break
                except Exception:
                    if attempt == 39:
                        raise
                    time.sleep(.15)
            monkeypatch.setattr(fake_supabase.auth, 'get_user', lambda _: SimpleNamespace(
                user=SimpleNamespace(id=owner, email='owner@example.invalid')))
            monkeypatch.setattr(db_client, 'db', rest)
            monkeypatch.setattr(core, 'MULTI_TENANT', True)
            monkeypatch.setattr(app, 'db', core.db)
            monkeypatch.setattr(alerting, 'send', lambda *a, **kw: None)
            for module in (report_dates, reports, accounting):
                monkeypatch.setattr(module, 'dubai_today', lambda: date(2027, 1, 1))
            core.invalidate_private_teams()
            yield client, conn, org, rep
        finally:
            rest.session.close()
            core.clear_tenant()
            core.invalidate_private_teams()


def test_approved_collected_cancelled_deal_agrees_everywhere(sales_db):
    client, conn, org, agent = sales_db

    def api(path, body=None, method=None):
        r = client.open('/api/' + path, method=method or ('GET' if body is None else 'POST'),
                        headers={'Authorization': 'Bearer test.e30.test'}, json=body)
        assert r.status_code in (200, 201), (path, r.status_code, r.json.get('message'))
        return r.json['data']

    created = api('transactions', {'agent_id': agent, 'amount': 2500, 'commission_rate': 4,
                                   'contract_date': '2027-01-01', 'request_key': str(uuid4())})
    deal = created['transaction']['id']

    def confirm(active, cash):
        master = api('reports/master?days=1')
        assert master['leads']['total'] == 2
        assert master['employees'][0]['xp'] == 7
        totals = master['financial']
        assert totals['deals'] == active and totals['sales_total'] == active * 2500
        assert totals['commission_total'] == active * 100 and totals['revenue_total'] == cash
        assert totals['net_profit'] == cash - 7.75
        overview = api('accounts/overview')['kpis']
        ledger = api('accounts/ledger-overview?period=month')['kpis']
        assert overview['revenue'] == ledger['revenue_total'] == active * 100
        assert overview['collected'] == ledger['paid_revenue'] == cash
        assert ledger['net_profit'] == overview['net_profit'] == totals['net_profit']
        assert api('reports/section/transactions?days=1')['totals']['collected_total'] == cash
        assert api('reports/section/revenues?days=1')['totals']['amount'] == cash
        assert api('kpi')['kpis']['monthly_revenue'] == cash
        assert api('admin/dashboard/stats')['sales']['deals'] == active
        staff = api('staff/targets')['staff']
        actual = next(row['achieved'] for row in staff if row['id'] == agent)
        assert actual['calls'] == 1 and actual['deals'] == active and actual['commission'] == 100 * active

    confirm(0, 0)
    api(f'transactions/{deal}/approve', {})
    confirm(1, 0)
    payment = {'amount': '40.25', 'collected_date': '2027-01-01', 'request_key': str(uuid4())}
    api(f'transactions/{deal}/collect', payment)
    assert api(f'transactions/{deal}/collect', payment)['replayed']
    confirm(1, 40.25)
    api(f'transactions/{deal}/collect', {**payment, 'amount': '100', 'request_key': str(uuid4())})
    confirm(1, 100)
    api(f'transactions/{deal}', {'status': 'cancelled'}, method='PATCH')
    confirm(0, 0)
    with conn.cursor() as q:
        q.execute('SELECT status,paid_amount FROM revenues WHERE organization_id=%s AND transaction_id=%s',
                  (org, deal))
        assert q.fetchall() == [('cancelled', Decimal('100.00'))]
