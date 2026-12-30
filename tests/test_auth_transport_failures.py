"""A provider outage denies access without declaring a valid session expired."""
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from gotrue.errors import AuthApiError, AuthRetryableError


@pytest.mark.parametrize('failure', [httpx.LocalProtocolError('closed HTTP/2 stream'),
                                   httpx.ConnectTimeout('timeout'),
                                   AuthRetryableError('provider unavailable', 503),
                                   AuthApiError('rate limited', 429, 'over_request_rate_limit')])
def test_transient_auth_failure_returns_503_without_negative_cache(client, fake_supabase, monkeypatch, failure):
    import core
    verify = Mock(side_effect=failure)
    monkeypatch.setattr(core.supabase.auth, 'get_user', verify)
    for _ in range(2):
        response = client.get('/api/leads', headers={'Authorization': 'Bearer transient-token'})
        assert response.status_code == 503
    assert 'transient-token' not in core._token_cache
    assert verify.call_count == 2
    assert not [c for c in fake_supabase.calls() if c['op'] in ('insert', 'update', 'delete') and c.get('table') == 'leads']


def test_invalid_session_is_still_denied_and_negatively_cached(client, fake_supabase, monkeypatch):
    import core
    verify = Mock(side_effect=AuthApiError('invalid token', 401, 'bad_jwt'))
    monkeypatch.setattr(core.supabase.auth, 'get_user', verify)
    for _ in range(2):
        assert client.get('/api/leads', headers={'Authorization': 'Bearer invalid-token'}).status_code == 401
    assert verify.call_count == 1


def test_session_recovers_without_refresh_after_transport_failure(client, fake_supabase, monkeypatch):
    import core
    user = SimpleNamespace(id='test-user-id', app_metadata={})
    verify = Mock(side_effect=[httpx.LocalProtocolError('closed stream'), SimpleNamespace(user=user)])
    monkeypatch.setattr(core.supabase.auth, 'get_user', verify)
    headers = {'Authorization': 'Bearer recovered-token'}
    assert client.get('/api/leads', headers=headers).status_code == 503
    assert client.get('/api/leads', headers=headers).status_code == 200
    assert verify.call_count == 2
