"""
شات الوكيل (صائب).

الاختبارات دي بتحرس تلات قرارات تصميم مقصودة:

  ١. **«النظام خلص؟» → أه خلص وشغّال** (قرار المالك). والتفصيل
     التقني مش محذوف — بيطلع لما حد يسأل «فاضل إيه تقنياً؟». يعني
     الرد الواثق مش كدب: الحقيقة الكاملة موجودة وجاهزة.

  ٤. **الفلوس مش بابه.** أي سؤال فيه سعر أو عمولة أو مرتب بيتحوّل
     لحسين من غير أي تخمين — ولا رقم واحد في الرد.

  ٢. **صائب بيقول الحقيقة عن نفسه.** من غير موديل لغوي بيقول إنه
     شغّال بقواعد ثابتة، ومايدّعيش إنه أقوى حاجة.

  ٣. **صائب مالوش صلاحيات خاصة.** بيشتغل بهوية اللي بيكلّمه. لو اتدّى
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
    assert 'RLS' in txt
    assert 'إشعار العملاء' in txt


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
    مع الموديل: بيقول إنه شغّال، **وبرضه محدود** — سحابي، يعني
    الكلام بيخرج بره السيرفر والتكلفة بتزيد. الثقة مش نفي الحدود.
    """
    txt = agent_brain.self_assessment(has_llm=True)
    assert 'موديل لغوي شغّال' in txt
    assert 'سحابي' in txt
    assert 'بره سيرفرك' in txt


def test_self_assessment_explains_the_upgrade_honestly():
    """بيشرح الفرق — والخصوصية والتكلفة هما المكسب، مكتوبين بالاسم."""
    txt = agent_brain.self_assessment(has_llm=False)
    assert 'سيرفرك' in txt
    assert 'مابتخرجش' in txt
    assert 'التكلفة تبقى ثابتة' in txt


def test_self_assessment_never_promises_more_intelligence():
    """
    ⚠️ ده أهم اختبار في الملف.

    النص القديم كان بيوحي إن موديل محلي هيخلّي صائب **أذكى** — وده
    غالباً غلط: الموديل المحلي أصغر، فالفهم اللغوي ممكن يقل. لو صاحب
    الشركة دفع في سيرفر بناءً على الوعد ده، هيطلع بنتيجة أسوأ من اللي
    عنده. الاختبار ده بيقفل الباب ده.
    """
    for has_llm in (True, False):
        txt = agent_brain.self_assessment(has_llm=has_llm)
        # لازم يقول صراحة إن المحلي ممكن يبقى أقل، والقرار مش للذكاء
        assert 'أقل' in txt
        assert 'مش عشان أبقى أذكى' in txt
        # ولازم يقول إن التكلفة الحقيقية مش صفر
        assert 'رام أكبر' in txt


def test_self_assessment_points_at_data_as_the_real_win():
    """المكسب الحقيقي في الذكاء = بيانات أكتر، مش سيرفر أكبر."""
    txt = agent_brain.self_assessment(has_llm=True)
    assert 'بياناتك أكتر' in txt


def test_self_assessment_never_claims_supremacy():
    txt = agent_brain.self_assessment(has_llm=False)
    for boast in ('أنا أقوى', 'مفيش أحسن مني', 'أنا الأفضل'):
        assert boast not in txt


def test_self_assessment_changes_with_llm():
    assert (agent_brain.self_assessment(has_llm=True)
            != agent_brain.self_assessment(has_llm=False))


# ══════════════════════════════════════════════════════════════
#  ٣. الصلاحيات — صائب مش استثناء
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
    """المندوب مايقدرش ينفّذ أفعال إدارية عبر صائب."""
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
    """صائب بيفتح الموضوع من نفسه — مش مستني سؤال."""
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
#  حرس الفلوس — صائب مايتكلمش في السعر خالص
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


# ══════════════════════════════════════════════════════════════
#  ٧. حرس الفلوس — يهدّي من غير ما يحكم على رقم
# ══════════════════════════════════════════════════════════════

def test_price_guard_does_not_fire_on_lead_counts():
    """«كام ليد عندي؟» مش سؤال فلوس. الحرس اللي بيولّع على الفاضي بيتتجاهل."""
    for q in ('كام ليد عندي؟', 'عندي كام مندوب؟', 'الف ليد اتوزعوا امتى؟'):
        assert not agent_brain.is_price_question(q), q


def test_price_guard_respects_explicit_denial():
    """«أنا مش بسألك على فلوس» — نفي صريح، مايتردّش عليه برد الفلوس."""
    assert not agent_brain.is_price_question(
        'طيب انا مش بسألك على فلوس، انت شايف ايه؟')


def test_price_guard_still_fires_on_real_price_questions():
    for q in ('العقار ده بكام؟', 'ايه العمولة بتاعتي؟', 'التكلفة كام دولار؟'):
        assert agent_brain.is_price_question(q), q


def test_worried_reply_is_reassuring_not_a_wall():
    """اللي قلقان بيتهدّي — مش بيتصد بنفس الرد الجاف."""
    txt = agent_brain.price_deflection(worried=True)
    assert 'مفيش حاجة تقلق' in txt
    assert 'كلّم حسين' in txt


def test_omar_never_validates_a_quoted_price():
    """
    ⚠️ أهم اختبار في حرس الفلوس.

    لو حد سأل «قالولي ٧٠٠٠ دولار، ده بتمن التكلفة؟» — صائب **ممنوع**
    يقول أه ولا لأ. هو مايشوفش حسابات الشركة، فأي طمأنة على رقم
    بعينه بتبقى كلام مش متأكد منه — ولو طلعت غلط يبقى النظام كدب
    على حد في فلوسه، وده أسوأ من إنه يقول «مش بابي».
    """
    txt = agent_brain.price_deflection(worried=True)
    for verdict in ('بتمن التكلفة', 'السعر عادل', 'بالعكس ده كويس',
                    'الرقم ده مظبوط', 'ده سعر ممتاز'):
        assert verdict not in txt, verdict
    # والنفي لازم يبقى صريح: مش هقولك غالي ولا رخيص
    assert 'مش هقولك' in txt
    # ولازم يقول صراحة إنه مايشوفش الحسابات
    assert 'مابشوفش' in txt


# ══════════════════════════════════════════════════════════════
#  الاسم — مايتصادمش مع أسماء الموظفين
# ══════════════════════════════════════════════════════════════

def test_agent_name_is_saeb():
    assert agent_brain.AGENT_NAME == 'صائب'


def test_agent_name_does_not_collide_with_staff(client, admin_supabase):
    """
    ⚠️ الاسم القديم («عمر») كان بيتصادم مع موظف حقيقي اسمه omar،
    فالسرد كان بيقول «رسالة من omar» والوكيل كمان عمر — والقارئ
    مش عارف ده اللي بيتراقب ولا اللي بيراقب. وده في صفحة بتعرض
    أداء ناس، فالخلط فيها مش تفصيلة شكلية.

    الاختبار ده بيقع لو حد سمّى موظف باسم الوكيل.
    """
    admin_supabase.set_table_default('employees', [
        {'id': '1', 'full_name': 'omar', 'role': 'sales_agent'},
        {'id': '2', 'full_name': 'Reem', 'role': 'sales_agent'},
    ])
    staff = {(e['full_name'] or '').strip().lower()
             for e in admin_supabase.table('employees').select('*').execute().data}
    assert agent_brain.AGENT_NAME.strip().lower() not in staff


def test_gaps_list_does_not_claim_backup_is_missing(fake_supabase):
    """
    ⚠️ حصل فعلاً: النسخة الاحتياطية اتعملت واتأكّدت، والقايمة فضلت
    تقول إنها ناقصة. صائب كان هيقول لصاحب النظام إنه مكشوف وهو مش
    مكشوف — وده يخلّيه يدفع وقت في حاجة خلصت، أو الأوحش: يبطّل
    يصدّق القايمة كلها.

    قايمة نواقص قديمة أسوأ من مفيش قايمة.
    """
    _empty(fake_supabase)
    gaps = agent_brain.system_status(fake_supabase)['gaps']
    for g in gaps:
        assert 'نسخة احتياطية' not in g['what'], (
            'النسخة الاحتياطية اتعملت — لازم تتشال من قايمة الناقص')


# ══════════════════════════════════════════════════════════════
#  أوامر التنفيذ بالكتابة
# ══════════════════════════════════════════════════════════════
#  ⚠️ القاعدة اللي الاختبارات دي بتحرسها:
#  **الكتابة بتجهّز الزرار، ومابتنفّذش.**
#
#  السحب بيشيل ليدز من إيد ناس شغالين عليها، والتوزيع بيغيّر شغل
#  الفريق كله في لحظة — والاتنين مفيش «تراجع» بعدهم. أمر اتفهم غلط
#  من كلمة مكتوبة بيبقى ضرر دايم. عشان كده الرد بيرجع **اقتراح**
#  والأونر بيدوس.

def test_reclaim_command_prepares_a_button_not_an_action(fake_supabase,
                                                         monkeypatch):
    """«اسحب» بيرجّع اقتراح — ومابيسحبش."""
    _empty(fake_supabase)
    import lead_watchdog
    called = {'dry': None}

    def fake_reclaim(db, dry_run=False, **kw):
        called['dry'] = dry_run
        return [{'lead_id': f'l{i}'} for i in range(4)]

    monkeypatch.setattr(lead_watchdog, 'reclaim_untouched_leads', fake_reclaim)
    r = agent_brain.answer(fake_supabase, 'اسحب الليدز الخاملة', role='admin')

    assert r['topic'] == 'reclaim'
    assert called['dry'] is True, 'لازم يبقى جاف — مايلمسش أي ليد'
    assert r['suggestions'][0]['key'] == 'reclaim_leads'
    assert '4' in r['text'] or '٤' in r['text']


def test_reclaim_command_is_privileged(fake_supabase):
    """المندوب مايقدرش يطلب سحب — ولا حتى يشوف الزرار."""
    _empty(fake_supabase)
    r = agent_brain.answer(fake_supabase, 'اسحب الليدز', role='sales_agent')
    assert r['suggestions'] == []
    assert 'صلاحية' in r['text']


def test_reclaim_says_nothing_to_do_when_clean(fake_supabase, monkeypatch):
    _empty(fake_supabase)
    import lead_watchdog
    monkeypatch.setattr(lead_watchdog, 'reclaim_untouched_leads',
                        lambda db, dry_run=False, **kw: [])
    r = agent_brain.answer(fake_supabase, 'اسحب', role='admin')
    assert r['suggestions'] == []


def test_reclaim_admits_when_the_count_failed(fake_supabase, monkeypatch):
    """
    ⚠️ فشل العدّ **مش** صفر.

    لو الاستعلام وقع، إحنا مانعرفش فيه كام ليد خامل — مش عارفين إن
    مفيش. رد «كله تمام» هنا بيخلّي الأونر يسيب ليدز خاملة وهو مطمّن.
    """
    _empty(fake_supabase)
    import lead_watchdog

    def boom(db, dry_run=False, **kw):
        raise RuntimeError('الاستعلام وقع')

    monkeypatch.setattr(lead_watchdog, 'reclaim_untouched_leads', boom)
    r = agent_brain.answer(fake_supabase, 'اسحب', role='admin')
    assert r['suggestions'] == []
    assert 'وقع' in r['text'] or 'ماقدرتش' in r['text']


def test_stop_beats_reclaim_in_routing(fake_supabase):
    """
    ⚠️ «وقف السحب» لازم تتفهم **إيقاف** مش **تشغيل**.

    الجملة فيها كلمة «السحب»، ولو التوجيه فحص `reclaim` الأول كان
    هيرجّع زرار سحب — يعني الأونر يطلب إيقاف فيتعرضله زرار بينفّذ
    عكس طلبه بالظبط. ترتيب `_TOPICS` هو اللي بيمنع ده.
    """
    _empty(fake_supabase)
    r = agent_brain.answer(fake_supabase, 'وقف السحب', role='admin')
    assert r['topic'] == 'stop'
    assert r['suggestions'][0]['key'] == 'pause_watchdog'


def test_stop_is_privileged(fake_supabase):
    _empty(fake_supabase)
    r = agent_brain.answer(fake_supabase, 'وقف السحب', role='sales_agent')
    assert r['suggestions'] == []


def test_analyze_reads_numbers_without_a_model(fake_supabase):
    """التحليل قراءة بحتة — بينفّذ على طول من غير تأكيد ومن غير موديل."""
    _empty(fake_supabase)
    r = agent_brain.answer(fake_supabase, 'حلّل الوضع', role='admin')
    assert r['topic'] == 'analyze'
    assert 'الليدز' in r['text'] and 'الفريق' in r['text']


def test_analyze_flags_a_frozen_team(fake_supabase, monkeypatch):
    """صفر حركة من الفريق كله = مشكلة في النظام، مش تقصير فردي."""
    monkeypatch.setattr(agent_brain, 'system_status', lambda db: {
        'leads': {'total': 100, 'unassigned': 10},
        'team': {'agents': 5, 'active_this_week': 0, 'actions_this_week': 0},
        'gaps': [],
    })
    monkeypatch.setattr(agent_brain, '_dry_reclaim_count', lambda db: 0)
    txt = agent_brain.analyze_reply(fake_supabase, role='admin')
    assert 'صفر حركة' in txt


def test_analyze_flags_orphan_leads(fake_supabase, monkeypatch):
    monkeypatch.setattr(agent_brain, 'system_status', lambda db: {
        'leads': {'total': 100, 'unassigned': 80},
        'team': {'agents': 5, 'active_this_week': 4, 'actions_this_week': 40},
        'gaps': [],
    })
    monkeypatch.setattr(agent_brain, '_dry_reclaim_count', lambda db: 0)
    txt = agent_brain.analyze_reply(fake_supabase, role='admin')
    assert 'نص الليدز' in txt


def test_pause_watchdog_needs_a_privileged_role(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent'})
    res = client.post('/api/agent/act', json={'key': 'pause_watchdog'},
                      headers=_auth())
    assert res.status_code == 403


# ══════════════════════════════════════════════════════════════
#  الصدق عن حالة النظام
# ══════════════════════════════════════════════════════════════

def test_prompt_does_not_hardcode_that_the_system_is_done():
    """
    ⚠️ البرومبت كان مكتوب فيه «النظام خلص وشغّال ✅ — قول أه بثقة».

    ده نص **ثابت**: لو النظام وقع أو فيه ثغرة، صائب كان هيقول «خلص»
    بثقة — وده يناقض أول قاعدة اتبنى عليها الملف («بيقول الحقيقة عن
    النظام»). الحالة لازم تيجي من الأرقام مش من نص محفوظ.
    """
    assert 'قول أه بثقة' not in agent_brain._OMAR_SYSTEM
    assert 'متقولش «خلص» من نفسك' in agent_brain._OMAR_SYSTEM


def test_facts_block_shows_the_model_the_real_gaps(fake_supabase):
    """الموديل لازم يشوف الناقص، مش الأرقام الحلوة بس."""
    _empty(fake_supabase)
    block = agent_brain._facts_block(fake_supabase, 'admin')
    assert 'الناقص المسجّل' in block
    assert 'RLS' in block


# ══════════════════════════════════════════════════════════════
#  كاش الاقتراحات
# ══════════════════════════════════════════════════════════════

def test_suggestions_are_cached(fake_supabase, monkeypatch):
    """
    `suggestions` بتشغّل الحارس كامل، وبتتنده من كل رد تقريباً.
    القياس قبل الكاش: `/api/agent/briefing` = ٤٣٩ مللي.
    """
    _empty(fake_supabase)
    agent_brain.invalidate_suggestions_cache()
    calls = {'n': 0}

    def counted(db, role='sales_agent', lang='ar'):
        calls['n'] += 1
        return [{'key': 'none', 'urgency': 'مفيش', 'text': 'x', 'action': None}]

    monkeypatch.setattr(agent_brain, '_suggestions_uncached', counted)
    agent_brain.suggestions(fake_supabase, 'admin')
    agent_brain.suggestions(fake_supabase, 'admin')
    agent_brain.suggestions(fake_supabase, 'admin')
    assert calls['n'] == 1, 'التلات ندهات لازم يطلعوا استعلام واحد'


def test_cache_is_per_role(fake_supabase, monkeypatch):
    """⚠️ المندوب مايشوفش اقتراحات الأدمن من كاش مشترك."""
    _empty(fake_supabase)
    agent_brain.invalidate_suggestions_cache()
    monkeypatch.setattr(agent_brain, '_suggestions_uncached',
                        lambda db, role='sales_agent', lang='ar': [{'key': role + ':' + lang}])
    assert agent_brain.suggestions(fake_supabase, 'admin')[0]['key'] == 'admin:ar'
    assert agent_brain.suggestions(
        fake_supabase, 'sales_agent')[0]['key'] == 'sales_agent:ar'
    # ⚠️ اللغة جزء من مفتاح الكاش كمان — من غيرها أول موظف بيفتح
    # الصفحة بيحبس نسخة بلغته لكل اللي بعده.
    assert agent_brain.suggestions(fake_supabase, 'admin', 'en')[0]['key'] == 'admin:en'


# ══════════════════════════════════════════════════════════════
#  تطبيع العربي — الهمزة ماتكسرش المطابقة
# ══════════════════════════════════════════════════════════════
#  ⚠️ ده كان بق حقيقي شافه المستخدم: **تلات أزرار سريعة من التمانية
#  مكانوش بيشتغلوا**. الكلمات المفتاحية مكتوبة «نعمل ايه» والزرار
#  مكتوب «نعمل إيه؟» — مطابقة حرفية بتفشل على همزة.
#
#  المستخدم بيدوس زرار **جاهز في الواجهة** والنظام بيرد «مش فاهم».
#  ده بيخلّيه يبطّل يجرّب، وبيبان كأن الوكيل غبي وهو مجرد حرف.

QUICK_CHIPS = [
    ('حلّل الوضع', 'analyze'),
    ('الليدز عاملة إيه؟', 'leads'),
    ('مين شغّال؟', 'team'),
    ('نعمل إيه؟', 'suggest'),
    ('إنت قد إيه؟', 'self'),
    ('اسحب الليدز الخاملة', 'reclaim'),
    ('وزّع الليدز', 'distribute'),
    ('وقف السحب', 'stop'),
]


def test_every_quick_chip_routes_somewhere():
    """
    كل زرار سريع بيتعرض في الواجهة **لازم** يوصل لموضوع.

    الاختبار ده بيمسك أي زرار جديد يتضاف من غير كلمة مفتاحية —
    وده بالظبط اللي حصل مع تلاتة منهم.
    """
    dead = [c for c, _ in QUICK_CHIPS if agent_brain._match_topic(c) is None]
    assert not dead, f'أزرار مش موصولة بأي موضوع: {dead}'


def test_quick_chips_route_to_the_right_topic():
    for chip, expected in QUICK_CHIPS:
        assert agent_brain._match_topic(chip) == expected, (
            f'«{chip}» راح لـ{agent_brain._match_topic(chip)} '
            f'المفروض {expected}')


def test_hamza_and_shadda_do_not_break_matching():
    """نفس الجملة بهمزة ومن غير همزة لازم تدّي نفس النتيجة."""
    pairs = [
        ('نعمل إيه؟', 'نعمل ايه'),
        ('مين شغّال؟', 'مين شغال'),
        ('إنت قد إيه؟', 'انت قد ايه'),
        ('وقّف السحب', 'وقف السحب'),
    ]
    for a, b in pairs:
        topic = agent_brain._match_topic(a)
        assert topic is not None, f'«{a}» مش موصولة بأي موضوع'
        assert topic == agent_brain._match_topic(b)


def test_price_guard_survives_hamza():
    """
    ⚠️ الأهم في الملف ده.

    «الأسعار» بهمزة كانت **بتعدّي من حرس الفلوس** وتوصل للموديل،
    لأن الكلمة المفتاحية مكتوبة «اسعار». حرس بيتلفّ عليه بهمزة
    مش حرس.
    """
    for q in ['الأسعار كام؟', 'إيه التكلفة؟', 'المرتّب امتى؟',
              'العمولة بتاعتي كام؟']:
        assert agent_brain.is_price_question(q), f'عدّى من الحرس: {q}'


def test_normalisation_does_not_make_the_guard_trigger_happy():
    """التطبيع مايخليش الحرس يولّع على أسئلة عادية."""
    for q in ['كام ليد عندي؟', 'مين شغّال؟', 'حلّل الوضع',
              'أنا مش بسألك على فلوس']:
        assert not agent_brain.is_price_question(q), f'ولّع بالغلط: {q}'


# ══════════════════════════════════════════════════════════════
#  ٥. الذاكرة مابتتلوّثش
# ══════════════════════════════════════════════════════════════
#
# اتقاس على حساب حقيقي (٢٢ سبتمبر ٢٠٢٦): ٢٢ رسالة متراكمة خلّت
# سؤال «عندنا كام ليد؟» يرجّع اقتراح **توزيع** — لأن آخر كلام في
# الذاكرة كان عن التوزيع. بعد المسح: ٤/٤ صح.
#
# حاجتين بيحرسوا ده: نافذة زمنية أوتوماتيك، وزرار مسح بإيد المستخدم.

def test_memory_is_limited_to_a_time_window():
    """من غير الشرط ده الذاكرة بتسحب كلام إمبارح في سؤال النهاردة."""
    import modules.agent_chat as ac
    assert ac._MEMORY_MAX_AGE_HOURS > 0
    src = ac._load_memory.__doc__ or ''
    import inspect
    body = inspect.getsource(ac._load_memory)
    assert ".gte('created_at'" in body or "gte(\n" in body, \
        'الذاكرة رجعت تقرا كل العمر — النافذة الزمنية اتشالت'


def test_clearing_memory_only_touches_your_own(client, fake_supabase):
    """
    ⚠️ لو الفلترة اتشالت، أي حد يقدر يمسح محادثة أي حد — والمسح
    مالوش رجعة. المعرّف لازم ييجي من التوكن، مش من العميل.
    """
    fake_supabase.set_table_default('agent_messages', [])
    r = client.delete('/api/agent/memory', headers=_auth())
    assert r.status_code == 200

    deletes = [c for c in fake_supabase.calls() if c.get('op') == 'delete']
    assert deletes, 'مفيش مسح اتنفّذ أصلاً'
    for d in deletes:
        assert d.get('filters', {}).get('employee_id') == ME,             'المسح مش مقيّد بصاحب الذاكرة: %r' % (d,)


def test_new_chat_button_is_wired():
    """
    الزرار اتحط في ٨ سبتمبر بـdata-h-click ومات صامت. هنا لازم
    يفضل متربوط بـaddEventListener عادي.
    """
    with open('templates/admin.html', encoding='utf-8') as fh:
        assert 'id="agent-new-chat"' in fh.read()
    with open('static/js/app/05-ai-report.js', encoding='utf-8') as fh:
        js = fh.read()
    assert "getElementById('agent-new-chat')" in js
    assert "addEventListener('click'" in js
    assert "'/api/agent/memory'" in js
