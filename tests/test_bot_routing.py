"""Tests for WhatsApp bot routing and exit mechanisms."""

import json

import bot_agents


def _conv(bot='khaled', state='active', customer_data=None):
    if customer_data is None:
        customer_data = {}
    return [{'id': 'conv-1', 'current_bot': bot, 'state': state,
             'customer_data': customer_data, 'whatsapp_number': '201000'}]


def test_menu_keyword_resets_bot(fake_supabase, monkeypatch):
    # Set up a conversation that is handed off and has custom data
    fake_supabase.set_table_default('bot_conversations', _conv('sara', 'handed_off', {'position': 'sales'}))
    fake_supabase.set_table_default('bot_messages', [])

    # When Khaled is run, he will reply with a menu
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"route":"khaled","reply":"أهلاً بك في القائمة"}')

    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'الرجوع للقائمة الرئيسية')

    assert 'القائمة' in res['reply']
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']

    # Assert database state has been reset to active, khaled, and empty customer data
    assert any(
        (c.get('data') or {}).get('current_bot') == 'khaled' and
        (c.get('data') or {}).get('state') == 'active' and
        (c.get('data') or {}).get('customer_data') == {}
        for c in updates
    )


def test_sara_routes_to_khaled_on_out_of_scope(fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv('sara', 'active', {'position': 'sales'}))
    fake_supabase.set_table_default('bot_messages', [])

    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"route":"khaled","reply":"أنا متخصصة في التوظيف فقط، هحولك لخالد"}')

    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'عايز شقة عقار')

    assert 'خالد' in res['reply']
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']

    # Assert bot has been changed to khaled and customer data cleared
    assert any(
        (c.get('data') or {}).get('current_bot') == 'khaled' and
        (c.get('data') or {}).get('customer_data') == {}
        for c in updates
    )


def test_sara_rejection_auto_resets_to_khaled(fake_supabase, monkeypatch):
    # خبرة أقل من سنتين -> بعد اكتمال الخانات، سارة ترفض بلطف وترجّع لخالد (حتمي)
    fake_supabase.set_table_default('bot_conversations', _conv('sara', 'active',
        {'experience_years': '0', 'expected_salary': '5000', '_await': 'availability'}))
    fake_supabase.set_table_default('bot_messages', [])

    monkeypatch.setattr(bot_agents, 'generate_text', lambda *a, **k: '{}')

    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'متاح حالاً')

    assert 'شكراً' in res['reply']
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']

    # Assert bot is reset to khaled and state to active so next message goes to khaled
    assert any(
        (c.get('data') or {}).get('current_bot') == 'khaled' and
        (c.get('data') or {}).get('state') == 'active' and
        (c.get('data') or {}).get('customer_data') == {}
        for c in updates
    )


# ═══════════════════════════════════════════════════════════════
#  جودة برومبت يوسف
# ═══════════════════════════════════════════════════════════════
#  ⚠️ الاختبارات دي بتحرس **نص البرومبت** مش الكود. البرومبت هو
#  اللي بيحدّد شكل الرد اللي بيوصل لعميل حقيقي، وتعديله بسطر
#  واحد ممكن يرجّع مشكلة اتصلّحت.

def _yusuf_prompt():
    import bot_agents
    return bot_agents.YUSUF_SYSTEM


def test_handoff_requires_a_name():
    """
    ⚠️ العميل اللي بيتحوّل من غير اسم بيوصل للمندوب كرقم مجهول،
    والمندوب بيبدأ من الصفر — فالمحادثة كلها راحت على الفاضي.

    اتلاحظ فعلاً: أول تجربة حوّلت من أول رسالة، من غير اسم.
    """
    p = _yusuf_prompt()
    assert 'الاسم' in p and 'إجباري' in p
    assert 'متحوّلش قبل' in p, 'مفيش شرط واضح قبل التحويل'


def test_collected_is_required_on_handoff_too():
    """
    ⚠️ البرومبت القديم كان بيطلب `collected` في حالة «لسه بجمع» بس.
    فلما البوت يحوّل، اللي فهمه من الرسالة **بيضيع** والمندوب بياخد
    نص ملخّص مش خانات يقدر يفلتر عليها.
    """
    p = _yusuf_prompt()
    i = p.index('لما تكمّل')
    assert 'collected' in p[i:i + 400], 'التحويل لسه مش بيرجّع البيانات'
    assert 'في كل رد' in p


def test_handoff_reply_is_not_a_canned_sentence():
    """
    ⚠️ الجملة «تمام يا فندم، جمعت كل التفاصيل» كانت **مكتوبة في
    البرومبت كمثال** — فالموديل بينسخها حرفياً. كل عميل بياخد نفس
    الرد بالحرف، وبيحس إنه بيكلّم آلة.

    وأسوأ: بتقول «جمعت كل التفاصيل» حتى لو مجمعش.
    """
    p = _yusuf_prompt()
    assert 'جمعت كل التفاصيل. هحول حضرتك دلوقتي' not in p, \
        'الرد المحفوظ رجع في البرومبت'
    assert 'اكتبه بنفسك' in p


def test_never_invents_properties():
    """
    ⚠️ بوت بيخترع عقار مش موجود بيوعد عميل بحاجة الشركة مش
    عندها — وده ضرر على السمعة مش على البيانات.
    """
    assert 'متخترعش عقارات' in _yusuf_prompt()
