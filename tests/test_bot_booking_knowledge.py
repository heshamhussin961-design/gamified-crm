"""
تطوير البوت — ١٦ سبتمبر ٢٠٢٦ (من مراجعة أداءه بعد التعديلات):

  ١. حجز ميعاد مع المندوب بدل «زميلي هيكلمك»          (bot_booking.py)
  ٢. معلومات الشركة من الأدمن — واللي مش فيها بيتحوّل  (company_knowledge)
  ٣. متابعة فيها طلب العميل نفسه، في ساعته             (_personal_followup)
  ٤. إعلان بيّاع بصورة مابيتقراش بالموديل قبل ما يسكت
"""
import importlib
from datetime import datetime, timedelta, timezone

import pytest

import bot_booking as B

# الاتنين ١٤ سبتمبر ٢٠٢٦ الساعة ٩ الصبح بتوقيت دبي = ٥ الصبح UTC
MON_9AM_DXB = datetime(2026, 9, 14, 5, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _booking_defaults(monkeypatch):
    monkeypatch.setattr(B, 'get_setting', lambda k, d=None: d)


@pytest.fixture
def bot(monkeypatch):
    monkeypatch.setenv('BOT_SINGLE', 'yusuf')
    import bot_agents
    importlib.reload(bot_agents)
    yield bot_agents
    monkeypatch.delenv('BOT_SINGLE', raising=False)
    importlib.reload(bot_agents)


def _conv(cd=None, handed=None):
    return [{'id': 'c1', 'whatsapp_number': '971500000001', 'current_bot': 'yusuf',
             'state': 'active', 'customer_data': cd or {}, 'handed_off_to': handed,
             'handed_off_at': None}]


# ═══ ١. الأوقات ═══

def test_slots_respect_lead_time_hours_and_differ_by_day(fake_supabase):
    fake_supabase.set_table_default('appointments', [])
    slots = B.free_slots(fake_supabase, 'agent-1', now=MON_9AM_DXB)
    assert len(slots) == 2
    first = datetime.fromisoformat(slots[0]).astimezone(B.DXB)
    second = datetime.fromisoformat(slots[1]).astimezone(B.DXB)
    assert first.hour == 12 and first.weekday() == 0      # ٩ + ٣ ساعات مهلة
    assert second.date() != first.date() and second.hour == 10


def test_busy_slot_is_skipped(fake_supabase):
    taken = datetime(2026, 9, 14, 8, 0, tzinfo=timezone.utc)   # ١٢ الضهر دبي
    fake_supabase.set_table_default('appointments', [{'starts_at': taken.isoformat()}])
    first = datetime.fromisoformat(B.free_slots(fake_supabase, 'agent-1', now=MON_9AM_DXB)[0])
    assert first.astimezone(B.DXB).hour == 13


def test_sunday_is_not_offered(fake_supabase):
    fake_supabase.set_table_default('appointments', [])
    sat_evening = datetime(2026, 9, 19, 15, 0, tzinfo=timezone.utc)   # السبت ٧ بالليل دبي
    slots = B.free_slots(fake_supabase, 'a', now=sat_evening)
    assert all(datetime.fromisoformat(s).astimezone(B.DXB).weekday() != 6 for s in slots)


@pytest.mark.parametrize('text,idx', [
    ('1', 0), ('١', 0), ('الأول', 0), ('2', 1), ('٢ لو سمحت', 1), ('التاني', 1),
    ('ميعاد 2', 1), ('بكام الشقة؟', None), ('12 مليون', None), ('', None),
    ('1 مليون ونص تقريبا', None), ('الأولى تمام', 0),
])
def test_parse_choice(text, idx):
    assert B.parse_choice(text, ['a', 'b']) == idx


def test_slot_is_shown_in_dubai_time():
    assert B.fmt_slot('2026-09-14T08:00:00+00:00') == 'الاتنين 14/9 الساعة 12:00'


# ═══ ١. الحجز جوّه المحادثة ═══

def test_handoff_reply_offers_two_slots(bot, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok', 'name': 'أحمد'}))
    fake_supabase.set_table_default('appointments', [])
    monkeypatch.setattr(bot, '_pick_available_sales_agent', lambda s: 'agent-1')
    monkeypatch.setattr(bot, '_create_lead_from_bot', lambda *a, **k: None)
    monkeypatch.setattr(bot, 'generate_text', lambda *a, **k: (
        '{"sender": "customer", "handoff": true, "customer_name": "أحمد", '
        '"collected": {"name": "أحمد", "property_type": "شقة"}, "reply": "هوصّلك بزميلي"}'))
    res = bot.handle_incoming_message(fake_supabase, '971500000001', 'عايز شقة', has_prior_chat=True)
    assert res['notify']['type'] == 'sales_handoff'
    assert 'تحب نحدد ميعاد' in res['reply'] and '1)' in res['reply'] and '2)' in res['reply']
    saved = [c['data'].get('customer_data') for c in fake_supabase.calls()
             if c.get('op') == 'update' and c['data'].get('customer_data')]
    assert saved and len(saved[-1]['_offered_slots']) == 2 and saved[-1]['_offer_agent'] == 'agent-1'


def test_customer_choice_books_without_calling_the_model(bot, fake_supabase, monkeypatch):
    slots = ['2026-09-20T08:00:00+00:00', '2026-09-21T06:00:00+00:00']
    fake_supabase.set_table_default('bot_conversations', _conv({
        '_gate': 'ok', '_sender': 'customer', '_offered_slots': slots,
        '_offer_at': datetime.now(timezone.utc).isoformat(), '_offer_agent': 'agent-1'}, handed='agent-1'))
    fake_supabase.set_table_default('appointments', [])
    fake_supabase.set_table_default('leads', [{'id': 'lead-9'}])
    fake_supabase.set_table_default('employees', [{'full_name': 'محمد العدلي'}])
    pushed = []
    import core
    monkeypatch.setattr(core, 'send_push_to_employee', lambda *a, **k: pushed.append(a))
    called = []
    monkeypatch.setattr(bot, 'generate_text', lambda *a, **k: called.append(1) or '{}')

    res = bot.handle_incoming_message(fake_supabase, '971500000001', '2', has_prior_chat=True)

    assert not called
    assert 'تمام ✅' in res['reply'] and 'محمد' in res['reply'] and '21/9' in res['reply']
    ins = [c['data'] for c in fake_supabase.calls() if c.get('op') == 'insert'
           and isinstance(c.get('data'), dict) and 'starts_at' in c['data']]
    assert ins and ins[0]['starts_at'] == slots[1] and ins[0]['employee_id'] == 'agent-1'
    assert ins[0]['lead_id'] == 'lead-9'
    assert pushed and pushed[0][0] == 'agent-1'


def test_stale_offer_is_ignored(bot, fake_supabase, monkeypatch):
    old = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()
    fake_supabase.set_table_default('bot_conversations', _conv({
        '_gate': 'ok', '_sender': 'customer', '_offered_slots': ['x', 'y'], '_offer_at': old}))
    monkeypatch.setattr(bot, 'generate_text', lambda *a, **k: '{"sender": "customer", "reply": "تمام"}')
    res = bot.handle_incoming_message(fake_supabase, '971500000001', '1', has_prior_chat=True)
    assert 'ميعاد' not in res['reply']


def test_reminder_text_names_agent_and_time():
    t = B.reminder_text({'starts_at': '2026-09-14T08:00:00+00:00'}, 'محمد')
    assert 'محمد' in t and '12:00' in t


# ═══ ٢. معلومات الشركة ═══

def test_company_knowledge_is_injected_for_yusuf(bot, fake_supabase, monkeypatch):
    import core
    monkeypatch.setattr(core, 'get_setting',
                        lambda k, d=None: 'عندنا مشاريع في اسطنبول مع مطور X' if k == 'bot_company_knowledge' else d)
    ctx = bot._bot_context(fake_supabase, 'yusuf', 'مرحبا', {})
    assert 'معلومات الشركة' in ctx and 'اسطنبول' in ctx


def test_no_knowledge_means_no_block(bot, fake_supabase, monkeypatch):
    import core
    monkeypatch.setattr(core, 'get_setting', lambda k, d=None: d)
    assert 'معلومات الشركة' not in bot._bot_context(fake_supabase, 'yusuf', 'مرحبا', {})


def test_prompt_says_unknown_company_questions_go_to_a_human(bot):
    p = bot.YUSUF_SYSTEM
    assert 'معلومات الشركة' in p and 'ماتخمّنش' in p and 'من غير تحويل' in p


# ═══ ٣. المتابعة ═══

def test_followup_mentions_what_customer_asked(bot):
    m = bot._personal_followup({'name': 'أحمد علي', 'property_type': 'شقة', 'area': 'الريم'}, 0)
    assert m == 'أهلاً يا أحمد 👋 لسه بتدوّر على شقة في الريم؟'
    assert bot._personal_followup({}, 0) is None


def _fu_conv(cd, idle_h):
    last = (datetime(2026, 9, 14, 8, 0) - timedelta(hours=idle_h)).isoformat()
    return [{'id': 'c1', 'whatsapp_number': '971500000001', 'current_bot': 'yusuf', 'state': 'active',
             'last_message_at': last,
             'customer_data': dict({'_gate': 'ok', '_sender': 'customer', '_asked': True}, **cd)}]


def test_followup_waits_for_customer_reply_hour(bot, fake_supabase):
    # ١٢ الضهر دبي، والعميل بيرد الساعة ٨ بالليل، وساكت من ٢٥ ساعة → نستنى
    fake_supabase.set_table_default('bot_conversations', _fu_conv({'_reply_hour': 20}, 25))
    assert bot.run_followups(fake_supabase, now=datetime(2026, 9, 14, 8, 0)) == []


def test_followup_goes_anyway_after_48h(bot, fake_supabase):
    fake_supabase.set_table_default('bot_conversations', _fu_conv(
        {'_reply_hour': 20, 'property_type': 'فيلا'}, 50))
    out = bot.run_followups(fake_supabase, now=datetime(2026, 9, 14, 8, 0))
    assert out and 'فيلا' in out[0]['message']


def test_no_followup_when_a_booking_is_ahead(bot, fake_supabase):
    ahead = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    fake_supabase.set_table_default('bot_conversations', _fu_conv({'_booked_at': ahead}, 30))
    assert bot.run_followups(fake_supabase, now=datetime(2026, 9, 14, 8, 0)) == []


# ═══ ٤. إعلان بيّاع بصورة ═══

def test_vendor_caption_is_silenced_before_reading_the_image(bot, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv({'_gate': 'ok'}))
    read = []
    monkeypatch.setattr(bot, '_read_attachment', lambda *a, **k: read.append(1) or 'x')
    res = bot.handle_incoming_message(
        fake_supabase, '971500000001', 'HOT LEADS AVAILABLE — AED 50 per lead',
        {'type': 'image', 'media_url': '/media/a.jpg'}, has_prior_chat=True)
    assert res['reply'] == '' and not read


def test_handoff_never_goes_to_an_e2e_test_account(bot, fake_supabase):
    fake_supabase.set_table_default('employees', [
        {'id': 'e2e', 'email': 'e2e-agent@al-saeb-crm.online'},
        {'id': 'real', 'email': 'mohamed@al-saeb-crm.online'}])
    assert {bot._pick_available_sales_agent(fake_supabase) for _ in range(30)} == {'real'}
