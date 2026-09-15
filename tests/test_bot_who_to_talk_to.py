"""
البوت بيكلّم مين، وإمتى يسكت، وإمتى يتابع.

⚠️ اتقاس على الإنتاج (آخر ٧ أيام، ١٤ سبتمبر ٢٠٢٦): البوت كان بيرد
على **كل** رسالة بتوصل رقم الشركة. من ١٩ محادثة، ٩ كانوا مش عملاء
(بيّاعين ليدز وداتا وتأمين وطاقة شمسية، مندوبة مطوّر، دعوات إطلاق)،
وكل واحد أخد ردود طويلة ومتابعتين. وعميل قال «أوعي تبعتلي تاني» أخد
٦ متابعات بعدها.

الاختبارات دي بتحرس القرارات اللي في الكود — مش في البرومبت —
لأن البرومبت اقتراح والموديل ممكن يطلع برّاه.
"""

import importlib
import json
from datetime import datetime

import pytest


@pytest.fixture
def bot(monkeypatch):
    monkeypatch.setenv('BOT_SINGLE', 'yusuf')
    import bot_agents
    importlib.reload(bot_agents)
    yield bot_agents
    monkeypatch.delenv('BOT_SINGLE', raising=False)
    importlib.reload(bot_agents)


def _conv(cd=None, state='active'):
    return [{'id': 'c1', 'whatsapp_number': '971500000001', 'current_bot': 'yusuf',
             'state': state, 'customer_data': cd or {}, 'handed_off_to': None}]


def _spy_llm(monkeypatch, bot, reply_json):
    calls = []

    def fake_gen(prompt, *a, **k):
        calls.append(prompt)
        return reply_json

    monkeypatch.setattr(bot, 'generate_text', fake_gen)
    return calls


def _updates(fake_supabase):
    return [c.get('data') or {} for c in fake_supabase.calls() if c.get('op') == 'update']


# ═══ رقم ليه كلام قديم مع الشركة ═══

def test_new_number_with_prior_chat_is_ignored(bot, fake_supabase, monkeypatch):
    """علاقة قايمة مع موظف — البوت مايدخلش في نصها، ولا يفتح محادثة."""
    fake_supabase.set_table_default('bot_conversations', [])
    llm = _spy_llm(monkeypatch, bot, '{"sender": "customer", "reply": "أهلاً"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001', 'ازيك',
                                      has_prior_chat=True)
    assert res['reply'] == ''
    assert not llm, 'الموديل اتنده على رقم كان المفروض يتساب'
    # ١٥ سبتمبر: بيتسجّل صف «سكت» عشان يظهر في /admin/bot — من غير نص الرسالة.
    ins = [c for c in fake_supabase.calls() if c.get('op') == 'insert']
    assert len(ins) == 1
    assert ins[0]['data']['state'] == 'closed'
    assert ins[0]['data']['customer_data'] == {'_sender': 'prior_chat'}
    assert 'ازيك' not in json.dumps(ins[0]['data'], ensure_ascii=False)


def test_old_conversation_without_gate_is_ignored(bot, fake_supabase, monkeypatch):
    """المحادثات اللي اتعملت قبل الحارس مالهاش `_gate` — بتسكت."""
    fake_supabase.set_table_default('bot_conversations', _conv({}))
    llm = _spy_llm(monkeypatch, bot, '{"sender": "customer", "reply": "أهلاً"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001', 'السلام عليكم',
                                      has_prior_chat=True)
    assert res['reply'] == '' and not llm


def test_gated_conversation_keeps_talking(bot, fake_supabase, monkeypatch):
    """
    ⚠️ المحادثة اللي البوت بدأها **بتفضل مكمّلة** — من غير العلامة،
    الرسالة التانية بتلاقي الأولى في التاريخ فتسكت في وش العميل.
    """
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    fake_supabase.set_table_default('bot_messages', [])
    llm = _spy_llm(monkeypatch, bot,
                   '{"sender": "customer", "collected": {}, "reply": "تحت أمرك، بتدوّر على إيه؟"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001', 'السلام عليكم',
                                      has_prior_chat=True)
    assert llm and res['reply']


def test_unknown_source_keeps_old_behaviour(bot, fake_supabase, monkeypatch):
    """مسار Meta القديم مابيعرفش التاريخ (`None`) — مابنكسرهوش."""
    fake_supabase.set_table_default('bot_conversations', _conv({}))
    fake_supabase.set_table_default('bot_messages', [])
    llm = _spy_llm(monkeypatch, bot,
                   '{"sender": "customer", "collected": {}, "reply": "أهلاً بيك"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001', 'مرحبا')
    assert llm and res['reply']


# ═══ «متبعتليش» ═══

@pytest.mark.parametrize('msg', [
    'أوعي تبعتلي تاني او تعمل معايا فلو اب',
    'مش انا قلتلك متبعتليش تاني',
    'غير مهتم',
    'stop',
])
def test_opt_out_silences_and_closes(bot, fake_supabase, monkeypatch, msg):
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    fake_supabase.set_table_default('bot_messages', [])
    llm = _spy_llm(monkeypatch, bot, '{"sender": "customer", "reply": "بس اسمعني"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001', msg,
                                      has_prior_chat=True)
    assert res['reply'] == '', 'البوت حاول يقنع حد قال متبعتليش'
    assert not llm
    ups = _updates(fake_supabase)
    assert any(u.get('state') == 'closed' and (u.get('customer_data') or {}).get('_optout')
               for u in ups)


def test_not_interested_about_one_option_is_not_opt_out(bot):
    """«مش مهتم بالفيلا دي، عندك شقة؟» جوّاها نفس الكلمة وهو عميل."""
    assert bot._is_opt_out('مش مهتم بالفيلا دي، عندك شقة في دبي مارينا؟') is False


def test_closed_conversation_stays_silent(bot, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations',
                                    _conv({'_gate': 'ok', '_optout': True}, state='closed'))
    llm = _spy_llm(monkeypatch, bot, '{"sender": "customer", "reply": "أهلاً"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001', 'اهلا')
    assert res['reply'] == '' and not llm


# ═══ بيّاعين ومندوبي مطوّرين ورسايل جماعية ═══

@pytest.mark.parametrize('msg', [
    '🔥🚨 HOT BOOKING-READY LEADS AVAILABLE! 💰 AED 50 / LEAD',
    'PREMIUM & EXCLUSIVE DATA. Fresh Dubai *Data* with emails',
    '🚨 SAVE THE DATE 🚨 THE WADI – YAS ISLAND',
    'We provide: ✅ Medical Insurance 215 AED ✅ Car Insurance 640 AED',
])
def test_obvious_vendor_is_silenced_without_the_model(bot, fake_supabase, monkeypatch, msg):
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    fake_supabase.set_table_default('bot_messages', [])
    llm = _spy_llm(monkeypatch, bot, '{"sender": "customer", "reply": "Thanks for sharing"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001', msg,
                                      has_prior_chat=True)
    assert res['reply'] == '' and not llm
    assert any(u.get('state') == 'rejected' for u in _updates(fake_supabase))


@pytest.mark.parametrize('sender', ['vendor', 'developer_sales', 'broadcast', 'personal'])
def test_model_classified_non_customer_gets_no_reply_and_no_lead(
        bot, fake_supabase, monkeypatch, sender):
    """
    ⚠️ القرار **قبل** التحويل وإنشاء الليد: بيّاع كان بيتحوّل لمندوب
    مبيعات كليد جديد.
    """
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    fake_supabase.set_table_default('bot_messages', [])
    _spy_llm(monkeypatch, bot,
             '{"sender": "%s", "handoff": true, "customer_name": "غزل", '
             '"collected": {"name": "غزل", "area": "دبي لاند"}, "reply": "هرفع الموضوع للإدارة"}'
             % sender)
    res = bot.handle_incoming_message(
        fake_supabase, '971500000001',
        'معك غزل من المطور ALFULAITI اذا مهتمين بهيك مشاريع', has_prior_chat=True)
    assert res['reply'] == '' and res['handoff_to'] is None and res['notify'] is None
    assert not [c for c in fake_supabase.calls()
                if c.get('op') == 'insert' and 'phone' in (c.get('data') or {})], \
        'اتعمل ليد لحد مش عميل'


def test_customer_who_forwards_a_project_ad_is_not_rejected_by_keywords(bot):
    """عميل ثبت إنه عميل ممكن يبعت إعلان مشروع ويسأل عليه — ده مش بيّاع."""
    assert bot._looks_like_vendor('بكام الشقة دي في داماك هيلز؟') is False


# ═══ الرد مختصر ═══

def test_long_reply_is_cut_to_two_sentences(bot):
    long = ('وعليكم السلام ورحمة الله وبركاته، منوّر 🙂 أنا يوسف من شركة الصائب العقارية. '
            'إحنا شغالين على مشاريع في دبي وأبوظبي والشارقة وعجمان ورأس الخيمة. '
            'وفي اختيارات تناسب السكن والاستثمار بحسب الميزانية. '
            'ممكن أعرف اسم حضرتك؟')
    out = bot._trim_reply(long)
    assert len(out) <= 320
    # القص ميكانيكي: أول جملتين. **مابيعرفش أنهي جملة حشو** — ده
    # شغل البرومبت (قاعدة «رد على قد السؤال»). السقف هنا ضمان للطول.
    assert 'الميزانية' not in out and 'اسم حضرتك' not in out, 'عدّى جملتين'


def test_leaked_json_is_removed(bot):
    out = bot._trim_reply('To guide you better, buy or rent?\n\n{"collected": {}}')
    assert '{' not in out and 'buy or rent' in out


def test_short_reply_is_untouched(bot):
    assert bot._trim_reply('العفو 🙏') == 'العفو 🙏'


def test_prompt_puts_brevity_and_sender_first(bot):
    p = bot.YUSUF_SYSTEM
    assert 'رد على قد السؤال' in p
    assert '"sender"' in p and 'developer_sales' in p and 'opt_out' in p
    assert 'عمرك' not in p, 'السن رجع للشخصية — البوت كان بيقول «أوائل العشرينات»'
    assert 'ادي قيمة قبل ما تطلب' not in p, 'القاعدة اللي بتخليه يشرح السوق رجعت'


# ═══ رسايل ورا بعض ═══

def test_reply_dropped_when_customer_sent_a_newer_message(bot, fake_supabase, monkeypatch):
    """«ي سي كن» وبعدها «سكن» — الطلب اللي بعدنا هو اللي يرد."""
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    fake_supabase.set_table_default('bot_messages', [
        {'id': 'm1', 'role': 'user', 'content': 'ي سي كن'},
        {'id': 'm2', 'role': 'user', 'content': 'سكن'},
    ])
    _spy_llm(monkeypatch, bot, '{"sender": "customer", "collected": {}, "reply": "تمام"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001', 'ي سي كن',
                                      has_prior_chat=True)
    assert res['reply'] == ''


# ═══ المتابعة: للي دخل وسأل بس ═══

_NOON_DUBAI = datetime(2026, 9, 14, 8, 0)     # ٨ UTC = ١٢ الضهر في دبي
_MIDNIGHT_DUBAI = datetime(2026, 9, 14, 20, 0)


def _fu_conv(cd):
    return [{'id': 'c1', 'whatsapp_number': '971500000001', 'current_bot': 'khaled',
             'customer_data': cd, 'last_message_at': '2020-01-01T00:00:00',
             'state': 'active'}]


@pytest.mark.parametrize('cd,why', [
    ({}, 'محادثة قديمة من غير حارس'),
    ({'_gate': 'ok'}, 'عمره ما اتصنّف عميل'),
    ({'_gate': 'ok', '_sender': 'vendor'}, 'بيّاع'),
    ({'_gate': 'ok', '_sender': 'customer'}, 'قال سلام بس ومسألش'),
    ({'_gate': 'ok', '_sender': 'customer', '_asked': True, '_optout': True}, 'قال متبعتليش'),
])
def test_followup_skips_anyone_who_did_not_ask(bot, fake_supabase, cd, why):
    fake_supabase.set_table_default('bot_conversations', _fu_conv(cd))
    assert bot.run_followups(fake_supabase, now=_NOON_DUBAI) == [], why


def test_followup_goes_to_a_customer_who_asked(bot, fake_supabase):
    fake_supabase.set_table_default('bot_conversations', _fu_conv(
        {'_gate': 'ok', '_sender': 'customer', '_asked': True}))
    out = bot.run_followups(fake_supabase, now=_NOON_DUBAI)
    assert len(out) == 1
    # بعد التحويل المحادثة بترجع لخالد، بس نص المتابعة لازم يبقى يوسف
    assert 'أهلاً بيك تاني' not in out[0]['message']


def test_followup_never_sent_at_night_in_dubai(bot, fake_supabase):
    fake_supabase.set_table_default('bot_conversations', _fu_conv(
        {'_gate': 'ok', '_sender': 'customer', '_asked': True}))
    assert bot.run_followups(fake_supabase, now=_MIDNIGHT_DUBAI) == []


def test_followup_texts_promise_nothing_that_is_not_true(bot):
    for msgs in bot._FOLLOWUP_MESSAGES.values():
        for m in msgs:
            for fake in ('حصرية', 'وحدات جديدة', 'قبل ما تتحجز'):
                assert fake not in m, f'متابعة بتوعد بحاجة مش حقيقية: {m}'


# ═══ موظف رد بإيده من موبايل الشركة ═══

def test_human_reply_closes_existing_conversation(bot, fake_supabase):
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    bot.mark_human_takeover(fake_supabase, '+971500000001')
    ups = _updates(fake_supabase)
    assert ups and ups[-1]['state'] == 'closed'
    assert ups[-1]['customer_data']['_human'] is True


def test_human_reply_on_new_number_creates_closed_conversation(bot, fake_supabase):
    fake_supabase.set_table_default('bot_conversations', [])
    bot.mark_human_takeover(fake_supabase, '971500000001')
    ins = [c['data'] for c in fake_supabase.calls() if c.get('op') == 'insert']
    assert ins and ins[0]['state'] == 'closed' and ins[0]['customer_data']['_human']


def test_bot_silent_after_human_took_over(bot, fake_supabase, monkeypatch):
    fake_supabase.set_table_default(
        'bot_conversations', _conv({'_gate': 'ok', '_human': True}, state='closed'))
    llm = _spy_llm(monkeypatch, bot, '{"sender": "customer", "reply": "أهلاً"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001', 'تمام شكراً',
                                      has_prior_chat=True)
    assert res['reply'] == '' and not llm


def test_gateway_outbound_from_phone_silences_bot(client, fake_supabase, monkeypatch):
    """حتى لو الرقم مش عميل (الخروج بدري) — لازم البوت يتقفل."""
    monkeypatch.setenv('WA_GATEWAY_SECRET', 'sec')
    import bot_agents
    import modules.messaging as m
    seen = []
    monkeypatch.setattr(bot_agents, 'mark_human_takeover', lambda _db, p: seen.append(p))
    monkeypatch.setattr(m, '_wa_is_customer', lambda *_a, **_k: False)
    client.post('/api/wa/gateway/inbound', headers={'X-Gateway-Secret': 'sec'}, json={
        'account_id': 'acc-1', 'chat_jid': '971500000001@s.whatsapp.net',
        'from': '971500000001', 'direction': 'outbound', 'body': 'أهلاً معاك عمرو'})
    assert seen == ['971500000001']


def test_gateway_inbound_does_not_trigger_takeover(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('WA_GATEWAY_SECRET', 'sec')
    import bot_agents
    import modules.messaging as m
    seen = []
    monkeypatch.setattr(bot_agents, 'mark_human_takeover', lambda _db, p: seen.append(p))
    monkeypatch.setattr(m, '_wa_is_customer', lambda *_a, **_k: False)
    monkeypatch.setattr(m, '_wa_bot_enabled', lambda *_a, **_k: False)
    client.post('/api/wa/gateway/inbound', headers={'X-Gateway-Secret': 'sec'}, json={
        'account_id': 'acc-1', 'chat_jid': '971500000001@s.whatsapp.net',
        'from': '971500000001', 'direction': 'inbound', 'body': 'السلام عليكم'})
    assert seen == []


def test_manual_send_from_crm_silences_bot(admin_supabase, client, monkeypatch):
    import bot_agents
    import modules.messaging as m
    seen = []
    monkeypatch.setattr(bot_agents, 'mark_human_takeover', lambda _db, p: seen.append(p))
    monkeypatch.setattr(m.wa_gateway, 'send_message', lambda *a, **k: {'ok': True})
    client.post('/api/wa/send', headers={'Authorization': 'Bearer t'}, json={
        'account_id': 'acc-1', 'to': '971500000001@s.whatsapp.net', 'text': 'معاك عمرو'})
    assert seen == ['971500000001']


def test_failed_manual_send_does_not_silence_bot(admin_supabase, client, monkeypatch):
    import bot_agents
    import modules.messaging as m
    seen = []
    monkeypatch.setattr(bot_agents, 'mark_human_takeover', lambda _db, p: seen.append(p))
    monkeypatch.setattr(m.wa_gateway, 'send_message', lambda *a, **k: {'ok': False})
    client.post('/api/wa/send', headers={'Authorization': 'Bearer t'}, json={
        'account_id': 'acc-1', 'to': '971500000001', 'text': 'معاك عمرو'})
    assert seen == []


# ═══ فحص ١٤ سبتمبر — أعطال اتلقت في المراجعة ═══

def test_issue_is_not_a_complaint(bot):
    assert not bot._is_complaint('any issue with the payment plan?')
    assert bot._is_complaint('this is a scam, I want a refund')


def test_customer_who_mentions_his_job_is_not_a_job_applicant(bot, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    _spy_llm(monkeypatch, bot, '{"sender": "customer", "reply": "أهلاً، ميزانيتك كام؟"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001',
                                      'انا بشتغل في دبي وعايز شقة غرفتين', has_prior_chat=True)
    assert (res.get('notify') or {}).get('type') != 'hr_handoff'
    assert not [u for u in _updates(fake_supabase) if (u.get('customer_data') or {}).get('_hr')]


def test_explicit_job_request_still_goes_to_hr(bot, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    _spy_llm(monkeypatch, bot, '{"sender": "customer", "reply": "x"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001',
                                      'عايز اقدم على وظيفة عندكم', has_prior_chat=True)
    assert (res.get('notify') or {}).get('type') == 'hr_handoff'


def test_reply_dropped_if_human_took_over_while_model_was_thinking(
        bot, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))

    def gen(*_a, **_k):
        # عمرو كتب من الموبايل والموديل لسه بيفكّر
        fake_supabase.set_table_default(
            'bot_conversations', _conv({'_gate': 'ok', '_human': True}, state='closed'))
        return '{"sender": "customer", "reply": "أهلاً بيك"}'
    monkeypatch.setattr(bot, 'generate_text', gen)
    res = bot.handle_incoming_message(fake_supabase, '971500000001', 'السلام عليكم',
                                      has_prior_chat=True)
    assert res['reply'] == ''


def test_unresolved_lid_uses_known_phone(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('WA_GATEWAY_SECRET', 'sec')
    import bot_agents
    seen = []
    monkeypatch.setattr(bot_agents, 'mark_human_takeover', lambda _db, p: seen.append(p))
    fake_supabase.set_table_default('wa_chats', [{'phone': '971500000001'}])
    client.post('/api/wa/gateway/inbound', headers={'X-Gateway-Secret': 'sec'}, json={
        'account_id': 'acc-1', 'chat_jid': '152909845147812@lid',
        'from': '152909845147812', 'direction': 'outbound', 'body': 'معاك عمرو'})
    assert seen == ['971500000001']


def test_gateway_passes_ad_referral_to_bot(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('WA_GATEWAY_SECRET', 'sec')
    monkeypatch.setenv('WA_QUAL_ENABLED', '0')
    import bot_agents
    import modules.messaging as m
    got = {}

    def fake_handle(_db, phone, body, media=None, ad_referral=None, has_prior_chat=None):
        got['ad'] = ad_referral
        return {'reply': ''}
    monkeypatch.setattr(bot_agents, 'handle_incoming_message', fake_handle)
    monkeypatch.setattr(m, '_wa_is_customer', lambda *_a, **_k: False)
    monkeypatch.setattr(m, '_wa_bot_enabled', lambda *_a, **_k: True)
    client.post('/api/wa/gateway/inbound', headers={'X-Gateway-Secret': 'sec'}, json={
        'account_id': 'acc-1', 'chat_jid': '971500000001@s.whatsapp.net',
        'from': '971500000001', 'direction': 'inbound', 'body': 'مهتم',
        'ad_referral': {'headline': 'شقق ياس'}})
    assert got.get('ad') == {'headline': 'شقق ياس'}


# ═══ الرسايل الصوتية ═══

_VOICE = {'type': 'audio', 'media_url': '/media/v.ogg'}


def test_unclear_voice_asks_to_write_without_calling_model(bot, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    fake_supabase.set_table_default('bot_messages', [])
    monkeypatch.setattr(bot, '_transcribe_media',
                        lambda m: {'text': 'بيحرق ساعة عشر بيركب سمان', 'unclear': True})
    llm = _spy_llm(monkeypatch, bot, '{"sender": "customer", "reply": "عرض طويل"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001', '', _VOICE,
                                      has_prior_chat=True)
    assert res['reply'] == bot._VOICE_UNCLEAR_REPLY and not llm


def test_failed_transcription_is_not_silence(bot, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    fake_supabase.set_table_default('bot_messages', [])
    monkeypatch.setattr(bot, '_transcribe_media', lambda m: {'text': '', 'unclear': False})
    res = bot.handle_incoming_message(fake_supabase, '971500000001', '', _VOICE,
                                      has_prior_chat=True)
    assert res['reply'] == bot._VOICE_UNCLEAR_REPLY


def test_unclear_voice_ask_is_not_repeated(bot, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    fake_supabase.set_table_default('bot_messages', [{'content': bot._VOICE_UNCLEAR_REPLY}])
    monkeypatch.setattr(bot, '_transcribe_media', lambda m: {'text': 'x', 'unclear': True})
    res = bot.handle_incoming_message(fake_supabase, '971500000001', '', _VOICE,
                                      has_prior_chat=True)
    assert res['reply'] == ''


def test_clear_voice_goes_to_model(bot, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    monkeypatch.setattr(bot, '_transcribe_media',
                        lambda m: {'text': 'بكام الشقة غرفتين في الريم؟', 'unclear': False})
    llm = _spy_llm(monkeypatch, bot, '{"sender": "customer", "reply": "الميزانية كام؟"}')
    bot.handle_incoming_message(fake_supabase, '971500000001', '', _VOICE, has_prior_chat=True)
    assert llm and 'الريم' in llm[0]


def test_transcription_marks_echo_and_hallucination_unclear(monkeypatch):
    """على الضوضاء والصمت الموديل بيرجّع التلميح نفسه أو «شكرا للمشاهدة»."""
    import types

    import ai_client
    import openai
    monkeypatch.setattr(ai_client, '_openai_key', lambda: 'k')

    def use(text, lp=-0.05):
        resp = types.SimpleNamespace(
            text=text, logprobs=[types.SimpleNamespace(logprob=lp)] * 5)
        tr = types.SimpleNamespace(create=lambda **k: resp)
        monkeypatch.setattr(openai, 'OpenAI', lambda **k: types.SimpleNamespace(
            audio=types.SimpleNamespace(transcriptions=tr)))
        return ai_client.transcribe_audio_detailed(b'a')

    assert use('السلام عليكم بغيت أستفسر عن مشروع ديار الشقق استوديو')['unclear'] is False
    assert use('I need a villa in Dubai Hills for my family.')['unclear'] is False
    assert use('عقارات، شقة، فيلا، تقسيط، دبي هيلز، الريم.')['unclear'] is True
    assert use('اشتركوا في القناة')['unclear'] is True
    assert use('ممم')['unclear'] is True
    assert use('بيحرق ساعة عشر بيركب سمان', lp=-1.3)['unclear'] is True
