"""Real persistence, owner provisioning, concurrent isolation and direct SQL grants."""
import os
import uuid
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import psycopg2
from psycopg2 import sql
from psycopg2.extras import Json
import pytest
import core
import mobile_review as review

pytestmark = pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'), reason='Explicit isolated PostgreSQL required')


@pytest.fixture
def review_db(monkeypatch):
    dsn = os.environ['COMPANY_WORKFLOW_TEST_DSN']
    schema = 'review_test_' + uuid.uuid4().hex
    admin = psycopg2.connect(dsn)
    with admin, admin.cursor() as cur:
        cur.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        cur.execute(sql.SQL('SET LOCAL search_path TO {},pg_catalog').format(sql.Identifier(schema)))
        cur.execute((Path(__file__).parents[1] / 'migrations/2026_11_13_mobile_review.sql').read_text())
        cur.execute('CREATE TABLE employees(id uuid, email text); CREATE TABLE leads(id uuid, name text);')
        cur.execute("INSERT INTO leads VALUES(gen_random_uuid(),'PRIVATE CUSTOMER')")
    @contextmanager
    def connection():
        conn = psycopg2.connect(dsn, options='-c search_path=' + schema + ',pg_catalog')
        try:
            with conn:
                yield conn
        finally:
            conn.close()
    monkeypatch.setattr(review, 'connection', connection)
    yield connection
    with admin, admin.cursor() as cur:
        cur.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
    admin.close()


def test_preparation_no_password_no_employee_and_user_activation(client, review_db, monkeypatch):
    import db_client
    monkeypatch.setattr(core, 'is_accounts_owner', lambda _: True)
    monkeypatch.setattr(core, '_verify_token_cached', lambda _: ('test-user-id', SimpleNamespace(app_metadata={})))
    monkeypatch.setattr(core, 'mfa_incomplete', lambda *a: False)
    uid = str(uuid.uuid4())
    user = SimpleNamespace(id=uid, email=review.EMAIL, app_metadata={'crm_review_scope': review.SCOPE})
    provider = Mock()
    provider.create_user.return_value = SimpleNamespace(user=user)
    provider.get_user_by_id.return_value = SimpleNamespace(user=user)
    monkeypatch.setattr(db_client, 'supabase_auth', SimpleNamespace(auth=SimpleNamespace(admin=provider)))
    headers = {'Authorization': 'Bearer owner-test'}
    assert client.post('/api/admin/mobile-review', headers=headers, json={}).get_json()['data']['created']
    assert not client.post('/api/admin/mobile-review', headers=headers, json={}).get_json()['data']['created']
    provider.create_user.assert_called_once()
    assert 'password' not in provider.create_user.call_args.args[0]
    with review_db() as conn, conn.cursor() as cur:
        cur.execute('SELECT count(*) FROM employees'); assert cur.fetchone()[0] == 0
        cur.execute('SELECT name FROM leads'); assert cur.fetchone()[0] == 'PRIVATE CUSTOMER'
        cur.execute('SELECT active FROM mobile_review_accounts'); assert cur.fetchone()[0] is False
    assert client.patch('/api/admin/mobile-review', headers=headers, json={'password': 'short'}).status_code == 400
    provider.update_user_by_id.assert_not_called()
    result = client.patch('/api/admin/mobile-review', headers=headers, json={'password': 'Test-fixture-only-123'})
    assert result.get_json()['data']['active']
    assert 'Test-fixture-only' not in result.get_data(as_text=True)
    with review_db() as conn, conn.cursor() as cur:
        cur.execute('SELECT state,active FROM mobile_review_accounts'); state, active = cur.fetchone()
        assert active and 'password' not in str(state)


def test_real_store_enforces_each_identity_and_preserves_customer(client, review_db, monkeypatch):
    ids = [str(uuid.uuid4()), str(uuid.uuid4())]
    with review_db() as conn, conn.cursor() as cur:
        for uid in ids:
            cur.execute('INSERT INTO mobile_review_accounts(user_id,email,active,state) VALUES(%s,%s,true,%s)',
                        (uid, uid + '@example.invalid', Json(review.seed(uid, uid + '@example.invalid'))))
    monkeypatch.setattr(core, '_verify_token_cached', lambda token: (token, SimpleNamespace(app_metadata={'crm_review_scope': review.SCOPE})))
    monkeypatch.setattr(core, 'mfa_incomplete', lambda *a: False)
    first = client.get('/api/leads', headers={'Authorization': 'Bearer ' + ids[0]}).get_json()['data']['leads'][0]
    assert client.post('/api/leads/' + first['id'] + '/notes', headers={'Authorization': 'Bearer ' + ids[0]}, json={'note_text': 'Persistent sample'}).status_code == 200
    assert client.get('/api/leads/' + first['id'], headers={'Authorization': 'Bearer ' + ids[1]}).status_code == 404
    detail = client.get('/api/leads/' + first['id'], headers={'Authorization': 'Bearer ' + ids[0]}).get_json()['data']
    assert detail['notes'][0]['note_text'] == 'Persistent sample'
    with review_db() as conn, conn.cursor() as cur:
        cur.execute('SELECT count(*) FROM employees'); assert cur.fetchone()[0] == 0
        cur.execute('SELECT name FROM leads'); assert cur.fetchone()[0] == 'PRIVATE CUSTOMER'
        cur.execute("SELECT relrowsecurity FROM pg_class WHERE oid='mobile_review_accounts'::regclass")
        assert cur.fetchone()[0]
