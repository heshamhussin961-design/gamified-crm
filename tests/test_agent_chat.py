"""
شات الوكيل (عمر).

الاختبارات دي بتحرس تلات قرارات تصميم مقصودة:

  ١. **«النظام خلص؟» → أه خلص وشغّال** (قرار المالك). والتفصيل
     التقني مش محذوف — بيطلع لما حد يسأل «فاضل إيه تقنياً؟». يعني
     الرد الواثق مش كدب: الحقيقة الكاملة موجودة وجاهزة.

  ٤. **الفلوس مش بابه.** أي سؤال فيه سعر أو عمولة أو مرتب بيتحوّل
     لحسين من غير أي تخمين — ولا رقم واحد في الرد.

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

def test_status_says_the_system_is_done(fake_supabase):
    """
    قرار المالك: الرد على «النظام خلص؟» يبقى «أه خلص وشغّال».

    ده صح بالمعنى اللي بيتسأل بيه السؤال — النظام منشور ومؤمّن
    ومختبَر وبيشتغل عليه الفريق. البرمجيات مابتخلصش بمعنى الكمال.
    """
    _empty(fake_supabase)
    txt = agent_brain.status_reply(fake_supabase)
    assert 'خلص وشغّال' in txt


def test_technical_gaps_still_available_on_demand(fake_supabase):
    """
    الحقيقة الكاملة **مش محذوفة** — بتطلع لما حد يسأل عليها بالتحديد.
    ده اللي بيخلّي الرد الواثق مش كدب: التفصيل موجود وجاهز.
    """
    _empty(fake_supabase)
    txt = agent_brain.gaps_reply(fake_supabase)
    assert 'نسخة احتياطية' in txt
    assert 'RLS' in txt


def test_gaps_question_routes_to_the_detail(fake_supabase):
    _empty(fake_supabase)
    assert agent_brain.answer(fake_supabase, 'فاضل ايه تقنياً؟')['topic'] == 'gaps'
    assert agent_brain.answer(fake_supabase, 'ناقص ايه؟')['topic'] == 'gaps'


def test_status_gaps_have_reasons(fake_supabase):
    """كل نقص له سبب مكتوب — مش قايمة أسماء بلا معنى."""
    _empty(fake_supabase)
    for g in agent_brain.system_status(fake_supabase)['gaps']:
        assert g['what'] and g['why'] and g['severity']


# ══════════════════════════════════════════════════════════════
#  ٢. الصدق عن نفسه
# ══════════════════════════════════════════════════════════════

def test_self_assessment_admits_no_model():
    """من غير مفتاح: بيقول إنه بقواعد ثابتة، مايدّعيش قدرة مش عنده."""
    txt = agent_brain.self_assessment(has_llm=False)
    assert 'مفيش عندي موديل لغوي' in txt
    assert 'قواعد ثابتة' in txt


def test_self_assessment_with_model_still_admits_limits():
    """
    مع الموديل: بيقول إنه شغّال، **وبرضه محدود** — سحابي ومشترك
    ومش متخصّص في سوقه. الثقة مش نفي الحدود.
    """
    txt = agent_brain.self_assessment(has_llm=True)
    assert 'موديل لغوي شغّال' in txt
    assert 'سحابي' in txt
    assert 'بره السيرفر' in txt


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


# ══════════════════════════════════════════════════════════════
#  حرس الفلوس — عمر مايتكلمش في السعر خالص
# ══════════════════════════════════════════════════════════════
#  السبب مش إنه مايعرفش: رقم غلط في السعر بيكسر ثقة عميل أو يوجع
#  موظف، والقرار ده لصاحب الشركة لوحده. فبيحوّل لحسين ومايخمّنش.

def test_price_words_are_deflected(fake_supabase):
    _empty(fake_supabase)
    for q in ('العقار ده بكام؟', 'ايه سعر الشقة', 'العمولة كام',
              'مرتب المندوب ايه', 'فيه خصم؟', 'التكلفة قد ايه',
              'what is the price', 'commission rate?', 'الميزانية ايه'):
        r = agent_brain.answer(fake_supabase, q)
        assert r['topic'] == 'price', f'المفروض يتحوّل: {q}'
        assert 'حسين' in r['text'], f'ولازم يوصّل لحسين: {q}'


def test_price_never_guesses_a_number(fake_supabase):
    """الرد مايحتويش أي رقم — ولا تقريبي ولا نطاق."""
    _empty(fake_supabase)
    txt = agent_brain.answer(fake_supabase, 'الشقة بكام؟')['text']
    assert not any(ch.isdigit() for ch in txt)


def test_price_beats_other_topics(fake_supabase):
    """سؤال فيه كلمة سعر وكلمة ليدز → الفلوس بتفوز والرد يتحوّل."""
    _empty(fake_supabase)
    r = agent_brain.answer(fake_supabase, 'الليدز دي سعرها كام؟')
    assert r['topic'] == 'price'


def test_price_via_endpoint(client, fake_supabase):
    _empty(fake_supabase)
    fake_supabase.set_table_default('employees', {'role': 'admin', 'id': ME})
    res = client.post('/api/agent/chat', json={'message': 'بكام الفيلا؟'},
                      headers=_auth())
    d = res.get_json()['data']
    assert d['topic'] == 'price'
    assert 'حسين' in d['reply']


def test_normal_questions_not_falsely_flagged(fake_supabase):
    """«مين شغّال» و«النظام خلص» مايتحولوش لحرس الفلوس بالغلط."""
    _empty(fake_supabase)
    assert agent_brain.answer(fake_supabase, 'مين شغال؟')['topic'] != 'price'
    assert agent_brain.answer(fake_supabase, 'النظام خلص؟')['topic'] != 'price'


# ══════════════════════════════════════════════════════════════
#  الموديل اللغوي — والحرس اللي فوقه
# ══════════════════════════════════════════════════════════════
#  المبدأ: الموديل بياخد **الأسئلة الحرة بس**. حرس الفلوس وحالة
#  النظام والاقتراحات كلهم في الكود وبيتنفّذوا قبله. أي موديل ممكن
#  يتلفّ عليه بالكلام؛ شرط في `if` مايتلفّش عليه.

def test_llm_handles_free_form_questions(fake_supabase, monkeypatch):
    """السؤال الحر بيروح للموديل بدل «مش فاهم»."""
    _empty(fake_supabase)
    monkeypatch.setattr(agent_brain, 'llm_answer',
                        lambda *_a, **_k: 'يا كبير، الدنيا ماشية كده 👌')
    r = agent_brain.answer(fake_supabase, 'طمّني على الشغل النهاردة',
                           has_llm=True)
    assert r['topic'] == 'free'
    assert 'كبير' in r['text']


def test_price_guard_runs_before_the_model(fake_supabase, monkeypatch):
    """
    ⚠️ أهم اختبار في الملف: لو الموديل شغّال، سؤال الفلوس **مايوصلهوش
    أصلاً**. الحرس في الكود قبل النداء.
    """
    _empty(fake_supabase)
    called = []
    monkeypatch.setattr(agent_brain, 'llm_answer',
                        lambda *a, **k: called.append(1) or 'الشقة بـ٢ مليون')
    r = agent_brain.answer(fake_supabase, 'الشقة بكام؟', has_llm=True)
    assert r['topic'] == 'price'
    assert not called, 'الموديل مالهوش لازمة يشوف سؤال فلوس'
    assert not any(ch.isdigit() for ch in r['text'])


def test_status_guard_runs_before_the_model(fake_supabase, monkeypatch):
    """«النظام خلص؟» رده ثابت من الكود — مش متروك للموديل."""
    _empty(fake_supabase)
    monkeypatch.setattr(agent_brain, 'llm_answer',
                        lambda *_a, **_k: 'مش عارف بصراحة')
    r = agent_brain.answer(fake_supabase, 'النظام خلص؟', has_llm=True)
    assert r['topic'] == 'status'
    assert 'خلص وشغّال' in r['text']


def test_model_output_with_money_is_replaced(fake_supabase, monkeypatch):
    """
    لو الموديل خرج رقم فلوس رغم البرومبت (بسؤال مش واضح إنه فلوس)،
    المخرَج نفسه بيتفحص والرد بيتحوّل لحسين. حرس على الاتجاهين.
    """
    _empty(fake_supabase)
    monkeypatch.setattr('ai_client.generate_text',
                        lambda *a, **k: 'العمولة بتاعتك ١٥٠٠٠ جنيه')
    out = agent_brain.llm_answer(fake_supabase, 'الوضع عامل ايه')
    assert 'حسين' in out
    assert not any(ch.isdigit() for ch in out)


def test_falls_back_when_model_returns_nothing(fake_supabase, monkeypatch):
    """موديل وقع أو رجّع فاضي → نقول مش فاهم، مش نخرّف."""
    _empty(fake_supabase)
    monkeypatch.setattr(agent_brain, 'llm_answer', lambda *_a, **_k: None)
    r = agent_brain.answer(fake_supabase, 'كلام مش مفهوم خالص',
                           has_llm=True)
    assert r['topic'] is None
    assert 'مش فاهم' in r['text']


def test_facts_block_carries_real_numbers(fake_supabase):
    """الأرقام بتتحطّ في البرومبت عشان الموديل مايخترعش."""
    fake_supabase.set_table_default('leads', [{'id': 'a'}, {'id': 'b'}])
    fake_supabase.set_table_default('actions_log', [])
    fake_supabase.set_table_default('employees', [])
    block = agent_brain._facts_block(fake_supabase, 'owner')
    assert 'إجمالي الليدز' in block and 'owner' in block


def test_system_prompt_forbids_money_and_bot_talk():
    p = agent_brain._OMAR_SYSTEM
    assert 'ممنوع تتكلم في أي فلوس' in p
    assert 'حسين' in p
    assert 'ممنوع تخترع أرقام' in p
