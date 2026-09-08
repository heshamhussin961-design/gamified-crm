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
