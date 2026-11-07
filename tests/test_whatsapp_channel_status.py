from types import SimpleNamespace
import pytest
from modules import messaging


@pytest.fixture
def status_api(client, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('employees', [{'id': 'test-user-id', 'role': 'owner', 'is_active': True}])
    fake_supabase.set_table_default('wa_accounts', [{'status': 'connected', 'bot_enabled': True}])
    monkeypatch.setattr(messaging.whatsapp_client, 'PHONE_ID', 'synthetic-phone')
    monkeypatch.setattr(messaging.whatsapp_client, 'TOKEN', 'synthetic-secret-token')
    monkeypatch.setattr(messaging, 'WHATSAPP_APP_SECRET', 'synthetic-app-secret')
    return client


def test_missing_verification_secret_never_claims_connected(status_api, monkeypatch):
    monkeypatch.setattr(messaging, 'WHATSAPP_APP_SECRET', '')
    monkeypatch.setattr('requests.get', lambda *a, **kw: pytest.fail('Incomplete configuration must not call Meta'))
    response = status_api.get('/api/wa/channel-status', headers={'Authorization': 'Bearer fake-token'})
    assert response.status_code == 200
    data = response.json['data']
    assert data['official']['state'] == 'incomplete' and data['official']['missing']
    assert data['qr_connected'] == 1
    assert 'synthetic-secret-token' not in response.get_data(as_text=True)


@pytest.mark.parametrize('ok,payload,state', [
    (True, {'id': 'synthetic-phone', 'verified_name': 'AL SAEB'}, 'configured'),
    (False, {'error': {'code': 100, 'message': 'private provider details'}}, 'provider_error'),
])
def test_meta_configuration_is_not_end_to_end_delivery(status_api, monkeypatch, ok, payload, state):
    monkeypatch.setattr('requests.get', lambda *a, **kw: SimpleNamespace(ok=ok, json=lambda: payload))
    response = status_api.get('/api/wa/channel-status', headers={'Authorization': 'Bearer fake-token'})
    assert response.status_code == 200 and response.json['data']['official']['state'] == state
    assert 'private provider details' not in response.get_data(as_text=True)


def test_channel_status_requires_authentication(client):
    assert client.get('/api/wa/channel-status').status_code == 401
