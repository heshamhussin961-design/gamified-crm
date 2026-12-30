"""Quote transactions in an isolated schema, discarded by rollback."""
import os
from pathlib import Path
import re
from uuid import uuid4

import psycopg2
from psycopg2 import sql
from psycopg2.extras import Json
import pytest

from offer_inventory import evidence

pytestmark = pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'), reason='Isolated PostgreSQL only')
MIGRATION = Path('migrations/2026_12_23_offer_inventory.sql')


@pytest.fixture
def inventory():
    db = psycopg2.connect(os.environ['COMPANY_WORKFLOW_TEST_DSN'])
    org, agent, unit, project = (str(uuid4()) for _ in range(4))
    ns = sql.Identifier('test_offer_' + uuid4().hex)
    try:
        with db.cursor() as cur:
            cur.execute(sql.SQL('CREATE SCHEMA {}').format(ns))
            cur.execute(sql.SQL('SET LOCAL search_path TO {},pg_catalog').format(ns))
            cur.execute('''CREATE TABLE organizations(id uuid PRIMARY KEY);
                CREATE TABLE employees(id uuid PRIMARY KEY, organization_id uuid, is_active boolean, role text);
                CREATE TABLE owners(id uuid PRIMARY KEY);
                CREATE TABLE leads(id uuid PRIMARY KEY, organization_id uuid);
                CREATE TABLE projects(id uuid PRIMARY KEY, organization_id uuid)''')
            schema = Path('schema_local.sql').read_text(encoding='utf8')
            for table in ['listings', 'offplan_projects', 'offers', 'offer_items']:
                cur.execute(re.search(r'CREATE TABLE IF NOT EXISTS ' + table + r' \([\s\S]+?\n\);', schema)[0])
                cur.execute(sql.SQL('ALTER TABLE {} ADD COLUMN organization_id uuid').format(sql.Identifier(table)))
            cur.execute('ALTER TABLE offplan_projects ADD COLUMN source text, ADD COLUMN source_sale_status text')
            cur.execute('INSERT INTO organizations VALUES(%s)', (org,))
            cur.execute("SELECT set_config('request.jwt.claims',%s,true)", (Json({'organization_id': org}),))
            cur.execute("INSERT INTO employees VALUES(%s,%s,true,'sales_agent')", (agent, org))
            cur.execute("INSERT INTO listings (id,organization_id,title,price) VALUES (%s,%s,'Unit',550000)", (unit,org))
            cur.execute(MIGRATION.read_text(encoding='utf8'))
            cur.execute(MIGRATION.read_text(encoding='utf8'))
            cur.execute("""INSERT INTO offplan_projects (id,organization_id,name,price_from,status,total_units)
                         VALUES (%s,%s,'Project',400000,'active',12)""", (project, org))
            items = []
            for table, key in [('listings','listing_id'), ('offplan_projects','offplan_id')]:
                cur.execute(sql.SQL('SELECT to_jsonb(t) FROM {} t').format(sql.Identifier(table)))
                row = cur.fetchone()[0]
                snapshot = {k:row[k] for k in ('price', 'price_from', 'id', 'currency') if k in row}
                snapshot.update(evidence(row, key == 'offplan_id'))
                items.append({key:row['id'], 'version':row['updated_at'], 'snapshot':snapshot})
            yield cur, {'token':str(uuid4()),'agent_id':agent}, items
    finally:
        db.rollback()
        db.close()


def create(cur, offer, items):
    cur.execute('SELECT create_inventory_offer(%s,%s)', (Json(offer), Json(items)))
    return cur.fetchone()[0]


def test_both_links_and_authoritative_dates_commit_together(inventory):
    cur, offer, items = inventory
    result = create(cur, offer, items)
    cur.execute('''SELECT listing_id::text,offplan_id::text,snapshot,sort_order
                   FROM offer_items WHERE offer_id=%s ORDER BY sort_order''', (result['id'],))
    assert cur.fetchall() == [(items[0]['listing_id'], None, items[0]['snapshot'], 0),
                              (None, items[1]['offplan_id'], items[1]['snapshot'], 1)]
    cur.execute('SELECT price_recorded_at FROM listings')
    assert cur.fetchone()[0] is None
    cur.execute("UPDATE listings SET price=125 RETURNING price_recorded_at")
    assert cur.fetchone()[0] is not None


@pytest.mark.parametrize('change', [
    "UPDATE listings SET status='reserved'", "UPDATE listings SET price=1",
    "UPDATE offplan_projects SET sold_units=total_units",
    "UPDATE offplan_projects SET source_sale_status='out_of_stock'",
    "UPDATE listings SET organization_id=gen_random_uuid()",
    "UPDATE employees SET is_active=false",
    "UPDATE offplan_projects SET updated_at=now() - interval '1 day'",
])
def test_concurrent_change_rejects_whole_offer_not_just_one_item(inventory, change):
    cur, offer, items = inventory
    cur.execute(change)
    assert create(cur, offer, items) == {'error':'inventory_changed'}
    cur.execute('SELECT (SELECT count(*) FROM offers), (SELECT count(*) FROM offer_items)')
    assert cur.fetchone() == (0, 0)


def test_rollback_on_item_failure_preserves_prior_offers(inventory):
    cur, offer, items = inventory
    first = create(cur, offer, items[:1])
    cur.execute('ALTER TABLE offer_items ADD CONSTRAINT first_only CHECK (sort_order=0)')
    cur.execute('SAVEPOINT before_failure')
    with pytest.raises(psycopg2.errors.CheckViolation):
        create(cur, {**offer,'token':str(uuid4())}, items)
    cur.execute('ROLLBACK TO SAVEPOINT before_failure')
    cur.execute('SELECT id::text FROM offers')
    assert cur.fetchall() == [(first['id'],)]
