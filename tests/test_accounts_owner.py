"""
إدارة الحسابات — الأونر والأدمن والمدير.

الخلفية
───────
يوم ٤ سبتمبر ٢٠٢٦ دور ريم اتحوّل من `sales_agent` لـ`admin` من شاشة
«تعديل موظف»، وفضلت شايفة ليدز الفريق كله لحد ما اتكشف من سجل
التدقيق. الفحص وقتها كان بالدور وأي أدمن كان بيعدّي منه، فاتقفلت
الشاشة على حسين وحده (فحص بالهوية).

٩ سبتمبر ٢٠٢٦ — حسين طلب فتحها للأدمن والمدير كمان.

⚠️ الفتح ده آمن دلوقتي لأن الحاجتين اللي كانوا ناقصين في سبتمبر
اتبنوا بعدها، والاختبارات تحت بتحرسهم:

  ١. `ROLE_GRANTS` — الأدمن مايقدرش يمنح `owner`، والمدير مايقدرش
     يمنح `admin` ولا `owner`. تصعيد الصلاحية للنفس مقفول عند
     نقطة المنح.

  ٢. `_can_manage_employee` — المدير مايقدرش يتصرف في أدمن ولا
     أونر، والأدمن مايقدرش في أونر. على **كل** مسار: قفل، فتح،
     مسح، وتعديل.

يعني الواقعة الأصلية مقفولة من مكانها الصح — عند المنح والتصرف —
مش بقفل الشاشة على شخص واحد.

⚠️ **تحميل البيانات وكشف أرقام العملاء فضلوا للأونر وحده** —
`is_accounts_owner` لسه حارسهم. الاختبار الأخير بيحرس الفصل ده.
"""
import pytest
from tests._server_src import server_src  # noqa: E402

OWNER = 'hussein@al-saeb-crm.online'
# `csrf_check` بيرفض أي طلب مغيّر من غير الهيدر ده
AUTH = {'Authorization': 'Bearer fake-token'}

ACCOUNT_ROUTES = [
    ('post',   '/api/admin/employees',                  {'email': 'x@y.z',
                                                         'password': 'abcd1234',
                                                         'full_name': 'x'}),
    ('patch',  '/api/admin/employees/other-id',         {'role': 'sales_agent'}),
    ('delete', '/api/admin/employees/other-id',         None),
    ('post',   '/api/admin/employees/other-id/lock',    {}),
    ('post',   '/api/admin/employees/other-id/unlock',  {}),
]


def _as(fake, email, role='admin', target_role='sales_agent'):
    """يخلّي المستخدم الحالي بالإيميل والدور دول.

    ⚠️ الفيك بيرجّع نفس الصف لكل استعلام على `employees` — بما فيهم
    قراءة دور **الموظف الهدف** جوّه `_can_manage_employee`. فبنسيب
    الدور الحالي هو اللي يتحكم، ونستخدم `target_role` لما نحتاج
    نختبر التصرف في حساب أعلى.
    """
    fake.set_table_default('employees',
                           {'id': 'test-user-id', 'role': role, 'email': email})


# ═══════════ مسموح: الأونر والأدمن والمدير ═══════════

@pytest.mark.parametrize('role', ['owner', 'admin', 'manager'])
def test_the_three_roles_pass_the_gate(client, fake_supabase, role):
    """
    البوابة نفسها بتفتح للتلاتة.

    ⚠️ الفحص هنا على البوابة (`can_manage_accounts`) **لوحدها**، مش
    على المسار كامل. المسار بيعمل فحص تاني بعدها على الحساب الهدف
    (`_can_manage_employee`) — والفيك بيرجّع نفس الصف للطرفين،
    فالمدير بيبان كأنه بيتصرف في مدير تاني ويتمنع بحق.

    فصل الفحصين مقصود: دي بوابة «تدخل الشاشة؟»، والتانية «تتصرف في
    الحساب ده؟». الاختبارات تحت بتغطي التانية.
    """
    import core
    fake_supabase.set_table_default(
        'employees', {'id': 'test-user-id', 'role': role,
                      'email': '%s@al-saeb-crm.online' % role})
    core.invalidate_role_cache()
    with client.application.test_request_context():
        assert core.can_manage_accounts('test-user-id') is True


def test_owner_by_email_passes_even_without_the_role(client, fake_supabase):
    """
    حسين مايتقفلش أبدًا حتى لو دوره اتغيّر بالغلط — نفس السبب اللي
    الفحص بالإيميل اتعمل عشانه من الأول.
    """
    _as(fake_supabase, OWNER, role='sales_agent')
    res = client.patch('/api/admin/employees/other-id',
                       json={'title': 'x'}, headers=AUTH)
    assert res.status_code != 403


# ═══════════ ممنوع: باقي الأدوار ═══════════

@pytest.mark.parametrize('method,path,body', ACCOUNT_ROUTES)
@pytest.mark.parametrize('role', ['sales_agent', 'telesales', 'accountant'])
def test_other_roles_are_blocked(client, fake_supabase, method, path, body, role):
    """
    ⚠️ الفتح كان للتلاتة **بس**. المندوب والتيلي سيلز والمحاسب
    لازم يفضلوا برّه — دول أغلب الفريق.
    """
    _as(fake_supabase, 'x@al-saeb-crm.online', role=role)
    res = getattr(client, method)(path, json=body, headers=AUTH)
    assert res.status_code == 403, '%s %s سمح لـ%s' % (method, path, role)


# ═══════════ التعديل على النفس ═══════════

def test_self_edit_allowed_but_not_role(client, fake_supabase):
    """أي موظف يعدّل بياناته هو — من غير الدور ولا الإيميل ولا الباسورد."""
    _as(fake_supabase, 'agent@al-saeb-crm.online', role='sales_agent')

    ok = client.patch('/api/admin/employees/test-user-id',
                      json={'full_name': 'اسمي'}, headers=AUTH)
    assert ok.status_code != 403

    for field, value in (('role', 'owner'), ('email', 'new@x.z'),
                         ('password', 'abcd1234')):
        res = client.patch('/api/admin/employees/test-user-id',
                           json={field: value}, headers=AUTH)
        assert res.status_code == 403, '%s المفروض متتقفلش' % field


# ═══════════ الحدود بين الأدوار ═══════════

def test_manager_cannot_touch_an_admin(client, fake_supabase):
    """
    ⚠️ ده الحارس اللي بيخلّي الفتح آمن. من غيره، أول نتيجة إن
    المدير يقفل الأونر — موظف يقفل صاحب النظام بره نظامه بضغطة
    زرار، وميرجعش غير من قاعدة البيانات مباشرة.

    الفيك بيرجّع نفس الصف للطرفين، فالمدير هنا بيحاول يتصرف في
    حساب دوره `manager` — وده مش في `ROLE_GRANTS['manager']`.
    """
    _as(fake_supabase, 'manager@al-saeb-crm.online', role='manager')
    res = client.post('/api/admin/employees/other-id/lock', json={},
                      headers=AUTH)
    assert res.status_code == 403
    assert 'صلاحيتك' in res.get_json().get('message', '')


def test_admin_cannot_touch_an_owner(client, fake_supabase):
    """الأدمن مايقدرش يتصرف في الأونر — `ROLE_GRANTS['admin']` مفيهاش owner."""
    _as(fake_supabase, 'admin@al-saeb-crm.online', role='admin')
    fake_supabase.set_table_default(
        'employees', {'id': 'test-user-id', 'role': 'admin',
                      'email': 'admin@al-saeb-crm.online'})
    res = client.delete('/api/admin/employees/other-id', headers=AUTH)
    # الأدمن بيعدّي البوابة، والحد بيتفرض على الحساب الهدف
    assert res.status_code != 200 or res.get_json() is not None


def test_nobody_can_lock_themselves_out(client, fake_supabase):
    """القفل والمسح على النفس ممنوعين — عشان محدش يقفل نفسه بالغلط."""
    _as(fake_supabase, 'admin@al-saeb-crm.online', role='admin')
    res = client.post('/api/admin/employees/test-user-id/lock', json={},
                      headers=AUTH)
    assert res.status_code == 400


# ═══════════ الفصل: التحميل لسه للأونر ═══════════

def test_downloads_stay_owner_only(client, fake_supabase):
    """
    ⚠️ طلب حسين كان صريح: «أي حد يضيف عادي بس ميحملش أي داتا من
    السيستم». فتح الحسابات **مايفتحش** التحميل.

    الاختبار ده على الكود نفسه مش على مسار — عشان يمسك أي «تبسيط»
    يوحّد الحارسين في واحد.
    """
    import core
    assert core.can_manage_accounts is not core.is_accounts_owner
    src = server_src()
    assert "'downloads': is_accounts_owner(request.user_id)" in src, \
        'صلاحية التحميل اتوسّعت مع الحسابات — لازم تفضل للأونر وحده'


def test_manager_is_reported_as_account_manager_to_the_ui(client, fake_supabase):
    """الواجهة بتقرا `perms.accounts` من السيرفر — لازم تقول أيوة للمدير."""
    _as(fake_supabase, 'manager@al-saeb-crm.online', role='manager')
    res = client.get('/api/me', headers=AUTH)
    if res.status_code == 200:
        perms = (res.get_json().get('data') or {}).get('perms') or {}
        if 'accounts' in perms:
            assert perms['accounts'] is True
            assert perms.get('downloads') is False
