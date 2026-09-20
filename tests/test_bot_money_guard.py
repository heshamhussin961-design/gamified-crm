"""
حارس الفلوس على مخرَج بوت الواتساب.

رد البوت ده **بيتبعت تلقائيًا للعميل من رقم الشركة** — مفيش موظف
بيراجعه. فالحارس لازم يمسك حاجتين: الوعود (خصم/ضمان/تقسيط)،
والأسعار اللي الموديل ألّفها ومش موجودة في السياق اللي بعتناه.

⚠️ الاختبارات دي لازم تثبت إنها **تقدر تفشل**: `test_guard_allows_*`
بيثبت إن الحارس مش بيبلع كل حاجة (وإلا كان أي حارس فاضي هينجح).
"""

import bot_agents

CTX = 'شقة في دبي مارينا — السعر 1,850,000 درهم'


# ── بيعدّي: أسعار حقيقية من السياق ──

def test_guard_allows_price_that_came_from_context():
    reply = 'الشقة دي بـ 1850000 درهم يا فندم'
    assert bot_agents.money_guard(reply, 'يوسف', context=CTX) == reply


def test_guard_allows_reply_with_no_numbers():
    reply = 'أهلاً بيك، بتدوّر على إيه بالظبط؟'
    assert bot_agents.money_guard(reply, 'يوسف') == reply


def test_guard_allows_year_not_treated_as_price():
    reply = 'المشروع تسليمه سنة 2027'
    assert bot_agents.money_guard(reply, 'يوسف') == reply


def test_guard_allows_arabic_digits_from_context():
    reply = 'السعر ١٨٥٠٠٠٠ درهم'
    assert bot_agents.money_guard(reply, 'يوسف', context=CTX) == reply


# ── بيتمسك: وعود ──

def test_guard_blocks_discount_promise():
    reply = 'أقدر أعملك خصم لو دفعت كاش'
    assert bot_agents.money_guard(reply, 'يوسف', context=CTX) != reply


def test_guard_blocks_installment_promise():
    reply = 'ممكن نعملك تقسيط على 3 سنين'
    assert bot_agents.money_guard(reply, 'يوسف', context=CTX) != reply


def test_guard_blocks_english_guarantee():
    reply = 'I guarantee this is the best deal'
    out = bot_agents.money_guard(reply, 'Yusuf', context=CTX, lang='en')
    assert out != reply and 'colleague' in out


# ── بيتمسك: سعر مخترع ──

def test_guard_blocks_price_not_in_context():
    reply = 'الشقة دي بـ 2750000 درهم'
    assert bot_agents.money_guard(reply, 'يوسف', context=CTX) != reply


def test_guard_blocks_invented_price_when_no_context():
    reply = 'سعرها حوالي 900000 درهم'
    assert bot_agents.money_guard(reply, 'يوسف') != reply


# ── الحارس موصول فعلاً في `call_bot`، مش دالة معلّقة لوحدها ──

def test_call_bot_applies_money_guard(monkeypatch):
    monkeypatch.setattr(
        bot_agents, 'generate_text',
        lambda *a, **k: '{"reply": "هعملك خصم 20% النهاردة", "handoff": false}')
    res = bot_agents.call_bot('yusuf', 'عايز شقة')
    assert 'خصم' not in res['reply']


def test_call_bot_keeps_clean_reply(monkeypatch):
    monkeypatch.setattr(
        bot_agents, 'generate_text',
        lambda *a, **k: '{"reply": "تمام، في أنهي منطقة؟", "handoff": false}')
    res = bot_agents.call_bot('yusuf', 'عايز شقة')
    assert res['reply'] == 'تمام، في أنهي منطقة؟'


# ═══════════════════════════════════════════════════════════════
#  ثغرات اتكشفت بمراجعة هجومية — ٢١ سبتمبر ٢٠٢٦
# ═══════════════════════════════════════════════════════════════
#
#  ⚠️ الحارس القديم كان بيدوّر على `\d{4,}` بس — أربع خانات متصلة.
#  والبائع الحقيقي مابيقولش «1500000»، بيقول «مليون ونص». يعني
#  الحارس كان بيمسك الصيغة اللي الموديل **مابيستخدمهاش**، وبيفوّت
#  الصيغة اللي بيستخدمها فعلاً.
#
#  والأخطر: المقارنة كانت `run not in ctx` — احتواء نصي. فـ«200000»
#  كانت بتعدّي لأنها **مقطع من** «1200000» الموجود في السياق. يعني
#  أي رقم هو جزء من رقم تاني بيعدّي، وهو سعر مختلف تمامًا.

CTX_M = 'شقة في دبي مارينا — السعر 1,200,000 درهم'


# ── أسعار بصيغة الكلام (اللي البوت بيستخدمها فعلاً) ──

def test_blocks_invented_price_in_millions():
    """«2.5 مليون» سعر مخترع — مفيش أربع خانات متصلة فيه، وكان بيعدّي."""
    reply = 'الشقة دي بـ 2.5 مليون درهم'
    assert bot_agents.money_guard(reply, 'يوسف', context=CTX_M) != reply


def test_blocks_invented_price_in_thousands():
    reply = 'الاستوديو بـ 850 ألف درهم'
    assert bot_agents.money_guard(reply, 'يوسف', context=CTX_M) != reply


def test_blocks_spelled_out_price():
    """«مليون ونص» رقم كامل من غير خانة واحدة."""
    reply = 'سعرها مليون ونص تقريباً'
    assert bot_agents.money_guard(reply, 'يوسف', context=CTX_M) != reply


def test_blocks_english_scale_price():
    reply = 'This unit is 3.2M AED'
    assert bot_agents.money_guard(reply, 'يوسف', context=CTX_M, lang='en') != reply


def test_allows_price_in_millions_that_matches_context():
    """1.2 مليون = 1,200,000 اللي في السياق — لازم يعدّي."""
    reply = 'الشقة بـ 1.2 مليون درهم'
    assert bot_agents.money_guard(reply, 'يوسف', context=CTX_M) == reply


# ── ثغرة الاحتواء النصي ──

def test_blocks_number_that_is_only_a_substring_of_context_number():
    """«200000» مقطع من «1200000» — بس سعر مختلف تمامًا."""
    reply = 'الدفعة الأولى 200000 درهم'
    assert bot_agents.money_guard(reply, 'يوسف', context=CTX_M) != reply


# ── وعود بصيغ مش في القايمة القديمة ──

def test_blocks_promise_synonym_hasm():
    reply = 'هعملك حسم خاص عشان خاطرك'
    assert bot_agents.money_guard(reply, 'يوسف') != reply


def test_blocks_promise_lower_the_price():
    reply = 'ممكن أظبطلك السعر وأنزّله شوية'
    assert bot_agents.money_guard(reply, 'يوسف') != reply


def test_blocks_english_deal_and_cashback():
    reply = 'I can give you a great deal, cashback included'
    assert bot_agents.money_guard(reply, 'يوسف', lang='en') != reply


def test_blocks_waiving_fees():
    reply = 'هشيلك العمولة خالص، من غير رسوم'
    assert bot_agents.money_guard(reply, 'يوسف') != reply


# ── الحارس لازم يفضل يقدر يفشل: كلام عادي مايتحجبش ──

def test_allows_normal_sales_talk_with_scale_word_in_context():
    """«الميزانية حوالي مليون» والسياق فيه 1,000,000 — يعدّي."""
    reply = 'تمام، الميزانية حوالي مليون'
    ctx = 'العميل ميزانيته 1,000,000 درهم'
    assert bot_agents.money_guard(reply, 'يوسف', context=ctx) == reply


def test_allows_delivery_year_with_scale_word_absent():
    reply = 'التسليم سنة 2027 إن شاء الله'
    assert bot_agents.money_guard(reply, 'يوسف') == reply


def test_blocks_price_with_attached_arabic_prefix():
    """«بمليون» — حرف الجر ملزوق. ده الشكل اللي البوت بيكتب بيه فعلاً."""
    reply = 'الشقة بمليون ونص درهم'
    assert bot_agents.money_guard(reply, 'يوسف', context=CTX_M) != reply


def test_allows_attached_prefix_when_value_matches_context():
    reply = 'الشقة بمليون'
    ctx = 'وحدة سعرها 1,000,000 درهم'
    assert bot_agents.money_guard(reply, 'يوسف', context=ctx) == reply
