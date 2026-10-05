"""
الجلسة في Cookie محمية (modules/auth_session.py).

الوعد: التوكنات عمرها ما بتوصل للجافاسكربت — بتتحط HttpOnly، والطلبات
بالكوكي بتعدّي على نفس require_auth، والـBearer القديم لسه شغّال.
"""
import pytest

import modules.auth_session as A

SESSION = {'access_token': 'acc-1', 'refresh_token': 'ref-1', 'expires_in': 3600}
H = {'X-Requested-With': 'XMLHttpRequest'}


@pytest.fixture
def gotrue(monkeypatch):
    calls = []
    replies = {}

    def fake(path, body=None, token=None, method='POST'):
        calls.append((method, path, body, token))
        for k, v in replies.items():
            if path.startswith(k):
                return v
        return 404, {}
    monkeypatch.setattr(A, '_gotrue', fake)
    monkeypatch.setattr(A, '_ip_rate_ok', lambda *a, **k: True)
    return calls, replies


def _cookies(res):
    return {h.split('=', 1)[0]: h for h in res.headers.getlist('Set-Cookie')}


def test_login_sets_httponly_cookies_and_never_returns_tokens(client, gotrue):
    _, replies = gotrue
    replies['/token?grant_type=password'] = (200, SESSION)
    replies['/user'] = (200, {'factors': []})
    res = client.post('/api/auth/login', json={'email': 'a@b.com', 'password': 'x'}, headers=H)
    assert res.status_code == 200
    body = res.get_data(as_text=True)
    assert 'acc-1' not in body and 'ref-1' not in body, 'التوكن رجع في الرد — الجافاسكربت يقدر يقراه'
    c = _cookies(res)
    for name in (A.AT, A.RT):
        assert 'HttpOnly' in c[name] and 'Secure' in c[name]
    assert 'HttpOnly' not in c[A.FLAG]


def test_wrong_password_is_401_without_cookies(client, gotrue):
    _, replies = gotrue
    replies['/token?grant_type=password'] = (400, {'error': 'invalid_grant'})
    res = client.post('/api/auth/login', json={'email': 'a@b.com', 'password': 'bad'}, headers=H)
    assert res.status_code == 401
    assert A.AT not in _cookies(res)


def test_mfa_account_gets_no_session_until_code(client, gotrue):
    _, replies = gotrue
    replies['/token?grant_type=password'] = (200, SESSION)
    replies['/user'] = (200, {'factors': [{'id': 'f1', 'status': 'verified', 'factor_type': 'totp'}]})
    res = client.post('/api/auth/login', json={'email': 'o@b.com', 'password': 'x'}, headers=H)
    assert res.get_json()['data']['mfa_required'] is True
    c = _cookies(res)
    assert A.AT not in c and A.RT not in c, 'جلسة كاملة اتسلّمت قبل كود الـ2FA'
    assert A.MFA in c


def test_cookie_token_passes_require_auth(client, admin_supabase):
    client.set_cookie(A.AT, 'fake-token', domain='localhost')
    res = client.get('/api/me')
    assert res.status_code == 200


def test_refresh_without_cookie_is_401(client, gotrue):
    assert client.post('/api/auth/refresh', headers=H).status_code == 401


def test_logout_clears_cookies(client, gotrue):
    res = client.post('/api/auth/logout', headers=H)
    c = _cookies(res)
    assert all(n in c for n in (A.AT, A.RT, A.FLAG))
