"""Opt-in actual SQL, entirely in a temporary schema rolled back after each test."""
import os
import uuid
from contextlib import contextmanager

import psycopg2
from psycopg2 import sql
import pytest
import company_crm_tools as crm
from company_workflows import WorkflowError

pytestmark = pytest.mark.skipif(not os.getenv('COMPANY_CRM_TEST_DSN'), reason='Explicit isolated PostgreSQL test DSN required')
ORG, OTHER = 'company-a', 'company-b'


@pytest.fixture
def data(monkeypatch):
    conn = psycopg2.connect(os.environ['COMPANY_CRM_TEST_DSN'])
    schema = 'crm_read_test_'+uuid.uuid4().hex
    with conn.cursor() as q:
        q.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        q.execute(sql.SQL('SET LOCAL search_path TO {},pg_catalog').format(sql.Identifier(schema)))
        q.execute('CREATE TABLE employees(id text,organization_id text,role text,is_active boolean,is_locked boolean,email text,team_id text)')
        q.execute('CREATE TABLE teams(id text,organization_id text,is_private boolean,is_active boolean)')
        for actor, org, role, locked in [('owner',ORG,'owner',False), ('admin',ORG,'admin',False), ('manager',ORG,'manager',False), ('accountant',ORG,'accountant',False), ('locked',ORG,'admin',True), ('foreign',OTHER,'owner',False), ('private',ORG,'sales_agent',False)]:
            q.execute('INSERT INTO employees VALUES(%s,%s,%s,true,%s,%s,%s)', (actor,org,role,locked,actor+'@test.invalid','private-team' if actor=='private' else None))
        q.execute('INSERT INTO teams VALUES(%s,%s,true,true)', ('private-team',ORG))
        for name, (fields, _, _, _) in crm.RESOURCES.items():
            columns = fields.split(',')+['organization_id']+(['deleted_at'] if name=='documents' else [])
            q.execute(sql.SQL('CREATE TABLE {} ({})').format(sql.Identifier(name),sql.SQL(',').join(sql.SQL('{} text').format(sql.Identifier(f)) for f in columns)))
            for org, key in [(ORG,'public'), (OTHER,'other')]:
                q.execute(sql.SQL('INSERT INTO {} (id,organization_id) VALUES(%s,%s)').format(sql.Identifier(name)), (key,org))
        q.execute("UPDATE leads SET name='Public customer',phone='+971501234567',email='customer@test.invalid' WHERE id='public'")
        q.execute('INSERT INTO leads(id,organization_id,name,assigned_to) VALUES(%s,%s,%s,%s)', ('secret',ORG,'Private customer','private'))
        q.execute("CREATE TABLE lead_notes(id text,organization_id text,lead_id text,note_text text,created_at text,employee_id text)")
        q.execute("CREATE TABLE lead_status_history(organization_id text,lead_id text,old_status text,new_status text,reason text,changed_at text)")
        q.execute("INSERT INTO lead_notes VALUES('note',%s,'public','permitted note','2026-11-16','admin')", (ORG,))
        q.execute("INSERT INTO lead_notes VALUES('foreign-note',%s,'public','another company','2026-11-16','foreign')", (OTHER,))
        q.execute("INSERT INTO documents(id,organization_id,entity_type,category) VALUES('passport',%s,'lead','passport')", (ORG,))
    # The fixture writes are uncommitted. Ignore only SET TRANSACTION READ ONLY
    # in this isolated transaction; every business query still executes in PG.
    class ReadCursor:
        def __init__(self, cursor): self.cursor = cursor
        def __enter__(self): return self
        def __exit__(self, *args): self.cursor.close()
        def execute(self, query, params=None):
            if query == 'SET TRANSACTION READ ONLY': return
            statement = query if isinstance(query,str) else query.as_string(conn)
            assert statement.lstrip().startswith('SELECT'), 'CRM tools attempted a write'
            return self.cursor.execute(query,params)
        def fetchone(self): return self.cursor.fetchone()
        def fetchall(self): return self.cursor.fetchall()
    class ReadConnection:
        def cursor(self, **kwargs): return ReadCursor(conn.cursor(**kwargs))
    @contextmanager
    def connection(): yield ReadConnection()
    monkeypatch.setattr(crm,'connection',connection)
    monkeypatch.setattr(crm.core,'get_tenant',lambda:ORG)
    monkeypatch.setenv('MASK_CONTACTS','1')
    monkeypatch.delenv('ACCOUNTS_OWNER_EMAIL',raising=False)
    try: yield conn
    finally:
        conn.rollback(); conn.close()


def session(actor='admin'):
    return {'enable_crm':True,'crm_org':ORG,'crm_actor':actor,'crm_persona':'barq'}


def search(resource, actor='admin', **kwargs):
    return crm.execute('search_company_crm', {'resource':resource,'query':'','status':'','offset':0,**kwargs}, session(actor))


@pytest.mark.parametrize('resource', list(crm.RESOURCES))
def test_every_resource_excludes_other_tenant(data,resource):
    rows=search(resource,'owner')['rows']
    assert 'public' in {r['id'] for r in rows}
    assert 'other' not in {r['id'] for r in rows}


@pytest.mark.parametrize('actor', ['admin','manager'])
def test_private_leads_hidden_in_search_detail_and_history(data,actor):
    assert [r['id'] for r in search('leads',actor)['rows']]==['public']
    value=crm.execute('get_company_crm_record',{'resource':'leads','record_id':'secret'},session(actor))
    assert value['found'] is False and 'lead_notes' not in value
    assert 'secret' in {r['id'] for r in search('leads','owner')['rows']}


def test_contact_mask_and_notes_retain_employee_scope(data):
    value=crm.execute('get_company_crm_record',{'resource':'leads','record_id':'public'},session())
    assert value['rows'][0]['phone']!='+971501234567'
    assert value['rows'][0]['contact_masked'] is True
    assert [r['id'] for r in value['lead_notes']['rows']]==['note']
    assert search('leads','owner')['rows'][0]['phone']=='+971501234567'


@pytest.mark.parametrize('actor',['locked','foreign'])
def test_locked_or_foreign_employee_cannot_read(data,actor):
    with pytest.raises((PermissionError,WorkflowError)):
        search('leads',actor)


def test_accountant_cannot_use_coordinator_to_read_customer_data(data):
    assert search('transactions','accountant')['rows']
    with pytest.raises(PermissionError): search('leads','accountant')
    with pytest.raises(PermissionError): crm.execute('search_offplan_catalog',{},session('accountant'))


def test_role_changes_are_rechecked_on_each_read(data):
    assert search('leads')['rows']
    with data.cursor() as q:q.execute("UPDATE employees SET role='accountant' WHERE id='admin'")
    with pytest.raises(PermissionError):search('leads')


def test_private_documents_and_raw_download_urls_are_not_exposed(data):
    rows=search('documents','owner')['rows']
    assert [r['id'] for r in rows]==['public']
    assert all('file_url' not in r for r in rows)


def test_search_input_cannot_change_scope_or_execute_sql(data):
    assert search('leads',query="%' OR 1=1 --")['rows']==[]
    with pytest.raises(PermissionError):search('leads; DELETE FROM leads')
    assert search('leads')['rows']


def test_missing_server_identity_cannot_be_supplied_by_model(data):
    with pytest.raises(PermissionError):
        crm.execute('search_company_crm',{'resource':'leads','crm_actor':'owner','crm_org':ORG},{'enable_crm':True})


def test_limit_and_pagination_are_bounded(data):
    with data.cursor() as q:
        for i in range(20):q.execute('INSERT INTO owners(id,organization_id) VALUES(%s,%s)',(f'owner-{i:02}',ORG))
    first=search('owners'); second=search('owners',offset=first['next_offset'])
    assert len(first['rows'])==15 and first['has_more']
    assert not {r['id'] for r in first['rows']} & {r['id'] for r in second['rows']}
