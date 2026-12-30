"""Role behavior in local Flask tests with no external auth or file storage."""
import pytest

AUTH = {'Authorization': 'Bearer fake-token'}


def employee(fake, role):
    fake.set_table_default('employees', {
        'id': 'test-user-id', 'role': role, 'email': 'sample@example.invalid',
    })


@pytest.mark.parametrize('role,can_edit', [
    ('accountant', True), ('manager', False), ('owner', True), ('admin', True),
])
def test_expense_and_ledger_gates_match_overview(client, fake_supabase, role, can_edit):
    employee(fake_supabase, role)
    overview = client.get('/api/accounts/overview', headers=AUTH)
    assert overview.status_code == 200
    assert overview.get_json()['data']['can_edit_ledger'] is can_edit
    assert client.get('/api/revenues', headers=AUTH).status_code == 200
    assert client.get('/api/expenses', headers=AUTH).status_code == (200 if can_edit else 403)


def test_designated_accountant_retains_existing_gate(client, fake_supabase, monkeypatch):
    from modules import accounting
    monkeypatch.setattr(accounting, 'ACCOUNTING_EMAIL', 'sample@example.invalid')
    employee(fake_supabase, 'manager')
    overview = client.get('/api/accounts/overview', headers=AUTH)
    assert overview.get_json()['data']['can_edit_ledger'] is True
    assert client.get('/api/expenses', headers=AUTH).status_code == 200


@pytest.mark.parametrize('role', ['accountant', 'sales_agent', 'manager'])
@pytest.mark.parametrize('scope', ['self', 'colleague', 'library'])
def test_personal_metadata_and_download_are_distinct(client, fake_supabase, role, scope):
    employee(fake_supabase, role)
    key = 'other-test-id' if scope == 'colleague' else 'test-user-id'
    fake_supabase.set_table_default('documents', [{
        'id': 'synthetic', 'entity_type': 'employee', 'entity_id': key,
        'category': 'passport', 'file_url': '/files/documents/synthetic.jpg',
    }])
    query = {} if scope == 'library' else {'entity_type': 'employee', 'entity_id': key}
    page = client.get('/api/documents', query_string=query, headers=AUTH)
    assert page.status_code == 200
    rows = page.get_json()['documents']
    if scope == 'self':
        assert len(rows) == 1 and rows[0]['id'] == 'synthetic'
        assert not rows[0].get('file_url')
    else:
        assert rows == []
