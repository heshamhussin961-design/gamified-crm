"""Lead deletion must be one database transaction, with observable failures."""
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize('bulk', [False, True])
def test_delete_uses_one_database_operation(client, admin_supabase, monkeypatch, bulk):
    import modules.leads as leads

    calls = []

    class Delete:
        def delete(self): return self
        def eq(self, key, value):
            calls.append((key, [value]))
            return self
        def in_(self, key, values):
            calls.append((key, values))
            return self
        def execute(self): return SimpleNamespace(data=[{'id': 'L1'}])

    def table(name):
        calls.append(name)
        if name != 'leads':
            raise AssertionError('Related rows must be deleted in the same transaction')
        return Delete()

    monkeypatch.setattr(leads, 'db', SimpleNamespace(table=table))
    monkeypatch.setattr(leads, 'hidden_lead_owner_ids', lambda _: set())
    headers = {'Authorization': 'Bearer test-token'}
    response = (client.post('/api/leads/delete-multiple', json={'ids': ['L1']}, headers=headers)
                if bulk else client.delete('/api/leads/L1', headers=headers))
    assert response.status_code == 200
    assert calls == ['leads', ('id', ['L1'])]


@pytest.mark.parametrize('bulk', [False, True])
def test_delete_failure_is_recorded_once(client, admin_supabase, monkeypatch, bulk):
    import alerting
    import modules.leads as leads

    class BrokenDelete:
        def delete(self): return self
        def eq(self, *args): return self
        def in_(self, *args): return self
        def execute(self): raise RuntimeError('regression: database rejected deletion')

    monkeypatch.setattr(leads, 'db', SimpleNamespace(table=lambda _: BrokenDelete()))
    monkeypatch.setattr(leads, 'hidden_lead_owner_ids', lambda _: set())
    alerts = []
    monkeypatch.setattr(alerting, 'send', lambda *a, **k: alerts.append((a, k)))
    headers = {'Authorization': 'Bearer test-token'}
    path = '/api/leads/delete-multiple' if bulk else '/api/leads/L1'
    response = (client.post(path, json={'ids': ['L1']}, headers=headers)
                if bulk else client.delete(path, headers=headers))
    assert response.status_code == 500
    errors = [c['data'] for c in admin_supabase.calls()
              if c['op'] == 'insert' and isinstance(c['data'], dict)
              and 'error_message' in c['data']]
    assert len(errors) == 1
    assert errors[0]['endpoint'] == path
    assert errors[0]['method'] == ('POST' if bulk else 'DELETE')
    assert 'database rejected deletion' in errors[0]['error_message']
    assert 'RuntimeError' in errors[0]['error_stack']
    assert len(alerts) == 1
