"""Opt-in: verify the real migration inside a rolled-back, unique PostgreSQL schema."""
import os
from pathlib import Path
import uuid

import psycopg2
from psycopg2 import sql
import pytest

pytestmark = pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'), reason='isolated PostgreSQL required')


@pytest.fixture
def books():
    migration = (Path(__file__).parents[1] / 'migrations/2026_12_23_transaction_finance.sql').read_text(encoding='utf8')
    conn = psycopg2.connect(os.environ['COMPANY_WORKFLOW_TEST_DSN'])
    try:
        with conn.cursor() as q:
            schema = sql.Identifier('books_' + uuid.uuid4().hex)
            q.execute(sql.SQL('CREATE SCHEMA {}').format(schema))
            q.execute(sql.SQL('SET LOCAL search_path TO {}, pg_catalog').format(schema))
            q.execute("""
              CREATE TABLE organizations(id uuid PRIMARY KEY);
              CREATE TABLE transactions (
                id uuid PRIMARY KEY DEFAULT gen_random_uuid(), organization_id uuid,
                agent_id uuid, lead_id uuid, type text DEFAULT 'sale', property_title text,
                commission_amount numeric(15,2) DEFAULT 100, status text DEFAULT 'pending',
                collected_amount numeric(15,2) DEFAULT 0, collected_date date, payment_status text DEFAULT 'due',
                contract_date date DEFAULT '2026-01-02', created_at timestamptz DEFAULT now(), payment_method text
              );
              CREATE TABLE revenues (
                id uuid PRIMARY KEY DEFAULT gen_random_uuid(), organization_id uuid, created_by uuid,
                transaction_id uuid REFERENCES transactions(id) ON DELETE SET NULL, lead_id uuid,
                category text, label text, amount numeric(15,2), status text, entry_date date, payment_method text
              );
              CREATE TABLE expenses (id uuid PRIMARY KEY, organization_id uuid, created_by uuid);
            """)
            q.execute("INSERT INTO transactions(organization_id,status) VALUES(gen_random_uuid(),'approved') RETURNING id")
            existing = q.fetchone()[0]
            q.execute(migration)
            q.execute(migration)
            q.execute('SELECT count(*) FROM revenues WHERE transaction_id=%s', (existing,))
            assert q.fetchone() == (0,)
            yield q
    finally:
        conn.rollback()
        conn.close()


def test_one_entry_receipts_edits_and_reversal(books):
    q = books
    org, actor, key = (str(uuid.uuid4()) for _ in range(3))
    q.execute("""INSERT INTO transactions(organization_id,request_actor,request_key)
                 VALUES (%s,%s,%s) RETURNING id""", (org, actor, key))
    deal = q.fetchone()[0]
    q.execute("""INSERT INTO transactions(organization_id,request_actor,request_key)
                 VALUES (%s,%s,%s) ON CONFLICT DO NOTHING""", (org, actor, key))
    assert q.rowcount == 0
    q.execute("UPDATE transactions SET status='approved' WHERE id=%s", (deal,))
    q.execute("UPDATE transactions SET status='approved' WHERE id=%s", (deal,))
    q.execute("""UPDATE transactions SET collected_amount=30, collected_date='2026-02-04',
                 payment_status='partial' WHERE id=%s AND finance_revision=2""", (deal,))
    assert q.rowcount == 1
    q.execute("UPDATE transactions SET collected_amount=60 WHERE id=%s AND finance_revision=2", (deal,))
    assert q.rowcount == 0
    q.execute("SELECT organization_id,amount,paid_amount,status,entry_date::text,paid_date::text FROM revenues")
    assert q.fetchall() == [(org, 100, 30, 'pending', '2026-01-02', '2026-02-04')]
    q.execute("UPDATE transactions SET commission_amount=95, type='rent' WHERE id=%s", (deal,))
    q.execute("UPDATE transactions SET collected_amount=95, payment_status='collected' WHERE id=%s", (deal,))
    q.execute("SELECT amount,paid_amount,status,category FROM revenues")
    assert q.fetchall() == [(95, 95, 'paid', 'rent_commission')]
    q.execute("UPDATE transactions SET status='cancelled' WHERE id=%s", (deal,))
    q.execute("SELECT amount,paid_amount,status FROM revenues")
    assert q.fetchall() == [(95, 95, 'cancelled')]
    with pytest.raises(psycopg2.Error):
        q.execute("DELETE FROM transactions WHERE id=%s", (deal,))


def test_cross_company_conflict_rolls_back_approval(books):
    q = books
    q.execute("INSERT INTO transactions(organization_id) VALUES(gen_random_uuid()) RETURNING id")
    deal = q.fetchone()[0]
    q.execute("INSERT INTO revenues(organization_id,transaction_id,amount) VALUES(gen_random_uuid(),%s,72)", (deal,))
    q.execute('SAVEPOINT before_approval')
    with pytest.raises(psycopg2.Error):
        q.execute("UPDATE transactions SET status='approved' WHERE id=%s", (deal,))
    q.execute('ROLLBACK TO SAVEPOINT before_approval')
    q.execute("SELECT status,finance_revision FROM transactions WHERE id=%s", (deal,))
    assert q.fetchone() == ('pending', 0)
    q.execute('SELECT amount FROM revenues')
    assert q.fetchall() == [(72,)]


def test_delete_unpaid_cancels_before_foreign_key_detaches(books):
    q = books
    q.execute("INSERT INTO transactions(organization_id,status) VALUES(gen_random_uuid(),'completed') RETURNING id")
    deal = q.fetchone()[0]
    q.execute('DELETE FROM transactions WHERE id=%s', (deal,))
    q.execute('SELECT transaction_id,status,reversed_transaction_id FROM revenues')
    assert q.fetchall() == [(None, 'cancelled', deal)]
