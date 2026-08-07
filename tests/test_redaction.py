"""
سجل التدقيق مايخزّنش أسرار.

`audit_log` بيخزّن جسم الطلب كامل في admin_audit_log. من غير
إخفاء، أي تغيير باسورد بيخلي كلمة السر مكتوبة نص صريح في سجل
بيتقرا من الأدمن وبيتصدّر في التقارير.
"""
from core import _redact


def test_password_is_redacted():
    out = _redact({'email': 'a@b.com', 'password': 'S3cret!'})
    assert out['password'] == '***REDACTED***'
    assert out['email'] == 'a@b.com', 'الحقول العادية لازم تفضل زي ما هي'


def test_common_secret_names_are_covered():
    payload = {
        'access_token': 't', 'api_key': 'k', 'client_secret': 's',
        'otp': '1234', 'iban': 'AE07', 'newPassword': 'x',
    }
    out = _redact(payload)
    assert all(v == '***REDACTED***' for v in out.values()), out


def test_nested_and_list_payloads_are_redacted():
    out = _redact({'users': [{'name': 'ali', 'password': 'p'}]})
    assert out['users'][0]['password'] == '***REDACTED***'
    assert out['users'][0]['name'] == 'ali'


def test_deep_recursion_is_bounded():
    """حمولة متداخلة بعمق كبير مالازمش تعمل recursion لا نهائي."""
    deep = cur = {}
    for _ in range(50):
        cur['x'] = {}
        cur = cur['x']
    _redact(deep)   # المفروض ترجع من غير ما ترمي


def test_non_dict_payload_passes_through():
    assert _redact('plain') == 'plain'
    assert _redact(42) == 42


def test_cleanup_prunes_rate_limit_log(client, admin_supabase, monkeypatch):
    """`rate_limit_log` لازم يتنضّف — وإلا التحويل لـRATE_LIMIT_BACKEND=db
    بيخلّي الجدول يكبر بلا حدود (صف لكل طلب محدود، ومحدش بيمسحه).

    الدالة كانت موجودة في السكيما ومحدش بينده عليها.
    """
    monkeypatch.setenv('CRON_SECRET', 's3cr3t')
    r = client.post('/api/admin/cleanup', json={},
                    headers={'X-Cron-Secret': 's3cr3t'})
    assert r.status_code == 200
    names = [c['name'] for c in admin_supabase.rpc_calls()]
    assert 'cleanup_rate_limit_log' in names, names
