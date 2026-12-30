import os
import uuid
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import pytest
import company_contracts as contracts
import company_chat_actions as actions
from company_workflows import WorkflowError
from tests.test_company_chat_actions_postgres import isolated_actions  # noqa: F401

pytestmark = pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'), reason='Explicit isolated PostgreSQL required')


@pytest.fixture
def contract_db(isolated_actions, monkeypatch, tmp_path):  # noqa: F811
    org, owner, org2, owner2, rid, conn = isolated_actions
    staff = str(uuid.uuid4())
    with conn() as c, c.cursor() as q:
        q.execute('ALTER TABLE employees ADD COLUMN full_name text')
        q.execute('UPDATE employees SET full_name=%s', ('Owner Test',))
        q.execute("INSERT INTO employees(id,organization_id,role,is_active,full_name) VALUES(%s,%s,'sales_agent',true,'Synthetic Person')", (staff, org))
        q.execute('''CREATE TABLE documents(id uuid PRIMARY KEY,organization_id uuid,title text,file_url text,file_name text,
          file_size bigint,mime_type text,entity_type text,entity_id uuid,category text,uploaded_by uuid,metadata jsonb)''')
        q.execute((Path(__file__).parents[1]/'migrations/2026_11_13_contract_actions.sql').read_text())
    monkeypatch.setattr(contracts, 'connection', conn)
    monkeypatch.setenv('STAFF_CONTRACTS_ENABLED', '1')
    monkeypatch.setenv('DEFAULT_ORG_ID', org)
    import company_identity, storage_local
    monkeypatch.setattr(company_identity, 'public_identity', lambda: {'company_name': 'Synthetic Company'})
    monkeypatch.setattr(storage_local, 'FILE_STORAGE_PATH', str(tmp_path))
    return org, owner, org2, owner2, rid, conn, staff, tmp_path


def test_private_staff_pdf_and_duplicate_receipt(contract_db):
    org, owner, other, outsider, rid, conn, staff, root = contract_db
    prepared = contracts.prepare(org, owner, 'barq', rid)
    assert prepared['action']['defaults']['employees'] == [{'id': staff, 'name': 'Synthetic Person'}]
    payload = {'employee_ids': [staff], 'contract_type': 'part_time'}
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(lambda _: actions.execute(org, owner, rid, payload), range(3)))
    assert all(r['status'] == 'succeeded' for r in rows)
    assert sum(r.get('replayed', False) for r in rows) == 2
    with conn() as c, c.cursor() as q:
        q.execute('SELECT entity_id,metadata,file_name FROM documents')
        saved = q.fetchall()
        assert len(saved) == 1 and str(saved[0][0]) == staff
        assert saved[0][1]['basis'] == 'collected_commission_before_expenses'
        assert (root/'documents'/saved[0][2]).read_bytes().startswith(b'%PDF')
        q.execute('SELECT count(*) FROM company_chat_messages')
        assert q.fetchone()[0] == 1
    with pytest.raises(WorkflowError):
        actions.get(other, outsider, rid)


def test_foreign_staff_and_revoked_role_cannot_create_files(contract_db):
    org, owner, other, outsider, rid, conn, staff, root = contract_db
    contracts.prepare(org, owner, 'layla', rid)
    with pytest.raises(WorkflowError):
        contracts.execute(org, owner, rid, {'employee_ids': [outsider], 'contract_type': 'freelance'})
    assert list(root.glob('documents/*.pdf')) == []
    with conn() as c, c.cursor() as q:
        q.execute("UPDATE employees SET role='admin' WHERE id=%s", (owner,))
    with pytest.raises(WorkflowError):
        contracts.execute(org, owner, rid, {'employee_ids': [staff], 'contract_type': 'part_time'})
    with pytest.raises(WorkflowError):
        actions.get(org, owner, rid)
