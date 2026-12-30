"""Exercise the real PostgREST range encoding without a database or network."""
from unittest.mock import Mock

import httpx
import pytest
from postgrest import SyncRequestBuilder


@pytest.fixture
def read_page(client, fake_supabase, monkeypatch):
    import core
    from modules import leads

    fake_supabase.set_table_default('employees', [{'role': 'sales_agent', 'id': 'test-user-id'}])
    monkeypatch.setattr(leads.contact_privacy, 'masking_enabled', lambda: True)
    monkeypatch.setattr(leads, 'is_accounts_owner', lambda _: False)

    def run(responses, page=115, filters='group=new_inbound&status=new'):
        queries = []

        def respond(req):
            assert 'count=exact' in req.headers['Prefer']
            queries.append(req.url.params)
            return responses[len(queries) - 1]

        with httpx.Client(transport=httpx.MockTransport(respond), base_url='https://db.invalid') as db:
            def table(name):
                if name == 'leads':
                    return core._ScopedQuery(SyncRequestBuilder(db, '/leads'), 'test-company')
                return fake_supabase.table(name)

            monkeypatch.setattr(leads.db, 'table', table)
            response = client.get(
                f'/api/leads?page={page}&per_page=25&{filters}',
                headers={'Authorization': 'Bearer test-token'},
            )
        return response, queries

    return run


def out_of_range(total):
    return httpx.Response(416, json={
        'code': 'PGRST103', 'message': 'Requested range not satisfiable', 'hint': None,
        'details': f'An offset of 2850 was requested, but there are only {total} rows.',
    })


def test_stale_page_restarts_with_same_scope_and_exact_count(read_page):
    rows = [{'id': str(i), 'phone': '+971500001234'} for i in range(25)]
    response, queries = read_page([
        out_of_range(824),
        httpx.Response(206, json=rows, headers={'Content-Range': '0-24/824'}),
    ])
    assert response.status_code == 200, response.get_json()
    data = response.get_json()['data']
    assert (data['page'], data['per_page'], data['total']) == (1, 25, 824)
    assert len(data['leads']) == 25
    assert all(row['contact_masked'] and row['phone'] != rows[0]['phone'] for row in data['leads'])
    assert [q.get_list('offset') for q in queries] == [['2850'], ['0']]
    for q in queries:
        assert q.get_list('limit') == ['25']
        assert q.get_list('organization_id') == ['eq.test-company']
        assert q['assigned_to'] == 'eq.test-user-id'
        assert q['status'] == 'eq.new'
        assert q['new_lead_received_at'] == 'not.is.null'
        assert q['order'] == 'new_lead_received_at.desc,id'


def test_stale_page_with_no_matches_returns_zero(read_page):
    response, queries = read_page([
        out_of_range(0), httpx.Response(200, json=[], headers={'Content-Range': '*/0'}),
    ])
    assert response.status_code == 200
    data = response.get_json()['data']
    assert (data['page'], data['total'], data['leads']) == (1, 0, [])
    assert [q.get_list('offset') for q in queries] == [['2850'], ['0']]


def test_last_page_removed_can_return_an_empty_success_instead_of_416(read_page):
    response, queries = read_page([
        httpx.Response(200, json=[], headers={'Content-Range': '*/25'}),
        httpx.Response(200, json=[{'id': str(i)} for i in range(25)], headers={'Content-Range': '0-24/25'}),
    ], page=2)
    data = response.get_json()['data']
    assert (data['page'], data['total'], len(data['leads'])) == (1, 25, 25)
    assert [q.get_list('offset') for q in queries] == [['25'], ['0']]


def test_valid_partial_page_is_kept(read_page):
    response, queries = read_page([
        httpx.Response(206, json=[{'id': 'last'}], headers={'Content-Range': '25-25/26'}),
    ], page=2)
    data = response.get_json()['data']
    assert (data['page'], data['total'], data['leads'][0]['id']) == (2, 26, 'last')
    assert [q.get_list('offset') for q in queries] == [['25']]


@pytest.mark.parametrize(('page', 'responses', 'attempts'), [
    (1, [out_of_range(0)], 1),
    (115, [out_of_range(824), out_of_range(0)], 2),
    (115, [httpx.Response(403, json={
        'code': '42501', 'message': 'permission denied', 'details': None, 'hint': None,
    })], 1),
])
def test_other_errors_and_first_page_failures_remain_visible(read_page, page, responses, attempts):
    response, queries = read_page(responses, page=page)
    assert response.status_code == 500
    assert len(queries) == attempts


def test_retry_reuses_batch_and_search_scope(read_page, monkeypatch):
    import core
    import lead_batches

    monkeypatch.setenv('LEAD_BATCHES_ENABLED', '1')
    monkeypatch.setattr(core, 'get_tenant', lambda: 'test-company')
    monkeypatch.setattr(lead_batches, 'enabled', lambda _: True)
    scope = Mock(return_value=(['batch-a'], False))
    monkeypatch.setattr(lead_batches, 'queue_scope', scope)
    response, queries = read_page([
        out_of_range(1), httpx.Response(200, json=[{'id': 'one'}], headers={'Content-Range': '0-0/1'}),
    ], filters='group=batch&quality=hot&search=Ahmed&source=web&sort=lead_score&dir=asc')
    assert response.status_code == 200
    scope.assert_called_once_with('test-company', 'test-user-id', None, followups=False)
    assert len(queries) == 2
    for q in queries:
        assert q['assigned_to'] == 'eq.test-user-id'
        assert q['organization_id'] == 'eq.test-company'
        assert q['work_batch_id'] == 'in.(batch-a)'
        assert q['quality'] == 'eq.hot'
        assert q['source'] == 'eq.web'
        assert 'Ahmed' in q['or']
        assert 'assigned_to.in.' in q['or']
        assert q['order'] == 'lead_score,created_at.desc,id'


def test_admin_filters_and_private_teams_survive_page_reset(read_page, fake_supabase, monkeypatch):
    from modules import leads

    fake_supabase.set_table_default('employees', [{'role': 'manager', 'id': 'test-user-id'}])
    hidden = Mock(return_value={'private-member'})
    monkeypatch.setattr(leads, 'hidden_lead_owner_ids', hidden)
    response, queries = read_page([out_of_range(0), httpx.Response(
        200, json=[], headers={'Content-Range': '*/0'},
    )], filters='group=active&assigned_to=rep&budget_min=200&budget_max=250&date_to=2026-01-10'
               '&rooms=2&community=Marina&meta_form=ad&project_id=project&sort=created_at&dir=asc')
    assert response.status_code == 200
    hidden.assert_called_once_with('test-user-id')
    assert len(queries) == 2
    for q in queries:
        assert q.get_list('organization_id') == ['eq.test-company']
        assert q.get_list('assigned_to') == ['eq.rep', 'not.is.null']
        assert 'assigned_to.not.in.' in q['or'] and 'private-member' in q['or']
        assert q['status'].startswith('not.in.')
        assert q.get_list('budget') == ['gte.200.0', 'lte.250.0']
        assert q['created_at'] == 'lte.2026-01-10T23:59:59'
        assert q['bedrooms'] == 'eq.2'
        assert q['preferred_location'] == 'ilike.%Marina%'
        assert q['facebook_form_id'] == 'eq.ad'
        assert q['project_id'] == 'eq.project'
        assert q['order'] == 'created_at,id'
