"""Actual RLS/value preservation, in a disposable schema and rolled-back transaction."""
import os
import uuid
from pathlib import Path

import psycopg2
import pytest
from psycopg2 import sql

pytestmark = pytest.mark.skipif(
    not os.getenv('COMPANY_SETTINGS_TEST_DSN'), reason='Explicit isolated PostgreSQL DSN required'
)


def test_legacy_settings_are_preserved_and_fenced():
    migration = (Path(__file__).parents[1] / 'migrations/2026_11_12_company_settings_scope.sql').read_text()
    schema = 'settings_test_' + uuid.uuid4().hex
    org, other = str(uuid.uuid4()), str(uuid.uuid4())
    conn = psycopg2.connect(os.environ['COMPANY_SETTINGS_TEST_DSN'])
    try:
        with conn.cursor() as q:
            q.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
            q.execute(sql.SQL('SET LOCAL search_path TO {},public,pg_catalog').format(sql.Identifier(schema)))
            q.execute('CREATE TABLE organizations(id uuid PRIMARY KEY)')
            q.execute('INSERT INTO organizations VALUES(%s)', (org,))
            q.execute('CREATE TABLE app_settings(key text PRIMARY KEY,value jsonb NOT NULL)')
            q.execute("INSERT INTO app_settings VALUES('existing',%s)", ('{"keep":"exactly"}',))
            # Same SQL and predicate; only table namespace changes for isolation.
            isolated = migration.replace('public.app_settings', schema + '.app_settings').replace('public.organizations', schema + '.organizations').replace("schemaname='public'", "schemaname='" + schema + "'")
            q.execute(isolated)
            q.execute('SELECT value,organization_id FROM app_settings')
            value, owner = q.fetchone()
            assert value == {'keep': 'exactly'}
            assert str(owner) == org
            q.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO alsaeb_api').format(sql.Identifier(schema)))
            q.execute('GRANT SELECT,INSERT,UPDATE,DELETE ON app_settings TO alsaeb_api')
            q.execute('SET LOCAL ROLE alsaeb_api')
            q.execute("SELECT set_config('app.organization_id',%s,true)", (org,))
            q.execute('SELECT count(*) FROM app_settings')
            assert q.fetchone()[0] == 1
            q.execute('SAVEPOINT default_owner')
            q.execute("INSERT INTO app_settings(key,value) VALUES('default-owned','{}') RETURNING organization_id")
            assert str(q.fetchone()[0]) == org
            q.execute('ROLLBACK TO SAVEPOINT default_owner')
            q.execute("SELECT set_config('app.organization_id',%s,true)", (other,))
            q.execute('SELECT count(*) FROM app_settings')
            assert q.fetchone()[0] == 0
            q.execute('SAVEPOINT denied_write')
            with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                q.execute("INSERT INTO app_settings(key,value,organization_id) VALUES('forbidden','{}',%s)", (org,))
            q.execute('ROLLBACK TO SAVEPOINT denied_write')
            q.execute('RESET ROLE')
            q.execute('SELECT count(*) FROM app_settings')
            assert q.fetchone()[0] == 1
    finally:
        conn.rollback()
        conn.close()


def test_ambiguous_legacy_ownership_is_rejected():
    migration = (Path(__file__).parents[1] / 'migrations/2026_11_12_company_settings_scope.sql').read_text()
    schema = 'settings_test_' + uuid.uuid4().hex
    conn = psycopg2.connect(os.environ['COMPANY_SETTINGS_TEST_DSN'])
    try:
        with conn.cursor() as q:
            q.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
            q.execute(sql.SQL('SET LOCAL search_path TO {},public,pg_catalog').format(sql.Identifier(schema)))
            q.execute('CREATE TABLE organizations(id uuid PRIMARY KEY)')
            q.execute('INSERT INTO organizations VALUES(%s),(%s)', (str(uuid.uuid4()), str(uuid.uuid4())))
            q.execute('CREATE TABLE app_settings(key text PRIMARY KEY,value jsonb NOT NULL)')
            q.execute("INSERT INTO app_settings VALUES('existing','{}')")
            isolated = migration.replace('public.app_settings', schema + '.app_settings').replace('public.organizations', schema + '.organizations').replace("schemaname='public'", "schemaname='" + schema + "'")
            with pytest.raises(psycopg2.errors.RaiseException, match='explicit company ownership'):
                q.execute(isolated)
    finally:
        conn.rollback()
        conn.close()
