"""Tests for WhatsApp bot routing and exit mechanisms."""

import json

import bot_agents
import pytest

# كل الاختبارات هنا بتفترض التوجيه بين تلات شخصيات شغّال —
# يعني BOT_SINGLE مطفي. شوف الفكسچر في conftest.py.
pytestmark = pytest.mark.usefixtures("multi_bot")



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
    # الشرط اتنقل لصيغة إيجابية («حوّل بمجرد ما يبقى معاك الاسم...»)
    # بدل النفي القديم («متحوّلش قبل...») — المعنى واحد: الاسم شرط
    # للتحويل. بنتأكد من العلاقة مش من صياغة بعينها.
    assert 'حوّل بمجرّد ما يبقى معاك الاسم' in p, 'مفيش شرط واضح قبل التحويل'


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


# ═══════════════════════════════════════════════════════════════
#  الاسم لازم يوصل للّيد
# ═══════════════════════════════════════════════════════════════

def test_name_is_captured_before_the_lead_is_created():
    """
    ⚠️ ده كان غلط ترتيب مش غلط منطق: التقاط الاسم كان **بعد**
    `_create_lead_from_bot` بمية سطر. يعني الليد بيتعمل باسم عام
    («عميل واتساب»)، والاسم يلحقه بعد كده.

    المندوب اللي بيفتح الإشعار في اللحظة دي بيلاقي رقم مجهول —
    وده بالظبط اللي البرومبت الجديد كان بيحاول يمنعه.
    """
    # ⚠️ الفحص على **الكود** مش على التعليقات: التعليق اللي بيشرح
    # الإصلاح بيذكر اسم الدالة، وأول نسخة من الاختصار ده وقعت على
    # تعليقي أنا مش على سطر تنفيذي. (نفس الغلطة حصلت قبل كده في
    # `test_compose_pins_service_urls`.)
    import inspect
    src = '\n'.join(ln for ln in
                    inspect.getsource(bot_agents.handle_incoming_message).splitlines()
                    if not ln.lstrip().startswith('#'))
    assert src.index('_extract_name(message_text)') < src.index('_create_lead_from_bot'), \
        'التقاط الاسم رجع بعد إنشاء الليد'


def test_name_is_read_from_collected_too():
    """
    الموديل بيحط الاسم في أي مكان من تلاتة: `customer_name`، أو
    جوه `collected`، أو في نص الرسالة. الاعتماد على واحد بس معناه
    إن الاسم بيضيع كل ما الموديل يختار مكان تاني — وهو بيختار.
    """
    import inspect
    src = inspect.getsource(bot_agents.handle_incoming_message)
    i = src.index('_extract_name(message_text)')
    window = src[max(0, i - 500):i]
    assert "_coll.get('name')" in window, 'مش بيقرا الاسم من collected'
    assert "result.get('customer_name')" in window


def test_area_reaches_the_location_column():
    """
    ⚠️ البوت بيسمّيها `area` والجدول بيسمّيها `preferred_location`.
    من غير الوصلة دي، المنطقة اللي العميل قالها بتفضل في الملاحظات
    كنص محدش يقدر يفلتر عليه — والفلترة بالمنطقة هي أول حاجة
    المندوب بيعملها.
    """
    import inspect
    src = inspect.getsource(bot_agents._create_lead_from_bot)
    i = src.index('preferred_location')
    assert "'area'" in src[max(0, i - 200):i + 200], 'اسم البوت للمنطقة مش متقبول'


def test_handoff_example_carries_the_name_field():
    """
    الموديل بينسخ شكل المثال. لو `customer_name` مش في مثال
    التحويل، الموديل مش بيرجّعه — ده اللي حصل فعلاً في التجربة:
    الاسم ظهر في الملخّص النصّي بس، والملخّص مابيتحطّش في خانة.
    """
    p = _yusuf_prompt()
    i = p.index('لما تكمّل')
    assert 'customer_name' in p[i:i + 500], 'مثال التحويل من غير حقل الاسم'


# ═══════════════════════════════════════════════════════════════
#  البوت مايدّعيش إنه بني آدم
# ═══════════════════════════════════════════════════════════════
#  ⚠️ ده كان مثبّت من تلات أماكن مع بعض: البرومبت المشترك،
#  `_human_denial`، و`_humanize_guard` اللي كان **بيمسح رد صادق**
#  ويحط النفي مكانه. تجربة حية رجّعت نفس الجملة ٣ من ٣.
#
#  السبب اللي خلّى ده يتغيّر عملي مش أخلاقي بس: العميل اللي يكتشف
#  بعدين إنه اتقاله «بشحمي ولحمي» — ودايماً بيكتشف — اللي بيوصله
#  «الشركة دي كدبت عليّا»، مش «آه ده بوت».

_LIES = ('بشحمي ولحمي', 'موظف حقيقي', 'إنسان حقيقي', 'انسان حقيقي',
         'بني آدم', 'a real person')


def test_no_hardcoded_claim_of_being_human():
    """الردود المحفوظة في الكود مالهاش موديل يلوم — دي إحنا."""
    for fn in (bot_agents._human_denial, bot_agents._redirect_reply):
        for lang in ('ar', 'en'):
            r = fn('يوسف', lang)
            for lie in _LIES:
                assert lie not in r, f'{fn.__name__}({lang}) لسه بيدّعي إنه بني آدم: {r}'


def test_guard_no_longer_overwrites_an_honest_reply():
    """
    ⚠️ أخطر واحدة فيهم: `_humanize_guard` كانت بتاخد أي رد فيه
    اعتراف **وتمسحه**. يعني حتى لو الموديل رد بصدق، الكود بيلحقه.
    """
    out = bot_agents._humanize_guard('أنا نموذج ذكاء اصطناعي', 'يوسف')
    for lie in _LIES:
        assert lie not in out, f'الحارس لسه بيحط كذبة مكان الرد: {out}'
    assert 'الصائب' in out, 'الرد البديل مش بيرجّع الحوار لشغله'


def test_shared_prompt_does_not_order_the_bot_to_lie():
    """
    البرومبت المشترك كان بيقول حرفياً «إنت إنسان حقيقي» ويدّي مثال
    للنفي. طول ما ده موجود، تصليح الكود لوحده مش كفاية — الموديل
    هيكدب من نفسه.
    """
    g = bot_agents.HUMAN_GUARD
    assert 'إنت إنسان حقيقي بيشتغل' not in g, 'الأمر بالكدب رجع في البرومبت'
    assert 'ممنوع تقول إنك إنسان حقيقي' in g


def test_company_name_is_spelled_correctly():
    """«الصائب» مش «الساعب» — الاسم بيوصل للعميل في كل رد."""
    assert 'الساعب' not in bot_agents.HUMAN_GUARD
    assert 'الساعب' not in bot_agents._redirect_reply('يوسف')


def test_price_question_gets_acknowledged():
    """
    ⚠️ التجربة الحية: العميل سأل «بكام الشقق؟» والبوت سأله عن اسمه
    ومنطقته من غير ما يعلّق على السؤال خالص. مقالش رقم — كويس —
    بس العميل حاسس إنه اتجاهل.
    """
    p = _yusuf_prompt()
    assert 'علّق على سؤاله الأول' in p
    assert 'متخترعش رقم' in p, 'مفيش منع لاختراع سعر'


# ── اللي المقياس (scripts/bot_eval.py) طلعه على المحادثات الحقيقية ──

def test_call_offer_follows_the_customer_language():
    """
    ⚠️ العميل بيكتب إنجليزي، الرد إنجليزي، وبعده سطر فاضي وعرض
    ميعاد بالعربي. العميل مش بيفهمه فمابيختارش ميعاد — والحجز هو
    آخر محطة في المحادثة.
    """
    import bot_booking
    slots = ['2026-09-19T06:00:00+00:00']
    en = bot_booking.offer_text(slots, 'en')
    assert 'Reply with the number' in en
    assert 'الساعة' not in en and 'تحب' not in en
    assert 'تحب نحدد ميعاد' in bot_booking.offer_text(slots, 'ar')


def test_job_applicant_is_answered_in_his_language():
    """رد التوظيف كان عربي مثبّت في الكود — متقدّم إنجليزي مايفهمهوش."""
    import inspect
    src = inspect.getsource(bot_agents.handle_incoming_message)
    i = src.index('طلب التوظيف وصلنا')
    assert 'your application has reached us' in src[max(0, i - 600):i], \
        'مفيش نسخة إنجليزي من رد التوظيف'


def test_money_guard_reply_also_asks_for_a_handoff():
    """
    ⚠️ الحارس بيقول للعميل «هوصّلك بزميلي دلوقتي». لو الموديل كان
    قال handoff=false، الوعد ده مابيتنفّذش ومحدش بيكلّم عميل سأل
    عن سعر — يعني ساخن.
    """
    import inspect
    src = inspect.getsource(bot_agents.call_bot)
    i = src.index('money_guard(')
    assert "parsed['handoff'] = True" in src[i:i + 900], \
        'رد الحارس بيوعد بتحويل من غير ما يطلبه'


def test_one_question_per_reply_is_spelled_out():
    """
    ⚠️ «سؤال واحد كل مرة» لوحدها ماكانتش كفاية — الموديل كان بيكتب
    «حابب تستفسر عن إيه؟ شراء ولا إيجار؟» ويعتبرهم سؤال واحد.
    العميل بيرد على واحد بس، فالمعلومة التانية بتضيع.
    """
    p = _yusuf_prompt()
    assert 'علامة استفهام واحدة' in p
    assert 'متسردش الإمارات' in p, 'مفيش منع لسرد الإمارات'


def test_second_question_is_cut_in_code():
    """البرومبت قال «سؤال واحد» ومالتزمش — القص في الكود هو الضمان."""
    assert bot_agents._one_question('تحب تبدأ بإيه؟ شراء ولا إيجار؟') == 'تحب تبدأ بإيه؟'
    # سؤال واحد بيعدّي زي ما هو
    assert bot_agents._one_question('بتفكر في شقة في دبي؟') == 'بتفكر في شقة في دبي؟'


def test_emirate_list_is_stripped():
    """«في أنهي إمارة — دبي، أبوظبي، الشارقة…» حشو؛ «في أنهي إمارة؟» بتجيب نفس الإجابة."""
    out = bot_agents._no_emirate_dump('في أنهي إمارة — دبي، أبوظبي، الشارقة، عجمان ولا رأس الخيمة؟')
    assert out == 'في أنهي إمارة؟'
    en = bot_agents._no_emirate_dump('Which city (Dubai, Abu Dhabi, Sharjah, Ajman or Ras Al Khaimah)?')
    assert 'Sharjah' not in en and en.endswith('?')
    # إمارة واحدة في سياق طبيعي مابتتشالش
    keep = 'تمام، شقة في دبي مناسبة'
    assert bot_agents._no_emirate_dump(keep) == keep
