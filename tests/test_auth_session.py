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


def test_held_mfa_issues_no_session_without_enrollment(client, gotrue, monkeypatch):
    import core

    monkeypatch.setattr(core, 'BARQ_REQUIRE_MFA', True)
    monkeypatch.setattr(core, '_jwt_aal', lambda token: 'aal1')
    _, replies = gotrue
    replies['/token?grant_type=password'] = (200, SESSION)
    replies['/user'] = (200, {'factors': []})
    res = client.post('/api/auth/login', json={'email': 'qa@example.test', 'password': 'fixture'}, headers=H)
    assert res.status_code == 401
    assert A.AT not in _cookies(res) and A.RT not in _cookies(res)


def test_strict_mfa_pending_rejected_then_verified(client, gotrue, monkeypatch):
    import core

    monkeypatch.setattr(core, 'BARQ_REQUIRE_MFA', True)
    monkeypatch.setattr(core, '_jwt_aal', lambda token: 'aal2' if token == 'fixture-verified' else 'aal1')
    _, replies = gotrue
    replies['/token?grant_type=password'] = (200, SESSION)
    replies['/user'] = (200, {'factors': [{'id': 'f1', 'status': 'verified', 'factor_type': 'totp'}]})
    opts = {'headers': H, 'base_url': 'https://localhost'}
    login = client.post('/api/auth/login', json={'email': 'user@example.test', 'password': 'fixture'}, **opts)
    pending = _cookies(login)
    assert login.status_code == 200 and A.MFA in pending
    assert A.AT not in pending and A.RT not in pending
    replies['/factors/f1/challenge'] = (200, {'id': 'demo'})
    replies['/factors/f1/verify'] = (400, {})
    wrong = client.post('/api/auth/mfa', json={'code': '111111'}, **opts)
    assert wrong.status_code == 400 and A.AT not in _cookies(wrong) and A.RT not in _cookies(wrong)
    replies['/factors/f1/verify'] = (200, SESSION)
    low = client.post('/api/auth/mfa', json={'code': '222222'}, **opts)
    assert low.status_code == 401 and A.AT not in _cookies(low)
    replies['/factors/f1/verify'] = (200, {**SESSION, 'access_token': 'fixture-verified'})
    good = client.post('/api/auth/mfa', json={'code': '333333'}, **opts)
    cookies = _cookies(good)
    assert good.status_code == 200 and 'Max-Age=0' in cookies[A.MFA]
    for name in (A.AT, A.RT):
        assert 'HttpOnly' in cookies[name] and 'Secure' in cookies[name]
    assert 'fixture-verified' not in good.get_data(as_text=True)
