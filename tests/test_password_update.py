"""
تغيير كلمة السر الذاتي.

⚠️ الباج: المسار كان بينده `supabase.auth.update_user({...})`.

`supabase` هو الكلاينت العام بمفتاح الخدمة، المتعمّل مرة واحدة وقت
الإقلاع ومفيهوش أي جلسة (محدش عمل عليه sign_in). و`auth.update_user`
بتشتغل على **جلسة الكلاينت** — فكانت بترمي خطأ جلسة مفقودة، وبيرجع
للمستخدم كـ400 غامضة.

يعني زرار «تغيير كلمة السر» في `admin.html` وفي تطبيق الموبايل
(`apps/mobile/lib/api.js`) كان بيفشل **دايماً**. مش حالة نادرة —
كل مرة.

الصح مع مفتاح الخدمة هو `admin.update_user_by_id`: بتاخد الهوية
صراحةً بدل ما تعتمد على جلسة مش موجودة.
"""

import types


class _AuthSpy:
    """
    بيحاكي `supabase.auth` بالفرق المهم: `update_user` **بترمي**.

    ده بالظبط سلوك gotrue مع كلاينت من غير جلسة — ومن غير المحاكاة
    دي الاختبار مش هيفرّق بين النداء الصح والغلط.
    """

    def __init__(self):
        self.admin_calls = []
        self.session_calls = []

        outer = self

        class _Admin:
            def update_user_by_id(self, uid, attrs):
                outer.admin_calls.append((uid, attrs))
                return types.SimpleNamespace(user=types.SimpleNamespace(id=uid))

        self.admin = _Admin()

    def update_user(self, attrs):
        self.session_calls.append(attrs)
        raise Exception('Auth session missing!')

    def get_user(self, _token):
        return types.SimpleNamespace(
            user=types.SimpleNamespace(id='test-user-id', email='t@test.com'))


def _install(monkeypatch, fake_supabase):
    spy = _AuthSpy()
    monkeypatch.setattr(fake_supabase, 'auth', spy, raising=False)
    return spy


def test_uses_admin_api_not_the_sessionless_client(client, fake_supabase,
                                                    monkeypatch):
    """الانحدار الأساسي: لازم يعدّي على `admin.update_user_by_id`."""
    spy = _install(monkeypatch, fake_supabase)
    res = client.post('/api/auth/password/update',
                      json={'new_password': 'longenough1'},
                      headers={'Authorization': 'Bearer t'})

    assert not spy.session_calls, (
        'لسه بينده `auth.update_user` على كلاينت من غير جلسة — '
        'ده اللي كان بيفشل دايماً.'
    )
    assert spy.admin_calls, 'مانداش `admin.update_user_by_id` خالص'
    assert res.status_code == 200, f'رد بـ{res.status_code} بدل 200'


def test_targets_the_authenticated_user_only(client, fake_supabase,
                                             monkeypatch):
    """
    الهوية لازم تيجي من التوكن مش من البودي.

    لو المسار خد `user_id` من الجسم، أي موظف كان غيّر باسورد الأدمن.
    """
    spy = _install(monkeypatch, fake_supabase)
    client.post('/api/auth/password/update',
                json={'new_password': 'longenough1',
                      'user_id': 'someone-else',
                      'id': 'someone-else'},
                headers={'Authorization': 'Bearer t'})

    assert spy.admin_calls
    uid, attrs = spy.admin_calls[0]
    assert uid == 'test-user-id', (
        f'غيّر باسورد {uid!r} بدل صاحب التوكن — ترقية صلاحيات.'
    )
    assert attrs == {'password': 'longenough1'}


def test_short_password_rejected_before_any_call(client, fake_supabase,
                                                 monkeypatch):
    spy = _install(monkeypatch, fake_supabase)
    res = client.post('/api/auth/password/update',
                      json={'new_password': 'short'},
                      headers={'Authorization': 'Bearer t'})
    assert res.status_code == 400
    assert not spy.admin_calls, 'ندّى Supabase قبل ما يتحقق من الطول'


def test_requires_authentication(client, fake_supabase):
    """
    من غير توكن مفيش تغيير — `@require_auth` لازم تكون موجودة.

    ⚠️ `X-Requested-With` مطلوب هنا عشان نعدّي من حارس الـCSRF
    (`csrf_check` في app.py) — من غيره الرد بيبقى 403 من الحارس
    قبل ما `require_auth` تشتغل أصلاً، والاختبار مايكونش بيقيس
    اللي احنا عايزين نقيسه.
    """
    res = client.post('/api/auth/password/update',
                      json={'new_password': 'longenough1'},
                      headers={'X-Requested-With': 'XMLHttpRequest'})
    assert res.status_code == 401
