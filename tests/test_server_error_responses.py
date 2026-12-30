"""Handled and unhandled server failures share the same reporting path."""
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize('kind,status', [('handled', 500), ('unhandled', 500),
                                       ('raw', 503), ('client', 400)])
def test_reports_server_errors_once(client, admin_supabase, monkeypatch, kind, status):
    import app
    import alerting
    import core

    def view():
        if kind == 'unhandled':
            raise ValueError('regression: unhandled failure')
        if kind == 'raw':
            return {'message': 'regression: temporarily unavailable'}, status
        return core.error_response('regression: returned failure', status)

    monkeypatch.setattr(app.app, 'testing', False)
    monkeypatch.setitem(app.app.view_functions, 'leads.admin_delete_lead', lambda **_: view())
    alerts = []
    monkeypatch.setattr(alerting, 'send', lambda *a, **k: alerts.append((a, k)))
    response = client.delete('/api/leads/L1', headers={'Authorization': 'Bearer test-token'})
    assert response.status_code == status
    errors = [c['data'] for c in admin_supabase.calls()
              if c['op'] == 'insert' and isinstance(c['data'], dict)
              and 'error_message' in c['data']]
    assert len(errors) == (0 if status < 500 else 1)
    assert len(alerts) == len(errors)
    if errors:
        assert errors[0]['endpoint'] == '/api/leads/L1'
        assert 'regression:' in errors[0]['error_message']
    if kind == 'unhandled':
        assert 'ValueError' in errors[0]['error_stack']


def test_failed_error_storage_preserves_response_and_logs_fallback(client, monkeypatch, caplog):
    import app
    import alerting
    import core

    class BrokenStore:
        def insert(self, data): return self
        def execute(self): raise OSError('regression: log database unavailable')

    monkeypatch.setitem(app.app.view_functions, 'leads.admin_delete_lead',
                        lambda **_: core.error_response('original failure', 500))
    monkeypatch.setattr(app, 'db', SimpleNamespace(table=lambda _: BrokenStore()))
    monkeypatch.setattr(alerting, 'send', lambda *a, **k: None)
    with caplog.at_level('ERROR'):
        response = client.delete('/api/leads/L1', headers={'Authorization': 'Bearer test-token'})
    assert response.status_code == 500
    assert response.json['message'] == 'original failure'
    assert 'log database unavailable' in caplog.text
