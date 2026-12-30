"""One disposable loopback DB. Real selectors, PostgREST RPC and public quote reads."""
from contextlib import closing
import os
from pathlib import Path
import re
import time
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import urlparse
from uuid import uuid4

import psycopg2
from psycopg2 import sql
from postgrest import SyncPostgrestClient
import pytest
import requests

pytestmark = pytest.mark.skipif(not os.getenv('INVENTORY_TEST_URL'),
                                reason='Dedicated local inventory PostgREST fixture required')
ROOT = Path(__file__).resolve().parents[1]
DB_NAME = 'crm_inventory_test_saeb'


def _prepare(q, org, agent):
    q.execute("SELECT current_database(), to_regclass('public.offers'), to_regclass('public.employees')")
    assert q.fetchone() == (DB_NAME, None, None)
    q.execute("""
        CREATE TABLE organizations(id uuid PRIMARY KEY);
        CREATE TABLE employees(id uuid PRIMARY KEY, organization_id uuid, role text, full_name text,
            is_active bool DEFAULT true, is_locked bool DEFAULT false, email text,
            work_email text, job_title text, brn_number text, avatar_url text);
        CREATE TABLE owners(id uuid PRIMARY KEY);
        CREATE TABLE developers(id uuid PRIMARY KEY, organization_id uuid);
        CREATE TABLE leads(id uuid PRIMARY KEY, organization_id uuid, name text, phone text);
        CREATE TABLE projects(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), organization_id uuid);
        CREATE TABLE wa_accounts(id uuid PRIMARY KEY, organization_id uuid, status text);
        CREATE TABLE admin_audit_log(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), organization_id uuid,
            admin_id uuid, action text, target_type text, target_id uuid, ip_address text,
            user_agent text, details jsonb);
    """)
    schema = (ROOT / 'schema_local.sql').read_text(encoding='utf8')
    for table in ('listings', 'offplan_projects', 'offers', 'offer_items'):
        q.execute(re.search(r'CREATE TABLE IF NOT EXISTS ' + table + r' \([\s\S]+?\n\);', schema)[0])
        q.execute(sql.SQL('ALTER TABLE {} ADD COLUMN organization_id uuid NOT NULL').format(sql.Identifier(table)))
    for filename in ('2026_11_07_offplan_source_catalog.sql', '2026_12_23_offer_inventory.sql'):
        q.execute((ROOT / 'migrations' / filename).read_text(encoding='utf8'))
    q.execute('INSERT INTO organizations VALUES(%s)', (org,))
    q.execute("""INSERT INTO employees(id,organization_id,role,full_name,email)
                 VALUES(%s,%s,'owner','Agent','private@example.invalid')""", (agent, org))
    q.execute('INSERT INTO projects(organization_id) VALUES(%s) RETURNING id', (org,))
    parent = q.fetchone()[0]
    q.execute("""INSERT INTO listings(organization_id,title,price,project_id,reference_number)
                 VALUES(%s,'Palm',550000.25,%s,'U301')""", (org, parent))
    q.execute("""INSERT INTO offplan_projects(organization_id,name,price_from,status,total_units,
                 source,source_sale_status,source_updated_at)
                 VALUES(%s,'Palm',400000,'active',12,'reelly_chrome','on_sale','2026-03-10 14:00+04')""",
              (org,))
    q.execute("""GRANT USAGE ON SCHEMA public TO qa_read;
                 GRANT SELECT ON ALL TABLES IN SCHEMA public TO qa_read;
                 GRANT INSERT, UPDATE ON offers, offer_items TO qa_read;
                 GRANT INSERT ON admin_audit_log TO qa_read;
                 GRANT UPDATE ON employees, listings, offplan_projects, leads TO qa_read;
                 NOTIFY pgrst, 'reload schema';""")


@pytest.fixture
def inventory_db(client, fake_supabase, monkeypatch):
    import alerting
    import app
    import core
    import db_client
    from modules import offers

    dsn = os.environ['COMPANY_WORKFLOW_TEST_DSN']
    endpoint = os.environ['INVENTORY_TEST_URL']
    pg, api = urlparse(dsn), urlparse(endpoint)
    assert pg.hostname == api.hostname == '127.0.0.1' and pg.port and api.port
    assert pg.scheme == 'postgresql' and pg.path == '/' + DB_NAME and not pg.query
    assert api.scheme == 'http' and api.path in ('', '/') and not api.query
    org, agent = str(uuid4()), str(uuid4())
    with closing(psycopg2.connect(dsn)) as conn:
        # PostgREST needs committed DDL to load the real FK and function signatures.
        with conn, conn.cursor() as q:
            _prepare(q, org, agent)
        rest = SyncPostgrestClient(endpoint)
        try:
            for attempt in range(40):
                try:
                    # Wait for the write RPC itself to appear in the schema
                    # cache. A successful SELECT only proves the table exists.
                    spec = requests.get(endpoint.rstrip('/') + '/', timeout=2)
                    spec.raise_for_status()
                    assert 'post' in spec.json()['paths']['/rpc/create_inventory_offer']
                    rest.table('offers').select('id').limit(1).execute()
                    break
                except Exception:
                    if attempt == 39:
                        raise
                    time.sleep(.15)
            monkeypatch.setattr(fake_supabase.auth, 'get_user', lambda _: SimpleNamespace(
                user=SimpleNamespace(id=agent, email='owner@example.invalid')))
            monkeypatch.setattr(db_client, 'db', rest)
            monkeypatch.setattr(core, 'MULTI_TENANT', True)
            monkeypatch.setattr(core, 'DEFAULT_ORG_ID', org)
            monkeypatch.setattr(core, '_default_ok', None)
            monkeypatch.setattr(app, 'db', core.db)
            monkeypatch.setattr(alerting, 'send', lambda *args, **kwargs: None)
            monkeypatch.setattr(core, 'SMTP_HOST', 'mail.invalid')
            monkeypatch.setattr(core, 'SMTP_USER', 'mail@example.invalid')
            for module, name in ((offers, 'send_email'), (offers, '_notify_employee'),
                                 (offers.wa_gateway, 'send_message'), (offers.whatsapp_client, 'send_text')):
                monkeypatch.setattr(module, name, Mock(side_effect=AssertionError('Unexpected external send')))
            yield client, conn, org
            offers.send_email.assert_not_called()
            offers._notify_employee.assert_not_called()
            offers.wa_gateway.send_message.assert_not_called()
            offers.whatsapp_client.send_text.assert_not_called()
        finally:
            rest.session.close()
            core.clear_tenant()


def test_mixed_offer_keeps_original_price_and_blocks_sale_after_inventory_changes(inventory_db):
    client, conn, org = inventory_db

    def request(path, payload=None, expected=200):
        headers = ({'X-Requested-With': 'XMLHttpRequest'} if path.startswith('public/') else
                   {'Authorization': 'Bearer test.e30.test'})
        response = client.open('/api/' + path, method='GET' if payload is None else 'POST',
                               headers=headers, json=payload)
        assert response.status_code == expected, (path, response.status_code, response.json.get('message'))
        return response.json.get('data')

    unit, = request('listings?offerable=1')['listings']
    project, = request('offplan?offerable=1')['projects']
    assert unit['price_date_kind'] == 'recorded' and unit['price_source'] == 'inventory'
    assert project['price_as_of'] == '2026-03-10T10:00:00+00:00' and project['price_source'] == 'reelly'
    payload = {'title': 'Mixed', 'listing_ids': [unit['id']], 'offplan_ids': [project['id']],
               'expected_versions': {item['id']: item['updated_at'] for item in (unit, project)},
               'client_phone': '000000', 'client_email': 'client@example.invalid', 'price': 1}
    created = request('offers', payload, 201)['offer']
    path = 'offers/' + created['id']
    public = 'public/offer/' + created['token']
    saved = request(path)['offer']
    first, second = saved['items']
    assert saved['can_share'] and saved['items_count'] == 2
    assert first['listing_id'] == unit['id'] and second['offplan_id'] == project['id']
    assert first['snapshot']['price'] == 550000.25 and first['snapshot']['reference_number'] == 'U301'
    assert first['snapshot']['price_as_of'] == unit['price_as_of']
    assert second['snapshot']['price_from'] == 400000 and second['snapshot']['price_as_of'] == project['price_as_of']
    assert request(path + '/send', {'channels': ['link']}) == {'sent': [], 'public_url': created['public_url']}
    preview = request(public + '?verify=1')
    assert all(i['available'] for i in preview['items'])
    assert 'project_id' not in preview['items'][0]['snapshot'] and 'client_phone' not in preview['offer']

    with conn, conn.cursor() as q:
        q.execute('UPDATE listings SET price=570000, updated_at=now() WHERE id=%s', (unit['id'],))
    request('offers', payload, 409)
    changed = request(public + '?verify=1')['items'][0]
    assert changed['availability'] == 'price_changed' and changed['snapshot']['price'] == 550000.25
    with conn, conn.cursor() as q:
        q.execute("UPDATE listings SET status='sold' WHERE id=%s", (unit['id'],))
    assert request('listings?offerable=1')['listings'] == []
    summary, = request('offers')['offers']
    assert not summary['can_share'] and summary['unavailable_count'] == 1
    assert not request(path)['offer']['can_share']
    assert request(public + '?verify=1')['items'][0]['availability'] == 'unavailable'
    request(path + '/send', {'channels': ['whatsapp', 'email']}, 409)
    request(public + '/respond', {'item_id': first['id'], 'response': 'interested'}, 409)
    with conn.cursor() as q:
        q.execute('SELECT id::text,status,view_count,sent_at FROM offers')
        assert q.fetchall() == [(created['id'], 'draft', 0, None)]
        q.execute('SELECT organization_id::text,snapshot,client_response FROM offer_items ORDER BY sort_order')
        assert q.fetchall() == [(org, item['snapshot'], None) for item in (first, second)]
