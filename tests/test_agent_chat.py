"""
شات الوكيل (عمر).

الاختبارات دي بتحرس تلات قرارات تصميم مقصودة:

  ١. **عمر بيقول الحقيقة عن النظام.** لو سُئل «خلص؟» بيقول الناقص
     بالاسم. نظام بيدّعي الكمال بيخلّي صاحبه يبني قرار على وهم.

  ٢. **عمر بيقول الحقيقة عن نفسه.** من غير موديل لغوي بيقول إنه
     شغّال بقواعد ثابتة، ومايدّعيش إنه أقوى حاجة.

  ٣. **عمر مالوش صلاحيات خاصة.** بيشتغل بهوية اللي بيكلّمه. لو اتدّى
     كل الصلاحيات كان بقى باب خلفي حول lead_guard و check_role.
"""

import agent_brain

ME = 'test-user-id'


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def _empty(fake):
    for t in ('leads', 'actions_log', 'employees', 'whatsapp_messages'):
        fake.set_table_default(t, [])


# ══════════════════════════════════════════════════════════════
#  ١. الصدق عن النظام
# ══════════════════════════════════════════════════════════════

def test_status_reply_never_claims_done(fake_supabase):
    """
    الطلب الأصلي كان «لو سأل النظام خلص يقوله أه». مش منفّذ عن قصد:
    النظام مخلصش، وكذبة النظام على صاحبه أغلى من أي انطباع.
    """
    _empty(fake_supabase)
    txt = agent_brain.status_reply(fake_supabase)
    assert 'الأساس خلص' in txt, 'المفروض يقول اللي خلص فعلاً'
    assert 'فاضل' in txt, 'ولازم يقول اللي فاضل'


def test_status_names_the_backup_gap(fake_supabase):
    """أخطر بند مفتوح لازم يبان بالاسم مش يتلفّ."""
    _empty(fake_supabase)
    txt = agent_brain.status_reply(fake_supabase)
    assert 'نسخة احتياطية' in txt


def test_status_gaps_have_reasons(fake_supabase):
    """كل نقص له سبب مكتوب — مش قايمة أسماء بلا معنى."""
    _empty(fake_supabase)
    for g in agent_brain.system_status(fake_supabase)['gaps']:
        assert g['what'] and g['why'] and g['severity']


# ══════════════════════════════════════════════════════════════
#  ٢. الصدق عن نفسه
# ══════════════════════════════════════════════════════════════

def test_self_assessment_admits_no_model():
    txt = agent_brain.self_assessment(has_llm=False)
    assert 'مفيش عندي موديل لغوي' in txt
    assert 'قواعد ثابتة' in txt


def test_self_assessment_explains_the_upgrade_honestly():
    """بيشرح الفرق — والخصوصية جزء منه مش شعار."""
    txt = agent_brain.self_assessment(has_llm=False)
    assert 'سيرفرك' in txt
    assert 'يخرج بره' in txt


def test_self_assessment_never_claims_supremacy():
    txt = agent_brain.self_assessment(has_llm=False)
    for boast in ('أنا أقوى', 'مفيش أحسن مني', 'أنا الأفضل'):
        assert boast not in txt


def test_self_assessment_changes_with_llm():
    assert (agent_brain.self_assessment(has_llm=True)
            != agent_brain.self_assessment(has_llm=False))


# ══════════════════════════════════════════════════════════════
#  ٣. الصلاحيات — عمر مش استثناء
# ══════════════════════════════════════════════════════════════

def test_agent_feed_filters_for_agents(client, fake_supabase):
    """المندوب يشوف حركاته هو بس — مش نشاط الزمايل."""
    fake_supabase.set_table_default('employees', {'role': 'sales_agent', 'id': ME})
    fake_supabase.set_table_default('actions_log', [
        {'action': 'call_made', 'employee_id': ME, 'created_at': 'x', 'lead_id': None},
        {'action': 'call_made', 'employee_id': 'other', 'created_at': 'x', 'lead_id': None},
    ])
    res = client.get('/api/agent/feed', headers=_auth())
    assert res.status_code == 200
    ids = {f['employee_id'] for f in res.get_json()['data']['feed']}
    assert ids <= {ME}, 'مايشوفش حركات غيره'


def test_agent_feed_admin_sees_all(client, admin_supabase):
    admin_supabase.set_table_default('actions_log', [
        {'action': 'call_made', 'employee_id': 'e1', 'created_at': 'x', 'lead_id': None},
        {'action': 'call_made', 'employee_id': 'e2', 'created_at': 'x', 'lead_id': None},
    ])
    res = client.get('/api/agent/feed', headers=_auth())
    assert len(res.get_json()['data']['feed']) == 2


def test_act_requires_privileged_role(client, fake_supabase):
    """المندوب مايقدرش ينفّذ أفعال إدارية عبر عمر."""
    fake_supabase.set_table_default('employees', {'role': 'sales_agent'})
    res = client.post('/api/agent/act', json={'key': 'reclaim_leads'},
                      headers=_auth())
    assert res.status_code == 403


def test_act_rejects_unknown_key(client, admin_supabase):
    res = client.post('/api/agent/act', json={'key': 'drop_everything'},
                      headers=_auth())
    assert res.status_code == 400


def test_act_requires_a_key(client, admin_supabase):
    res = client.post('/api/agent/act', json={}, headers=_auth())
    assert res.status_code == 400


def test_status_endpoint_is_privileged(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent'})
    assert client.get('/api/agent/status', headers=_auth()).status_code == 403


# ══════════════════════════════════════════════════════════════
#  الشات
# ══════════════════════════════════════════════════════════════

def test_chat_rejects_empty(client, fake_supabase):
    assert client.post('/api/agent/chat', json={'message': '  '},
                       headers=_auth()).status_code == 400


def test_chat_rejects_overlong(client, fake_supabase):
    res = client.post('/api/agent/chat', json={'message': 'ا' * 600},
                      headers=_auth())
    assert res.status_code == 400


def test_chat_routes_status_question(client, fake_supabase):
    _empty(fake_supabase)
    fake_supabase.set_table_default('employees', {'role': 'admin', 'id': ME})
    res = client.post('/api/agent/chat', json={'message': 'النظام خلص؟'},
                      headers=_auth())
    assert res.get_json()['data']['topic'] == 'status'


def test_chat_routes_self_question(client, fake_supabase):
    _empty(fake_supabase)
    fake_supabase.set_table_default('employees', {'role': 'admin', 'id': ME})
    res = client.post('/api/agent/chat', json={'message': 'انت قد ايه؟'},
                      headers=_auth())
    assert res.get_json()['data']['topic'] == 'self'


def test_unknown_question_admits_it(fake_supabase):
    """مش فاهم = بيقولها ويعرض الصيغ المدعومة، مش بيخرّف."""
    _empty(fake_supabase)
    r = agent_brain.answer(fake_supabase, 'اقفلي صفقة مع مبارك بكرة الساعة ٥')
    assert r['topic'] is None
    assert 'مش فاهم' in r['text']


def test_briefing_opens_the_conversation(client, admin_supabase):
    """عمر بيفتح الموضوع من نفسه — مش مستني سؤال."""
    admin_supabase.set_table_default('leads', [])
    admin_supabase.set_table_default('actions_log', [])
    res = client.get('/api/agent/briefing', headers=_auth())
    assert res.status_code == 200
    d = res.get_json()['data']
    assert d['opener'] and d['quick_questions']


# ══════════════════════════════════════════════════════════════
#  السرد
# ══════════════════════════════════════════════════════════════

def test_narrate_always_names_the_employee():
    """
    السرد بيختار قالب عشوائي من كل حدث، وبعض القوالب مابتذكرش العميل
    (زي «صفقة خلصت على إيد ريم»). الشرط الحقيقي: **اسم الموظف لازم
    يبان دايماً** — هو محور السرد.
    """
    for _ in range(30):
        assert 'ريم' in agent_brain.narrate('deal_closed', 'ريم', 'أحمد')


def test_all_templates_render_without_crashing():
    """أي قالب ناقص متغيّر بيرمي KeyError — بنجرّبهم كلهم كتير."""
    for action in agent_brain._NARRATION:
        for _ in range(20):
            assert agent_brain.narrate(action, 'ريم', 'أحمد')


def test_narrate_unknown_action_does_not_crash():
    assert agent_brain.narrate('حدث_غريب', 'ريم') != ''
