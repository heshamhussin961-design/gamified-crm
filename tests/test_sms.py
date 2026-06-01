"""Tests for SMS notifications (sms_client + /api/notifications/sms)."""

import sms_client


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def test_send_sms_skips_without_credentials():
    res = sms_client.send_sms('+201000', 'مرحبا')
    assert res.get('skipped') is True


def test_send_sms_missing_args(monkeypatch):
    monkeypatch.setattr(sms_client, 'ACCOUNT_SID', 'AC', raising=False)
    monkeypatch.setattr(sms_client, 'AUTH_TOKEN', 'tok', raising=False)
    monkeypatch.setattr(sms_client, 'FROM_NUMBER', '+1', raising=False)
    assert sms_client.send_sms('', 'hi')['error'] == 'missing_to_or_body'


def test_sms_endpoint_requires_auth(client):
    res = client.post('/api/notifications/sms', json={'to': '+201000', 'body': 'hi'})
    assert res.status_code in (401, 403)


def test_sms_endpoint_validation(client, admin_supabase):
    res = client.post('/api/notifications/sms', headers=_auth(), json={'to': '+201000'})
    assert res.status_code == 400


def test_sms_endpoint_not_configured(client, admin_supabase):
    res = client.post('/api/notifications/sms', headers=_auth(),
                      json={'to': '+201000', 'body': 'مرحبا'})
    assert res.status_code == 503
