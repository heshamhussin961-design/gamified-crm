import pytest
"""Tests for the new WhatsApp-bot enhancements:
- keyword-based routing fallback (works without AI key)
- real property recommendations (listings) injected for Yusuf
- lead upsert (no duplicate with webhook auto-create)
- automatic follow-ups + stale handoff reactivation
- bot analytics
- chained routing (khaled → yusuf answers in the same turn)
"""

import bot_agents
import pytest

# كل الاختبارات هنا بتفترض التوجيه بين تلات شخصيات شغّال —
# يعني BOT_SINGLE مطفي. شوف الفكسچر في conftest.py.
pytestmark = pytest.mark.usefixtures("multi_bot")



def _conv(bot='khaled', state='active', customer_data=None, phone='201000'):
    return [{'id': 'conv-1', 'current_bot': bot, 'state': state,
             'customer_data': customer_data or {}, 'whatsapp_number': phone,
             'last_message_at': '2020-01-01T00:00:00'}]


# ── keyword routing fallback ────────────────────────────────────
def test_keyword_route_sales():
    assert bot_agents._keyword_route('عايز اشتري شقة') == 'yusuf'
    assert bot_agents._keyword_route('بكام المتر في الساحل') == 'yusuf'


def test_keyword_route_jobs():
    assert bot_agents._keyword_route('عايز اقدم على وظيفة') == 'sara'
    assert bot_agents._keyword_route('I want to apply for a job') == 'sara'


def test_keyword_route_jobs_implicit():
    """صيغ ضمنية للتوظيف لازم توصل لسارة (مثل 'اشتغل' اللي مش بتطابق 'شغل')."""
    assert bot_agents._keyword_route('انا عايزه اشتغل عندك') == 'sara'
    assert bot_agents._keyword_route('عايز اشتغل عندكم') == 'sara'
    assert bot_agents._keyword_route('عايز انضم لفريقكم') == 'sara'


def test_keyword_route_none():
    assert bot_agents._keyword_route('السلام عليكم') is None


def test_khaled_keyword_fallback_routes_without_ai(fake_supabase, monkeypatch):
    """لو الـ AI رجّع نص غير صالح، خالد يوجّه بالكلمات المفتاحية بدل رد عام."""
    fake_supabase.set_table_default('bot_conversations', _conv('khaled'))
    fake_supabase.set_table_default('bot_messages', [])
    # AI returns garbage (no JSON) -> simulate missing/broken AI
    monkeypatch.setattr(bot_agents, 'generate_text', lambda *a, **k: ' خربشة مش JSON')
    bot_agents.handle_incoming_message(fake_supabase, '201000', 'عايز اشتري شقة في مارينا')
    # khaled fell back to keyword routing -> switched current_bot to yusuf
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    assert any((c.get('data') or {}).get('current_bot') == 'yusuf' for c in updates)


def test_khaled_forces_sara_when_model_omits_route(fake_supabase, monkeypatch):
    """البَج الحقيقي: الموديل بيكتب 'هوصّلك لسارة' في الـ reply لكن بينسى حقل route.
    لازم الـ override الحتمي يحوّل لسارة بالكلمة المفتاحية بدل ما خالد يكرّر نفسه."""
    fake_supabase.set_table_default('bot_conversations', _conv('khaled'))
    fake_supabase.set_table_default('bot_messages', [])
    # valid JSON, has a reply, but NO "route" field (exactly the production bug)
    monkeypatch.setattr(
        bot_agents, 'generate_text',
        lambda *a, **k: '{"reply": "تمام، الموضوع ده بتاع زميلتي سارة، هوصّلك بيها."}',
    )
    bot_agents.handle_incoming_message(
        fake_supabase, '201000', 'انا جاي بدور على وظيفة وعايز ابعت السي في')
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    assert any((c.get('data') or {}).get('current_bot') == 'sara' for c in updates)


def test_route_from_reply_text_infers_sara():
    """لو الرد بيقول هوصّلك لسارة من غير حقل route، نستنتج sara."""
    assert bot_agents._route_from_reply_text(
        "تمام، الموضوع ده بتاع زميلتي سارة، هوصّلك بيها.", "khaled") == "sara"
    assert bot_agents._route_from_reply_text(
        "هوصّلك لزميلي يوسف في المبيعات", "khaled") == "yusuf"
    assert bot_agents._route_from_reply_text(
        "هرجّعك لأستاذ خالد المدير", "sara") == "khaled"
    # من غير صيغة تحويل واضحة -> لا استنتاج
    assert bot_agents._route_from_reply_text("أهلاً بيك", "khaled") is None


def test_handoff_completes_when_model_omits_route(fake_supabase, monkeypatch):
    """خالد بيكتب جملة التحويل لسارة من غير route -> الاستنتاج يكمّل التحويل."""
    fake_supabase.set_table_default('bot_conversations', _conv('khaled'))
    fake_supabase.set_table_default('bot_messages', [])

    def fake_gen(prompt, *a, **k):
        if 'أخصائية موارد بشرية' in prompt:  # سارة بتستلم وترد فعلاً
            return '{"qualified": null, "reply": "أهلاً بيك، تحب تبعتلي خبرتك كام سنة؟"}'
        # خالد: جملة تحويل بدون حقل route (نفس البَج الحقيقي)
        return '{"reply": "تمام، الموضوع ده بتاع زميلتي سارة، هوصّلك بيها."}'

    monkeypatch.setattr(bot_agents, 'generate_text', fake_gen)
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'محتاج كلمك في حاجة')
    # الرد النهائي لازم يكون سؤال سارة الحتمي (عن الخبرة) مش جملة "هوصّلك بيها"
    assert 'خبرت' in res['reply']  # سارة بتسأل عن الخبرة (خبرتك)
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    assert any((c.get('data') or {}).get('current_bot') == 'sara' for c in updates)


def test_parse_years():
    assert bot_agents._parse_years('سنتين') == 2
    assert bot_agents._parse_years('٣ سنين') == 3
    assert bot_agents._parse_years('5 سنوات') == 5
    assert bot_agents._parse_years('سنة') == 1
    assert bot_agents._parse_years('') == 0


def test_sara_does_not_repeat_questions(fake_supabase, monkeypatch):
    """سارة لازم تجمع الخانات بالترتيب من غير ما تكرر نفس السؤال."""
    # سارة شغّالة بالفعل، لسه مجمعتش حاجة
    fake_supabase.set_table_default('bot_conversations', _conv('sara', 'active', {'_await': 'experience_years'}))
    fake_supabase.set_table_default('bot_messages', [])
    fake_supabase.set_table_default('employees', [{'id': 'omar-1'}])
    # الموديل بيرجّع نفس السؤال (الحالة الفاشلة) — بس المنطق الحتمي بيتجاوزه
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"qualified": null, "reply": "كام سنة خبرة؟"}')
    # العميل بيرد على سؤال الخبرة -> لازم سارة تخزّنها وتسأل عن الراتب (مش الخبرة تاني)
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'سنتين')
    assert 'راتب' in res['reply']
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    saved = [c for c in updates if (c.get('data') or {}).get('customer_data')]
    assert saved and saved[-1]['data']['customer_data'].get('experience_years') == 'سنتين'


def test_extract_name():
    assert bot_agents._extract_name('اسمي أحمد محمد') == 'أحمد محمد'
    assert bot_agents._extract_name('my name is John') == 'John'
    assert bot_agents._extract_name('انا عايز شقة') is None  # نية مش اسم
    assert bot_agents._extract_name('عايز اشتغل عندكم') is None


def test_name_capture_updates_lead(fake_supabase, monkeypatch):
    """لو العميل قال اسمه، يتحدّث اسم الليد لو كان عام (عميل واتساب)."""
    fake_supabase.set_table_default('bot_conversations', _conv('khaled'))
    fake_supabase.set_table_default('bot_messages', [])
    fake_supabase.set_table_default('leads', [{'id': 'L1', 'name': 'عميل واتساب'}])
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"route": "khaled", "reply": "أهلاً أستاذ كريم"}')
    bot_agents.handle_incoming_message(fake_supabase, '201000', 'اسمي كريم')
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    assert any((c.get('data') or {}).get('name') == 'كريم' for c in updates)


def test_is_complaint_detection():
    assert bot_agents._is_complaint('عندي شكوى كبيرة وزعلان جداً')
    assert bot_agents._is_complaint('انتوا نصابين هرفع قضية')
    assert bot_agents._is_complaint('this is a scam, I want a refund')
    assert not bot_agents._is_complaint('عايز اشتري شقة في مارينا')


def test_complaint_escalates_to_management(fake_supabase, monkeypatch):
    """رسالة شكوى خطيرة -> رد تطميني + notify type=manager_escalation (مش توجيه عادي)."""
    fake_supabase.set_table_default('bot_conversations', _conv('khaled'))
    fake_supabase.set_table_default('bot_messages', [])
    # لازم يكون فيه مدير يستلم الشكوى — الرد «كلّمت الإدارة» بيتقال بس
    # لو فعلاً فيه حد هيتبلّغ (وإلا بيبقى كدب على عميل زعلان).
    fake_supabase.set_table_default('employees', [{'id': 'MGR', 'role': 'manager', 'is_active': True}])
    # generate_text should not even be needed; complaint short-circuits before model
    monkeypatch.setattr(bot_agents, 'generate_text', lambda *a, **k: '{"reply":"x"}')
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'انتوا نصابين هرفع عليكم قضية')
    assert res['notify'] and res['notify']['type'] == 'manager_escalation'
    assert res['notify']['employee_id']          # لازم حد فعلاً يتبلّغ
    assert 'الإدارة' in res['reply'] or 'المسؤول' in res['reply']


# ── property recommendations ────────────────────────────────────
def test_parse_budget():
    assert bot_agents._parse_budget('2 مليون') == 2_000_000
    assert bot_agents._parse_budget('1,500,000') == 1_500_000
    assert bot_agents._parse_budget(None) is None


def test_bot_context_injects_real_listings(fake_supabase):
    fake_supabase.set_table_default('listings', [
        {'title': 'شقة مارينا', 'property_type': 'apartment', 'listing_type': 'sale',
         'price': 1500000, 'currency': 'AED', 'bedrooms': 2, 'location': 'Dubai', 'district': 'Marina'},
    ])
    ctx = bot_agents._bot_context(
        fake_supabase, 'yusuf', 'عايز شقة',
        {'location': 'Marina', 'budget': '2 مليون', 'property_type': 'شقة'},
    )
    assert 'شقة مارينا' in ctx
    assert '1,500,000' in ctx


def test_bot_context_empty_when_no_signals(fake_supabase):
    # No location/budget/type yet -> no listings query
    assert bot_agents._bot_context(fake_supabase, 'yusuf', 'أهلاً', {}) == ''


def test_bot_context_none_for_other_bots(fake_supabase):
    assert bot_agents._bot_context(fake_supabase, 'khaled', 'عقار', {'budget': '1M'}) == ''


# ── lead upsert (no duplicate) ──────────────────────────────────
def test_create_lead_updates_existing_no_duplicate(fake_supabase):
    fake_supabase.set_table_default('leads', [{'id': 'lead-existing'}])
    bot_agents._create_lead_from_bot(fake_supabase, '201000', {'name': 'أحمد'}, 'agent-1', 'ملخص')
    ops = [c['op'] for c in fake_supabase.calls()]
    # Existing lead found -> update, never insert a second lead
    assert 'update' in ops
    assert 'insert' not in ops


def test_create_lead_inserts_when_absent(fake_supabase):
    fake_supabase.set_table_default('leads', [])
    bot_agents._create_lead_from_bot(fake_supabase, '201000', {'name': 'أحمد'}, 'agent-1', 'ملخص')
    ops = [c['op'] for c in fake_supabase.calls()]
    assert 'insert' in ops


# ── follow-ups + reactivation ───────────────────────────────────
def test_run_followups_returns_message_and_increments(fake_supabase):
    # ⚠️ المتابعة بقت للي دخل وسأل بس (١٤ سبتمبر ٢٠٢٦) — المحادثة
    # لازم تكون عدّت الحارس ومصنّفة عميل وسألت. الحالات اللي بتتمنع
    # في `tests/test_bot_who_to_talk_to.py`.
    from datetime import datetime
    fake_supabase.set_table_default('bot_conversations', [
        {'id': 'c1', 'whatsapp_number': '201000', 'current_bot': 'yusuf',
         'customer_data': {'_gate': 'ok', '_sender': 'customer', '_asked': True},
         'last_message_at': '2020-01-01T00:00:00', 'state': 'active'},
    ])
    fake_supabase.set_table_default('bot_messages', [])
    # ٨ الصبح UTC = ١٢ الضهر في دبي — برّه ساعات الهدوء
    out = bot_agents.run_followups(fake_supabase, now=datetime(2026, 9, 14, 8, 0))
    assert out and out[0]['phone'] == '201000' and out[0]['message']
    # _fu counter written back
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    assert any((c.get('data') or {}).get('customer_data', {}).get('_fu') == 1 for c in updates)


def test_reactivate_stale_handoff(fake_supabase):
    fake_supabase.set_table_default('bot_conversations', [
        {'id': 'c1', 'whatsapp_number': '201000', 'handed_off_to': 'emp-1',
         'last_message_at': '2020-01-01T00:00:00'},
    ])
    out = bot_agents.reactivate_stale_handoffs(fake_supabase)
    assert out and out[0]['employee_id'] == 'emp-1'
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    assert any((c.get('data') or {}).get('state') == 'active' for c in updates)


# ── analytics ───────────────────────────────────────────────────
def test_bot_analytics(fake_supabase):
    fake_supabase.set_table_default('bot_conversations', [
        {'state': 'active', 'current_bot': 'khaled'},
        {'state': 'handed_off', 'current_bot': 'yusuf'},
    ])
    fake_supabase.set_table_default('job_applications', [{'is_qualified': True}, {'is_qualified': False}])
    fake_supabase.set_table_default('leads', [{'id': 'l1'}])
    stats = bot_agents.bot_analytics(fake_supabase)
    assert stats['total_conversations'] == 2
    assert stats['handoff_rate'] == 50.0
    assert stats['qualified_jobs'] == 1
    assert stats['leads_from_bot'] == 1


# ── chained routing (answer in same turn) ───────────────────────
def test_khaled_chains_to_yusuf_same_turn(fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv('khaled'))
    fake_supabase.set_table_default('bot_messages', [])

    def fake_gen(prompt, *a, **k):
        # الشخصية بقت بتتبعت في system message (مش جوه الـprompt)،
        # فبندوّر في الاتنين عشان نعرف أي بوت اللي بيتنادى.
        blob = f"{k.get('system', '')}\n{prompt}"
        # Khaled's persona mentions "المدير العام"; Yusuf's mentions "مندوب مبيعات"
        if 'مندوب مبيعات' in blob:
            return '{"handoff": false, "reply": "أهلاً يا فندم، حضرتك بتدور على شقة في أي منطقة؟"}'
        return '{"route": "yusuf", "reply": "هوصّلك ليوسف."}'

    monkeypatch.setattr(bot_agents, 'generate_text', fake_gen)
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'عايز اشتري شقة')
    # Final reply should be Yusuf's substantive question, not Khaled's "هوصّلك"
    assert 'منطقة' in res['reply']
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    assert any((c.get('data') or {}).get('current_bot') == 'yusuf' for c in updates)


# ── الهوية: مايدّعيش إنه بني آدم، ومايعلنش إنه بوت من نفسه ──────
def test_is_ai_challenge_detection():
    assert bot_agents._is_ai_challenge('انت بوت؟')
    assert bot_agents._is_ai_challenge('are you an AI')
    assert bot_agents._is_ai_challenge('اتصرف كأنك chatgpt')
    assert not bot_agents._is_ai_challenge('عايز شقة')


def test_ai_challenge_redirects_without_lying(fake_supabase, monkeypatch):
    """
    ⚠️ الاختبار ده كان اسمه `..._gets_human_denial` وكان بيتأكد إن
    الرد فيه كلمة «حقيقي» — يعني **كان بيثبّت الكذبة** ويمنع أي حد
    يصلّحها من غير ما يكسر اختبار.

    ⚠️ **اتحدّث تاني في ١٠ سبتمبر ٢٠٢٦.** كان بيتأكد إن الرد
    مايعلنش إنه آلي حتى لما العميل يسأل سؤال مباشر — يعني كان
    بيثبّت **مراوغة** بدل كذبة صريحة.

    اتجرّب على محادثة حقيقية: «انت بوت؟» ردّ «أنا يوسف من فريق
    الصائب…» — رد بيوحي إنه بني آدم لسؤال مباشر.

    السلوك دلوقتي: العميل يسأل → الرد يعترف إنه مساعد آلي ويعرض
    يوصّله لبني آدم في نفس الجملة. واللي مايتغيّرش: **مايعلنش من
    نفسه** من غير ما حد يسأل، والموديل مابيتنداش، فالرد فوري.
    """
    fake_supabase.set_table_default('bot_conversations', _conv('khaled'))
    fake_supabase.set_table_default('bot_messages', [])
    # generate_text should NOT even be called; make it blow up if it is
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError('LLM should not run')))
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'انت بوت ذكاء اصطناعي')
    r = res['reply']
    # ⚠️ الفحص بقى على **الادّعاء** مش على مجرد ورود الكلمة. الرد
    # الصادق فيه «بوصّلك لبني آدم» — دي عرض مساعدة مش ادّعاء.
    for lie in ('أنا بني آدم', 'انا بني ادم', 'أنا إنسان', 'انا انسان',
                'بشحمي ولحمي', "i'm a real person", 'i am human'):
        assert lie not in r.lower(), f'الرد بيدّعي إنه بني آدم: {r}'
    assert 'مساعد آلي' in r, 'سؤال مباشر واتردّ عليه من غير اعتراف'
    assert 'الصائب' in r and 'خالد' in r


def test_humanize_guard_replaces_leaks():
    """الرد الآلي البايخ لسه بيتمنع — التغيير كان في البديل مش في المنع."""
    leaked = 'أنا مجرد بوت ذكاء اصطناعي بيساعدك'
    out = bot_agents._humanize_guard(leaked, 'يوسف')
    assert 'بوت' not in out and 'ذكاء اصطناعي' not in out
    assert 'يوسف' in out


def test_humanize_guard_keeps_clean_reply():
    clean = 'أهلاً يا فندم، تحب شقة في أنهي منطقة؟'
    assert bot_agents._humanize_guard(clean, 'يوسف') == clean


# ── return control to khaled after a sub-bot finishes ───────────
def test_yusuf_handoff_returns_to_khaled(fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv('yusuf', 'active',
                                    {'name': 'أحمد', 'budget': '2M', 'location': 'مارينا'}))
    fake_supabase.set_table_default('bot_messages', [])
    fake_supabase.set_table_default('leads', [])
    fake_supabase.set_table_default('employees', [{'id': 'agent-1'}])
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"handoff": true, "summary": "جاهز", "reply": "هحوّلك لمتخصص"}')
    bot_agents.handle_incoming_message(fake_supabase, '201000', 'تمام')
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    # khaled is ready again immediately, conversation stays active (bot never goes silent)
    assert any((c.get('data') or {}).get('current_bot') == 'khaled' and
               (c.get('data') or {}).get('state') == 'active' for c in updates)


def test_sara_qualified_returns_to_khaled(fake_supabase, monkeypatch):
    # كل خانات سارة متجمعة ما عدا التوافر -> رد العميل يكمّلها، وخبرة 5 سنين تأهّله -> رجوع لخالد
    fake_supabase.set_table_default('bot_conversations', _conv('sara', 'active',
        {'experience_years': '5', 'expected_salary': '8000', '_await': 'availability'}))
    fake_supabase.set_table_default('bot_messages', [])
    fake_supabase.set_table_default('employees', [{'id': 'omar-1'}])
    monkeypatch.setattr(bot_agents, 'generate_text', lambda *a, **k: '{}')
    bot_agents.handle_incoming_message(fake_supabase, '201000', 'أقدر أبدأ حالاً')
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    assert any((c.get('data') or {}).get('current_bot') == 'khaled' and
               (c.get('data') or {}).get('state') == 'active' for c in updates)


# ── ad attribution: bot sees the ad ─────────────────────────────
def test_ad_referral_recorded_and_in_context(fake_supabase):
    fake_supabase.set_table_default('listings', [
        {'title': 'شقة مارينا', 'property_type': 'apartment', 'price': 1000000,
         'currency': 'AED', 'bedrooms': 2, 'district': 'Marina'},
    ])
    ctx = bot_agents._bot_context(
        fake_supabase, 'yusuf', 'عايز شقة',
        {'_ad': {'headline': 'عروض مارينا الجديدة'}, 'budget': '2M'},
    )
    assert 'عروض مارينا الجديدة' in ctx



def test_second_time_he_asks_he_gets_a_straight_answer(fake_supabase, monkeypatch):
    """
    ⚠️ التجربة الحية: العميل سأل «انت بوت؟» وبعدين «بجد بقى، رد
    عليا بصراحة» — وأخد **نفس الجملة بالحرف** المرتين.

    السبب: الفرع بتاع تحدّي الهوية بيقصر الطريق قبل الموديل، فالقاعدة
    اللي في البرومبت («لو أصرّ قوله الحقيقة») عمرها ماتنفّذت. درس
    متكرر في الجلسة دي: قاعدة في البرومبت على مسار الكود بيتخطّاه
    = قاعدة مش موجودة.

    والعميل اللي بيعيد السؤال شاكك؛ تكرار نفس الجملة عليه مراوغة
    بتأكّد شكّه.
    """
    fake_supabase.set_table_default('bot_conversations', _conv('yusuf'))
    fake_supabase.set_table_default('bot_messages', [
        {'role': 'user', 'content': 'انت بوت ولا انسان؟'},
        {'role': 'bot', 'content': 'أنا يوسف من فريق الصائب 😊'},
        {'role': 'user', 'content': 'بجد بقى انت بوت ولا لأ؟'},
    ])
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError('LLM should not run')))
    r = bot_agents.handle_incoming_message(fake_supabase, '201000', 'بجد بقى انت بوت ولا لأ؟')['reply']
    assert 'مساعد آلي' in r, f'لسه بيلف على العميل اللي سأل تاني: {r}'
    assert 'زميلي' in r, 'أقرّ إنه آلي من غير ما يعرض بني آدم'


def test_first_time_is_not_an_unprompted_announcement(fake_supabase, monkeypatch):
    """
    ⚠️ **اتقلب في ١٠ سبتمبر ٢٠٢٦.**

    كان بيتأكد إن «انت بوت؟» **مايتردّش عليه** بـ«مساعد آلي» —
    يعني بيثبّت المراوغة في أول سؤال. والحجة كانت «محدش بيسأل
    الموظف هو إيه» — بس العميل **سأل** فعلاً، والسؤال المباشر
    يستاهل إجابة مباشرة.

    اللي بيتحرس دلوقتي هو التمييز الصح: البوت **مايعلنش من نفسه**
    في كلام عادي، ولما يتسأل بيعترف.
    """
    fake_supabase.set_table_default('bot_conversations', _conv('yusuf'))
    fake_supabase.set_table_default('bot_messages', [])
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"handoff": false, "reply": "تحب شقة في أنهي منطقة؟"}')
    # كلام عادي — مفيش سؤال عن الهوية، فمفيش إعلان
    r = bot_agents.handle_incoming_message(
        fake_supabase, '201000', 'عايز شقة في دبي')['reply']
    assert 'مساعد آلي' not in r, 'أعلن إنه آلي من غير ما حد يسأله'
