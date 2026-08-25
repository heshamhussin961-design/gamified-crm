"""
اختبارات حارس الليد (lead_guard) — OWASP API1: BOLA.

الخلل اللي الاختبارات دي بتقفله: `@require_auth` كان بيتأكد إن
اللي بيطلب مسجّل دخول بس، من غير ما يسأل الليد ده بتاع مين. أي
موظف كان يقدر يقرا بيانات أي عميل (تليفون وميزانية) بـID، وأهم
من كده يبعت PATCH بـassigned_to ويحوّل الليد لنفسه.

كل اختبار هنا بيتأكد من ناحيتين: الممنوع اتمنع فعلاً، **و**
المسموح لسه شغّال (عشان الحماية ماتكسرش الاستخدام العادي).
"""

import json

OTHER = 'another-employee-id'
ME = 'test-user-id'


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def _own_lead(fake, **extra):
    fake.set_table_default('leads', {'id': 'L1', 'assigned_to': ME, **extra})


def _others_lead(fake, **extra):
    fake.set_table_default('leads', {'id': 'L1', 'assigned_to': OTHER, **extra})


# ══════════════════════════════════════════════════════════════
#  قراءة الليد
# ══════════════════════════════════════════════════════════════

def test_agent_cannot_read_another_agents_lead(client, fake_supabase):
    _others_lead(fake_supabase, name='عميل مش بتاعي', phone='0500000000')
    res = client.get('/api/leads/L1', headers=_auth())
    assert res.status_code == 403


def test_agent_can_read_own_lead(client, fake_supabase):
    _own_lead(fake_supabase, name='عميلي', status='new')
    res = client.get('/api/leads/L1', headers=_auth())
    assert res.status_code == 200


def test_admin_can_read_any_lead(client, admin_supabase):
    admin_supabase.set_table_default('leads', {'id': 'L1', 'assigned_to': OTHER})
    res = client.get('/api/leads/L1', headers=_auth())
    assert res.status_code == 200


# ══════════════════════════════════════════════════════════════
#  التعديل + سرقة الليد
# ══════════════════════════════════════════════════════════════

def test_agent_cannot_patch_another_agents_lead(client, fake_supabase):
    _others_lead(fake_supabase)
    res = client.patch(
        '/api/leads/L1',
        data=json.dumps({'name': 'اتغيّر'}),
        content_type='application/json',
        headers=_auth(),
    )
    assert res.status_code == 403


def test_agent_cannot_reassign_someone_elses_lead_to_self(client, fake_supabase):
    """
    السيناريو الأصلي: الموظف بياخد ليد زميله لنفسه — والعمولة معاه.

    ⚠️ **الفيكستشر اتغيّرت من `_own_lead` لـ`_others_lead` عن قصد،
    والاختبار بقى أقوى مش أضعف.**

    النسخة القديمة كانت بتحط الليد **بتاع الموظف نفسه** وتبعت
    `assigned_to: ME` — يعني «حوّله لنفسه وهو أصلاً بتاعه». ده مش
    تحويل، وماكانش بيختبر السرقة اللي العنوان بيتكلم عنها. اللي كان
    بيرجّع 403 وقتها هو قاعدة «فيه `assigned_to` في الطلب؟ ارفض» —
    وهي القاعدة اللي كانت بتمنع المندوب يعدّل **اسم** عميله كمان،
    لأن الفورم بيبعت المفتاح ده دايمًا (شوف
    tests/test_lead_edit_permissions.py).

    دلوقتي الفحص على «هل الموظف اتغيّر فعلاً؟»، والاختبار ده بيحط
    السيناريو الحقيقي: ليد **مش بتاعه** وهو بياخده.
    """
    _others_lead(fake_supabase)
    res = client.patch(
        '/api/leads/L1',
        data=json.dumps({'assigned_to': ME}),
        content_type='application/json',
        headers=_auth(),
    )
    assert res.status_code == 403
    # ومحصلش أي تحديث فعلي — الرفض قبل ما يوصل للجدول
    assert not [c for c in fake_supabase.calls() if c.get('op') == 'update']


def test_agent_cannot_hand_own_lead_to_a_colleague(client, fake_supabase):
    """
    الاتجاه التاني: ليده هو، بيحاول يديه لزميله من فورم التعديل.

    التحويل بين الموظفين ليه مسار خاص فيه سجل وموافقة — مايعديش من
    مسار التعديل العادي حتى لو الليد بتاعه.
    """
    _own_lead(fake_supabase)
    res = client.patch(
        '/api/leads/L1',
        data=json.dumps({'assigned_to': OTHER}),
        content_type='application/json',
        headers=_auth(),
    )
    assert res.status_code == 403
    assert not [c for c in fake_supabase.calls() if c.get('op') == 'update']


# ملحوظة على الاختبارين الجايين: بنتأكد إن الطلب **عدّى الحارس**
# ووصل للتحديث فعلاً، مش إنه رجّع 200. السبب إن FakeSupabase
# بيرجّع dict من update بينما الكود بيقرا result.data[0]، فأي
# تحديث ناجح بيرجّع 500 من الفيكستشر — سلوك قديم مش علاقة له
# بالصلاحيات. المهم هنا: مفيش 403، وفيه update على جدول leads.

def test_agent_can_still_edit_own_lead_fields(client, fake_supabase):
    _own_lead(fake_supabase)
    res = client.patch(
        '/api/leads/L1',
        data=json.dumps({'budget': 500000}),
        content_type='application/json',
        headers=_auth(),
    )
    assert res.status_code != 403
    assert any(c.get('op') == 'update' and 'budget' in (c.get('data') or {})
               for c in fake_supabase.calls())


def test_admin_can_reassign(client, admin_supabase):
    admin_supabase.set_table_default('leads', {'id': 'L1', 'assigned_to': OTHER})
    res = client.patch(
        '/api/leads/L1',
        data=json.dumps({'assigned_to': ME}),
        content_type='application/json',
        headers=_auth(),
    )
    assert res.status_code != 403
    assert any(c.get('op') == 'update' and (c.get('data') or {}).get('assigned_to') == ME
               for c in admin_supabase.calls())


# ══════════════════════════════════════════════════════════════
#  المسارات الفرعية — نفس البيانات من باب تاني
# ══════════════════════════════════════════════════════════════

def test_subresources_blocked_for_another_agents_lead(client, fake_supabase):
    """الملاحظات والتاريخ والإيميلات فيها نفس بيانات العميل."""
    _others_lead(fake_supabase)
    for path in ('/api/leads/L1/notes', '/api/leads/L1/history', '/api/leads/L1/emails'):
        res = client.get(path, headers=_auth())
        assert res.status_code == 403, f'{path} رجّع {res.status_code} بدل 403'


def test_lock_blocked_for_another_agents_lead(client, fake_supabase):
    _others_lead(fake_supabase)
    res = client.post('/api/leads/L1/lock', json={}, headers=_auth())
    assert res.status_code == 403


# ══════════════════════════════════════════════════════════════
#  بروفايل الموظف
# ══════════════════════════════════════════════════════════════

def test_agent_cannot_read_another_employees_profile(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent', 'id': ME})
    res = client.get(f'/api/admin/employees/{OTHER}/profile', headers=_auth())
    assert res.status_code == 403


def test_agent_can_read_own_profile(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent', 'id': ME})
    res = client.get(f'/api/admin/employees/{ME}/profile', headers=_auth())
    assert res.status_code == 200


def test_my_transfer_writes_audit_row(client, admin_supabase):
    """أخطر عملية على الليدز لازم تسيب أثر في admin_audit_log.

    الراوت كان من غير `@audit_log` خالص — ولما ٦٩٣ ليد فقدوا تعيينهم،
    البحث في `admin_audit_log` رجع نضيف تماماً، فالتشخيص اتعطّل.

    التست بيتأكد من صف التدقيق الفعلي، مش إن الراوت موجود.
    """
    client.post('/api/leads/my-transfer',
                json={'lead_ids': ['L1'], 'target': None},
                headers={'Authorization': 'Bearer t'})
    audit = [c for c in admin_supabase.calls()
             if c.get('op') == 'insert'
             and isinstance(c.get('data'), dict)
             and c['data'].get('action') == 'leads_transfer']
    assert audit, 'مفيش صف تدقيق اتكتب لعملية التحويل/الإرجاع الجماعي'
    assert audit[0]['data'].get('details', {}).get('path') == '/api/leads/my-transfer'
