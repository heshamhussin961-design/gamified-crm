"""Disposable synthetic PostgreSQL verification; never writes production tables."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import uuid

import psycopg2
from psycopg2 import sql


def main():
    admin = psycopg2.connect(os.environ['LOCAL_PG_DSN'])
    admin.autocommit = True
    database = 'notice_test_' + uuid.uuid4().hex[:12]
    params = psycopg2.extensions.parse_dsn(os.environ['LOCAL_PG_DSN'])
    params['dbname'] = database
    # libpq exposes some connection-only values which are not connect kwargs.
    params = {k: v for k, v in params.items() if k in ('dbname', 'user', 'password', 'host', 'port')}

    @contextmanager
    def connection():
        c = psycopg2.connect(**params)
        try:
            with c:
                yield c
        finally:
            c.close()
    org, other, employee = (str(uuid.uuid4()) for _ in range(3))
    try:
        with admin.cursor() as q:
            q.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(database)))
        with connection() as c:
            with c.cursor() as q:
                q.execute("""CREATE SCHEMA app;
                CREATE FUNCTION app.current_org() RETURNS uuid LANGUAGE sql STABLE AS
                $$SELECT nullif(current_setting('app.organization_id',true),'')::uuid$$;
                CREATE TABLE employees(id uuid PRIMARY KEY, organization_id uuid, is_active boolean);
                CREATE TABLE work_sessions(id bigserial PRIMARY KEY, employee_id uuid,
                    started_at timestamptz DEFAULT now(),last_seen_at timestamptz DEFAULT now(),
                    requests integer DEFAULT 1, ended_notified boolean DEFAULT false);
                CREATE TABLE activity_feed(employee_id uuid,event_type text,metadata jsonb);
                """)
                q.execute('INSERT INTO employees VALUES (%s,%s,true)', (employee, org))
                q.execute(Path('/tmp/presence_migration.sql').read_text())

        def touch(company):
            with connection() as c, c.cursor() as q:
                q.execute("SELECT set_config('app.organization_id',%s,true)", (company,))
                q.execute('SELECT touch_work_session(%s)', (employee,))
                return q.fetchone()[0]

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(touch, [org] * 16))
        assert results.count(True) == 1, results
        assert touch(other) is False
        with connection() as c, c.cursor() as q:
            q.execute('SELECT count(*),sum(requests) FROM work_sessions')
            assert q.fetchone() == (1, 16)
            q.execute("UPDATE work_sessions SET last_seen_at=now()-interval '31 minutes'")
        assert touch(org) is True
        with connection() as c, c.cursor() as q:
            q.execute('UPDATE employees SET is_active=false')
        assert touch(org) is False
        with connection() as c:
            with c.cursor() as q:
                q.execute("INSERT INTO activity_feed VALUES (%s,'employee_signed_in','{\"session_id\":42}')", (employee,))
        try:
            with connection() as c:
                with c.cursor() as q:
                    q.execute("INSERT INTO activity_feed VALUES (%s,'employee_signed_in','{\"session_id\":42}')", (employee,))
        except psycopg2.errors.UniqueViolation:
            pass
        else:
            raise AssertionError('Duplicate presence event accepted')
        print(json.dumps({'concurrent_requests': 16, 'new_sessions': 1,
                          'cross_tenant_denied': True, 'inactive_employee_denied': True,
                          'new_session_after_gap': True, 'duplicate_notice_denied': True}))
    finally:
        with admin.cursor() as q:
            q.execute(sql.SQL('DROP DATABASE IF EXISTS {}').format(sql.Identifier(database)))
        admin.close()


if __name__ == '__main__':
    main()
