"""Batch lists and distribution must use the authenticated actor in single-company mode."""
from unittest.mock import Mock

import pytest


@pytest.mark.parametrize('group', ['batch', 'batch_followups'])
def test_batch_list_resolves_actor_company_without_thread_tenant(client, admin_supabase, monkeypatch, group):
    import core
    import lead_batches
    import modules.leads as leads
    monkeypatch.setenv('LEAD_BATCHES_ENABLED', '1')
    monkeypatch.setenv('DEFAULT_ORG_ID', 'actor-company')
    monkeypatch.setattr(core, 'get_tenant', lambda: None)
    monkeypatch.setattr(core, '_org_for_user', lambda actor: 'actor-company' if actor == 'test-user-id' else None)
    monkeypatch.setattr(leads, 'hidden_lead_owner_ids', lambda _: set())
    scope = Mock(return_value=(['batch-id'], False))
    monkeypatch.setattr(lead_batches, 'queue_scope', scope)
    response = client.get('/api/leads?group=' + group, headers={'Authorization': 'Bearer test-token'})
    assert response.status_code == 200
    scope.assert_called_once_with('actor-company', 'test-user-id', None, followups=group == 'batch_followups')


def test_bulk_assignment_uses_enabled_batch_policy_without_thread_tenant(client, admin_supabase, monkeypatch):
    import core
    import lead_batches
    monkeypatch.setenv('LEAD_BATCHES_ENABLED', '1')
    monkeypatch.setenv('DEFAULT_ORG_ID', 'actor-company')
    monkeypatch.setattr(core, 'get_tenant', lambda: None)
    monkeypatch.setattr(core, '_org_for_user', lambda _: 'actor-company')
    tick = Mock(return_value={'enabled': True, 'assigned': 0, 'fresh_assigned': 0})
    monkeypatch.setattr(lead_batches, 'tick', tick)
    response = client.post('/api/leads/bulk-assign', json={}, headers={'Authorization': 'Bearer test-token'})
    assert response.status_code == 200
    tick.assert_called_once_with('actor-company')
    assert not admin_supabase.rpc_calls()


@pytest.mark.parametrize('org', [None, 'other-company'])
@pytest.mark.parametrize('path', ['/api/leads?group=batch', '/api/leads/bulk-assign'])
def test_enabled_policy_never_falls_back_to_unscoped_legacy_operations(client, admin_supabase, monkeypatch, org, path):
    import core
    import lead_batches
    monkeypatch.setenv('LEAD_BATCHES_ENABLED', '1')
    monkeypatch.setenv('DEFAULT_ORG_ID', 'actor-company')
    monkeypatch.setattr(core, 'get_tenant', lambda: None)
    monkeypatch.setattr(core, '_org_for_user', lambda _: org)
    tick, scope = Mock(), Mock()
    monkeypatch.setattr(lead_batches, 'tick', tick)
    monkeypatch.setattr(lead_batches, 'queue_scope', scope)
    headers = {'Authorization': 'Bearer test-token'}
    response = client.post(path, json={}, headers=headers) if 'bulk-assign' in path else client.get(path, headers=headers)
    assert response.status_code == 403
    tick.assert_not_called()
    scope.assert_not_called()
    assert not admin_supabase.rpc_calls()
