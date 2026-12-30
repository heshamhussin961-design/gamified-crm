"""Prove that an authenticated reviewer cannot touch customer/employee APIs."""
import copy
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock
import uuid

import pytest
import core
import mobile_review as review

UID = str(uuid.uuid4())
AUTH = {'Authorization': 'Bearer review-test-token'}


@pytest.fixture
def isolated(client, monkeypatch):
    user = SimpleNamespace(id=UID, app_metadata={'crm_review_scope': review.SCOPE})
    monkeypatch.setattr(core, '_verify_token_cached', lambda token: (UID, user))
    monkeypatch.setattr(core, 'mfa_incomplete', lambda *a: False)
    state = review.seed(UID, review.EMAIL)
    @contextmanager
    def workspace(uid):
        assert uid == UID
        yield state
    monkeypatch.setattr(review, 'workspace', workspace)
    return client, state


@pytest.mark.parametrize('path,method', [
    ('/api/admin/employees', 'GET'), ('/api/admin/employees', 'POST'),
    ('/api/employees', 'GET'), ('/api/leads/my-transfer', 'POST'),
    ('/api/leads/distribute', 'POST'), ('/api/agent/chat', 'POST'),
    ('/api/projects', 'GET'), ('/api/my/documents', 'GET'),
    ('/api/admin/mobile-review', 'PATCH'), ('/api/new-unprotected-route', 'GET'),
    ('/admin', 'GET'), ('/files/documents/customer.pdf', 'GET'),
    ('/api/v1/employees', 'GET'),
])
def test_default_deny_never_calls_crm(isolated, monkeypatch, path, method):
    client, _ = isolated
    table = Mock(side_effect=AssertionError('Production DB access'))
    monkeypatch.setattr(core.db, 'table', table)
    assert client.open(path, method=method, headers=AUTH, json={}).status_code == 403
    table.assert_not_called()


def test_real_customer_id_is_not_found_even_with_query_override(isolated):
    client, _ = isolated
    for suffix, method, body in [('', 'GET', {}), ('/notes', 'POST', {'note_text': 'bad'}),
                                 ('/status', 'PATCH', {'status': 'interested'})]:
        r = client.open('/api/leads/00000000-0000-4000-8000-000000000001' + suffix,
                        method=method, headers=AUTH, json=body)
        assert r.status_code == 404
    r = client.get('/api/leads?employee_id=owner&organization_id=other&admin=true&group=all', headers=AUTH)
    assert r.get_json()['data']['total'] == 3


def test_sample_leads_notes_outcomes_create_profile_persist(isolated):
    client, state = isolated
    me = client.get('/api/me', headers=AUTH).get_json()['data']
    assert me['employee']['id'] == UID and me['review_workspace']
    lead = state['leads'][0]
    assert client.post('/api/leads/' + lead['id'] + '/notes', headers=AUTH, json={'note_text': 'Review only'}).status_code == 200
    assert client.patch('/api/leads/' + lead['id'] + '/status', headers=AUTH, json={'status': 'interested'}).status_code == 200
    detail = client.get('/api/leads/' + lead['id'], headers=AUTH).get_json()['data']
    assert detail['lead']['status'] == 'interested' and detail['notes'][0]['note_text'] == 'Review only'
    assert client.post('/api/leads', headers=AUTH, json={'name': 'Sample new', 'phone': '+12025550109', 'assigned_to': 'owner'}).status_code == 200
    assert state['leads'][0]['assigned_to'] == UID
    assert client.patch('/api/me/profile', headers=AUTH, json={'role': 'owner'}).status_code == 403
    assert client.patch('/api/me/profile', headers=AUTH, json={'full_name': 'Review Tester'}).status_code == 200
    assert client.get('/api/me', headers=AUTH).get_json()['data']['employee']['full_name'] == 'Review Tester'
    assert client.post('/api/me/language', headers=AUTH, json={'lang': 'en'}).status_code == 200
    assert client.get('/api/leads?per_page=2&page=2&group=all', headers=AUTH).get_json()['data']['total'] == 4


def test_workspace_failure_never_falls_through(isolated, monkeypatch):
    client, _ = isolated
    monkeypatch.setattr(review, 'workspace', Mock(side_effect=RuntimeError('database offline')))
    assert client.get('/api/leads', headers=AUTH).status_code == 503
    monkeypatch.setattr(review, 'workspace', Mock(side_effect=PermissionError()))
    assert client.get('/api/leads', headers=AUTH).status_code == 403


def test_no_user_controlled_marker_or_unverified_token(client, monkeypatch):
    assert not review.is_review_user({'user_metadata': {'crm_review_scope': review.SCOPE}})
    monkeypatch.setattr(core, '_verify_token_cached', lambda t: None)
    spy = Mock(side_effect=AssertionError('Review store must not open'))
    monkeypatch.setattr(review, 'workspace', spy)
    assert client.get('/api/leads', headers=AUTH).status_code == 401
    spy.assert_not_called()


def test_auth_defense_in_depth(isolated):
    import app
    called = Mock()
    wrapped = core.require_auth(called)
    with app.app.test_request_context('/api/future', headers=AUTH):
        assert wrapped()[1] == 403
    called.assert_not_called()


def test_catalog_only_get_and_fixed_server_company(isolated, monkeypatch):
    client, _ = isolated
    import offplan_catalog
    import offplan_assets
    monkeypatch.setenv('DEFAULT_ORG_ID', 'company-from-server')
    search = Mock(return_value={'projects': [], 'total': 0})
    monkeypatch.setattr(offplan_catalog, 'search', search)
    monkeypatch.setattr(offplan_assets, 'replace_urls', lambda org, data: (data, {}))
    assert client.get('/api/offplan/catalog?organization_id=foreign&limit=9999', headers=AUTH).status_code == 200
    assert search.call_args.args[0] == 'company-from-server'
    assert search.call_args.args[6] == 50
    assert client.post('/api/offplan/catalog', headers=AUTH, json={}).status_code == 403


def test_push_only_registered_review_device_no_broadcast(isolated, monkeypatch):
    client, state = isolated
    import firebase_client
    send = Mock(return_value={'ok': True})
    monkeypatch.setattr(firebase_client, 'send_push', send)
    token = 'ExpoPushToken[isolated-test-token]'
    assert client.post('/api/me/push-test', headers=AUTH, json={'token': token}).status_code == 403
    send.assert_not_called()
    assert client.post('/api/me/push-token', headers=AUTH, json={'token': token, 'platform': 'ios'}).status_code == 200
    result = client.post('/api/me/push-test', headers=AUTH, json={'token': token}).get_json()['data']
    assert result['accepted'] and not result['delivery_confirmed']
    assert send.call_args.args[3]['employee_id'] == UID
    assert client.post('/api/me/push-test', headers=AUTH, json={'token': token}).status_code == 429
    assert client.delete('/api/me/push-token', headers=AUTH, json={'token': token}).status_code == 200
    assert not state['devices']


def test_fixture_ids_and_mutations_do_not_cross_accounts():
    a, b = review.seed(UID, review.EMAIL), review.seed(str(uuid.uuid4()), 'other@example.invalid')
    original = copy.deepcopy(b)
    a['leads'][0]['name'] = 'Changed'
    assert b == original
    assert not ({x['id'] for x in a['leads']} & {x['id'] for x in b['leads']})


def test_setup_requires_owner(client, monkeypatch):
    monkeypatch.setattr(core, 'is_accounts_owner', lambda _: False)
    for path, method in [('/app/mobile-review-setup', 'GET'), ('/api/admin/mobile-review/setup', 'GET'), ('/api/admin/mobile-review', 'POST'),
                          ('/api/admin/mobile-review', 'PATCH')]:
        assert client.open(path, method=method, headers=AUTH, json={}).status_code == 403
