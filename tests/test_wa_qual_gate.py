"""
بوت تأهيل الواتساب — مين يستاهل الـ٦ أسئلة؟

الملف ده بيحرس قرار واحد، وهو أخطر قرار في الميزة كلها: **مين
البوت يكلّمه.** غلطة هنا معناها رسالة آلية بتروح لشخص حقيقي على
واتساب، ومفيش «تراجع».

⚠️ المنطق كان **مقلوب ١٨٠ درجة** قبل أغسطس ٢٠٢٦:

    if not is_customer:  →  ابعت الأسئلة

يعني الرقم اللي **مش** في جدول الليدز ياخد الأسئلة. وليد الإعلان
بيتسجّل في `leads` أول ما ييجي من فيسبوك — فكان بيتحسب «عميل قائم»
و**يتخطّى**، وهو بالظبط اللي المفروض ياخدها. والغريب اللي لقى الرقم
من صاحبه كان بياخدها.

القاعدة الصح (طلب حسين): **بس** اللي جاي من إعلان، و**بس** لو
مفيش محادثة قديمة معاه.
"""

import os
from datetime import datetime, timedelta

import pytest


# ─── مساعدات ──────────────────────────────────────────────────

def _iso(days_ago=0):
    return (datetime.utcnow() - timedelta(days=days_ago)).isoformat()


@pytest.fixture
def qual(monkeypatch):
    """
    بيرجّع دالة بتنده `_qual_handle` وبتسجّل اللي اتبعت.

    الإرسال متبدّل بمزيّف — الاختبار ده **ماينفعش** يلمس بوابة
    حقيقية: أول ما حساب يبقى مربوط، أي تسريب هنا بيبعت رسالة
    لرقم حقيقي.
    """
    import wa_gateway
    import modules.messaging as messaging

    sent = []
    monkeypatch.setattr(
        wa_gateway, 'send_message',
        lambda acc, to, text=None, media=None, reason='other': (
            sent.append({'to': to, 'text': text, 'reason': reason}) or {'ok': True}))

    # `success_response` بتستخدم `jsonify` — محتاجة سياق تطبيق.
    import app as app_module

    def _call(phone='971500001111', body='أهلاً', chat_id='chat-1', ad=None):
        with app_module.app.app_context():
            return messaging._qual_handle(
                'acc-1', phone, f'{phone}@s.whatsapp.net', chat_id, body,
                is_customer=False, ad_referral=ad)

    _call.sent = sent
    return _call


def _lead_rows(monkeypatch, rows):
    """`_is_fresh_ad_lead` بيقرا من `leads` — بنتحكّم في الرد."""
    import modules.messaging as messaging
    monkeypatch.setattr(messaging, '_is_fresh_ad_lead',
                        lambda phone: bool(rows))


# ─── القرار: مين ياخد الأسئلة ─────────────────────────────────

def test_ad_lead_gets_the_questions(qual, monkeypatch):
    """
    ⚠️ **أهم اختبار في الملف.** ده الشرط الوحيد اللي البوت بيتكلّم
    فيه، وهو اللي كان مقلوب.
    """
    import modules.messaging as messaging
    monkeypatch.setattr(messaging, '_wa_has_prior_chat', lambda *a: False)
    monkeypatch.setattr(messaging, '_is_fresh_ad_lead', lambda p: True)
    monkeypatch.setattr(messaging, '_qual_get', lambda p: None)
    monkeypatch.setattr(messaging, '_qual_set', lambda *a, **k: None)

    res = qual()
    assert res is not None, 'ليد الإعلان اتخطّى — ده العطل الأصلي راجع'
    assert len(qual.sent) == 1
    assert qual.sent[0]['reason'] == 'qual', 'لازم يتبعت بسبب qual عشان يعدّي من قفل الإرسال'
    assert 'الصائب' in qual.sent[0]['text'], 'مش الترحيب المتفق عليه'


def test_number_with_prior_chat_is_never_touched(qual, monkeypatch):
    """
    علاقة قايمة مع مندوب. بوت بيقاطعها كارثة — ودي الحاجة اللي
    حسين قالها صراحةً: «لو في شات قبل كده ميقربش من الشات ده».
    """
    import modules.messaging as messaging
    monkeypatch.setattr(messaging, '_wa_has_prior_chat', lambda *a: True)
    # حتى لو ليد إعلان — الشات القديم بيكسب
    monkeypatch.setattr(messaging, '_is_fresh_ad_lead', lambda p: True)
    monkeypatch.setattr(messaging, '_qual_get', lambda p: None)

    assert qual() is None
    assert qual.sent == [], 'البوت كلّم رقم عنده محادثة قديمة'


def test_stranger_who_is_not_an_ad_lead_gets_nothing(qual, monkeypatch):
    """
    اللي لقى الرقم من صاحبه. ده **كان** بياخد الأسئلة في المنطق
    القديم — وهو بالظبط اللي مالوش دعوة بيها.
    """
    import modules.messaging as messaging
    monkeypatch.setattr(messaging, '_wa_has_prior_chat', lambda *a: False)
    monkeypatch.setattr(messaging, '_is_fresh_ad_lead', lambda p: False)
    monkeypatch.setattr(messaging, '_qual_get', lambda p: None)

    assert qual() is None
    assert qual.sent == [], 'البوت كلّم رقم مالوش أي علاقة بإعلان'


# ─── «ليد إعلان طازة» ─────────────────────────────────────────

class _FakeLeads:
    """رد مبسّط لاستعلام `leads`."""

    def __init__(self, rows):
        self._rows = rows

    def select(self, *_a, **_k):
        return self

    def eq(self, *_a, **_k):
        return self

    def limit(self, *_a, **_k):
        return self

    def execute(self):
        return type('R', (), {'data': self._rows})()


def _patch_leads(monkeypatch, rows):
    import modules.messaging as messaging
    monkeypatch.setattr(messaging.db, 'table',
                        lambda name: _FakeLeads(rows) if name == 'leads' else _FakeLeads([]))


@pytest.mark.parametrize('row, expected, why', [
    ({'source': 'facebook_lead_ad', 'created_at': _iso(1)}, True,
     'ليد فيسبوك من امبارح'),
    ({'source': 'Meta - Samana Europe Ad', 'created_at': _iso(3)}, True,
     'مصدر ميتا'),
    ({'source': 'manual', 'imported_from': 'fb_leadgen_123', 'created_at': _iso(2)}, True,
     'imported_from بيقول إنه من فورم إعلان'),
    ({'source': 'facebook_lead_ad', 'created_at': _iso(90)}, False,
     'ليد إعلان **قديم** — العلاقة بقت بايتة'),
    ({'source': 'manual', 'created_at': _iso(1)}, False,
     'إدخال يدوي مش إعلان'),
    ({'source': 'whatsapp_qr', 'created_at': _iso(1)}, False,
     'اتحصد من قايمة محادثات الواتساب — مش إعلان'),
])
def test_which_leads_count_as_ad_leads(monkeypatch, row, expected, why):
    import modules.messaging as messaging
    _patch_leads(monkeypatch, [row])
    assert messaging._is_fresh_ad_lead('971500001111') is expected, why


def test_unknown_phone_is_not_an_ad_lead(monkeypatch):
    import modules.messaging as messaging
    _patch_leads(monkeypatch, [])
    assert messaging._is_fresh_ad_lead('971500009999') is False


def test_db_failure_means_silence(monkeypatch):
    """
    الفشل **مغلق**: لو مش متأكدين إن ده ليد إعلان، مانكلّمش.
    رسالة آلية لشخص غلط أسوأ من إننا نفوّت ليد.
    """
    import modules.messaging as messaging

    def _boom(_name):
        raise RuntimeError('القاعدة وقعت')
    monkeypatch.setattr(messaging.db, 'table', _boom)
    assert messaging._is_fresh_ad_lead('971500001111') is False


# ─── الأسئلة نفسها ────────────────────────────────────────────

def test_the_six_questions_are_the_agreed_ones():
    """
    النصوص دي **متفق عليها مع حسين حرفيًا**. أي تعديل فيها لازم
    يبقى قرار، مش أثر جانبي لتعديل تاني.
    """
    import qual_flow
    keys = [q['key'] for q in qual_flow.QUESTIONS]
    assert keys == ['purpose', 'unit_type', 'budget', 'area', 'payment', 'timeline']
    assert 'الصائب' in qual_flow.GREETING
    assert '١٢ عامًا' in qual_flow.GREETING
    assert '٢٤ ساعة' in qual_flow.CLOSING


def test_bot_only_ever_replies_with_the_numbered_questions():
    """
    طلب حسين: «لا يرد إلا بالأرقام أو بالأسئلة بس».

    يعني رد العميل اللي مش رقم مايخلّيش البوت يألّف كلام — يعيد
    نفس السؤال وخلاص. مفيش AI في المسار ده خالص.
    """
    import qual_flow
    state, msg = qual_flow.start()
    assert '1️⃣' in msg and '(اكتب رقم الاختيار)' in msg

    # رد مش مفهوم → نفس السؤال، مش كلام جديد
    same, reply, lead = qual_flow.advance(state, 'مش فاهم يا باشا')
    assert lead is None
    assert same == state, 'الحالة اتحرّكت مع إن الرد مش مفهوم'
    assert qual_flow.QUESTIONS[0]['q'] in reply


def test_a_full_run_produces_a_qualified_lead():
    """المسار كامل: ٦ أرقام → ليد فيه الإجابات + ملخّص."""
    import qual_flow
    state, _ = qual_flow.start()
    lead = None
    for _ in range(len(qual_flow.QUESTIONS)):
        state, reply, lead = qual_flow.advance(state, '1')
    assert lead is not None, 'الـ٦ أسئلة خلصوا من غير ما يطلّعوا ليد'
    assert lead['source'] == 'whatsapp_qualform'
    assert lead['_summary'], 'مفيش ملخّص — المندوب هيفتح الليد يلاقيه فاضي'
    assert 'الغرض' in lead['_summary']


# ─── إشارة الإعلان في الرسالة نفسها ──────────────────────────
#
# ⚠️ ده المسار **الأهم** عمليًا. حملات الشركة كلها
# Click-to-WhatsApp — مفيش فورمات خالص. يعني اللي بيدوس الإعلان
# مش بيعدّي على أي فورم، وبالتالي **مش في جدول leads** لما يبعت
# أول رسالة. الفحص القديم (`_is_fresh_ad_lead`) بيدوّر في الجدول
# — فكان هيتخطّى ٥٠٥ محادثة في الشهر، وهم بالظبط المطلوبين.

AD = {'title': 'شقق داون تاون', 'source_id': '120248715696710327',
      'source_type': 'ad', 'source_url': '', 'body': ''}


def test_ad_click_gets_questions_even_though_not_in_leads(qual, monkeypatch):
    """
    ⚠️ الحالة اللي بتحصل ٥٠٥ مرة في الشهر: رقم **مش** في جدول
    الليدز، بس رسالته جاية من إعلان. لازم ياخد الأسئلة.
    """
    import modules.messaging as messaging
    monkeypatch.setattr(messaging, '_wa_has_prior_chat', lambda *a: False)
    monkeypatch.setattr(messaging, '_is_fresh_ad_lead', lambda p: False)   # مش في الجدول
    monkeypatch.setattr(messaging, '_qual_get', lambda p: None)
    saved = {}
    monkeypatch.setattr(messaging, '_qual_set',
                        lambda ph, acc, st: saved.update(st or {}))

    res = qual(ad=AD)
    assert res is not None, 'اللي جه من إعلان اتخطّى — ده العطل بعينه'
    assert len(qual.sent) == 1
    assert saved.get('ad', {}).get('source_id') == AD['source_id'], \
        'بيانات الإعلان ماتحفظتش مع الجلسة — الليد مش هيعرف جه منين'


def test_prior_chat_still_wins_over_an_ad_click(qual, monkeypatch):
    """
    حتى لو الرسالة جاية من إعلان: لو فيه محادثة قديمة مع الرقم،
    مانقربش. العلاقة القايمة أهم من الإعلان.
    """
    import modules.messaging as messaging
    monkeypatch.setattr(messaging, '_wa_has_prior_chat', lambda *a: True)
    monkeypatch.setattr(messaging, '_is_fresh_ad_lead', lambda p: True)
    monkeypatch.setattr(messaging, '_qual_get', lambda p: None)
    assert qual(ad=AD) is None
    assert qual.sent == []


def test_ad_details_land_on_the_lead(monkeypatch):
    """
    لما الأسئلة تخلص، الليد لازم يحمل **أنهي إعلان** جابه —
    مش «تأهيل واتساب» وبس.
    """
    import modules.messaging as messaging
    captured = {}

    def _fake_upsert(db, row, **kw):
        captured.update(row)
        return {'id': 'lead-1'}, True
    monkeypatch.setattr(messaging, 'upsert_lead', _fake_upsert)
    monkeypatch.setattr(messaging.db, 'table', lambda n: _FakeLeads([]))

    messaging._qual_complete('971500001111',
                             {'source': 'whatsapp_qualform', '_summary': 'x'}, AD)
    assert captured.get('source') == 'facebook_lead_ad'
    assert captured.get('source_detail') == AD['title']
    assert AD['source_id'] in (captured.get('imported_from') or '')


def test_test_number_gets_the_flow_without_an_ad(qual, monkeypatch):
    """
    من غير القايمة دي مفيش أي طريقة نجرّب البوت قبل ما حملة حقيقية
    تشتغل — إشارة الإعلان بتيجي من واتساب نفسه ومش ممكن نزوّرها من
    تليفوننا.
    """
    import modules.messaging as messaging
    monkeypatch.setenv('WA_QUAL_TEST_NUMBERS', ' 971581026759 ')
    monkeypatch.setattr(messaging, '_wa_has_prior_chat', lambda *a: False)
    monkeypatch.setattr(messaging, '_is_fresh_ad_lead', lambda p: False)
    monkeypatch.setattr(messaging, '_qual_get', lambda p: None)
    monkeypatch.setattr(messaging, '_qual_set', lambda *a: None)

    assert qual(phone='971581026759') is not None
    assert len(qual.sent) == 1, 'رقم التجربة المفروض ياخد الأسئلة'


def test_random_number_still_ignored_when_the_list_is_set(qual, monkeypatch):
    """القايمة بتفتح الباب لأرقامها هي بس — مش بتلغي البوابة."""
    import modules.messaging as messaging
    monkeypatch.setenv('WA_QUAL_TEST_NUMBERS', '971581026759')
    monkeypatch.setattr(messaging, '_wa_has_prior_chat', lambda *a: False)
    monkeypatch.setattr(messaging, '_is_fresh_ad_lead', lambda p: False)
    monkeypatch.setattr(messaging, '_qual_get', lambda p: None)

    assert qual(phone='971500000000') is None
    assert not qual.sent

def test_test_number_also_skips_the_prior_chat_guard(qual, monkeypatch):
    """
    من غير كده أول تجربة بتعمل صف في `wa_chats`، وكل تجربة بعدها
    تتقفل — يعني القايمة تبقى بلا فايدة من أول استعمال.
    """
    import modules.messaging as messaging
    monkeypatch.setenv('WA_QUAL_TEST_NUMBERS', '201040241858')
    monkeypatch.setattr(messaging, '_wa_has_prior_chat', lambda *a: True)
    monkeypatch.setattr(messaging, '_is_fresh_ad_lead', lambda p: False)
    monkeypatch.setattr(messaging, '_qual_get', lambda p: None)
    monkeypatch.setattr(messaging, '_qual_set', lambda *a: None)

    assert qual(phone='201040241858') is not None
    assert len(qual.sent) == 1


def test_prior_chat_still_blocks_everyone_else(qual, monkeypatch):
    """الاستثناء لأرقام القايمة بس — الحارس لسه قايم لغيرهم."""
    import modules.messaging as messaging
    monkeypatch.setenv('WA_QUAL_TEST_NUMBERS', '201040241858')
    monkeypatch.setattr(messaging, '_wa_has_prior_chat', lambda *a: True)
    monkeypatch.setattr(messaging, '_is_fresh_ad_lead', lambda p: True)
    monkeypatch.setattr(messaging, '_qual_get', lambda p: None)

    assert qual(phone='971500001111', ad=AD) is None
    assert not qual.sent


# ═══════════════════════════════════════════════════════════════
#  الحاجات اللي مش محادثات عملاء
# ═══════════════════════════════════════════════════════════════

@pytest.mark.parametrize('jid, ok, why', [
    ('971501234567@s.whatsapp.net', True, 'رقم عادي'),
    ('152909845147812@lid', True, 'معرّف مستعار — لسه شخص'),
    ('status@broadcast', False, 'حالات واتساب (ستوري) — مش محادثة'),
    ('120363212037979584@g.us', False, 'جروب'),
    ('abc@newsletter', False, 'قناة'),
    ('', False, 'فاضي'),
    (None, False, 'مفيش'),
])
def test_only_real_people_pass(jid, ok, why):
    """
    ⚠️ `status@broadcast` **مش جروب** — فبيعدّي من كل حارس بيفحص
    `is_group`.

    وده حصل فعلاً: أول ما البوت اتفعّل على رقم الشركة، حد نشر حالة
    واتساب، والبوت فتح جلسة تأهيل باسم «status» وحاول يبعت الـ٦
    أسئلة على الـbroadcast — يعني كان ممكن ينشرها كحالة تشوفها كل
    جهات اتصال الشركة.
    """
    import modules.messaging as messaging
    assert messaging._is_personal_chat(jid) is ok, why


def test_a_status_update_never_starts_a_session(qual, monkeypatch):
    """الحارس شغّال في مسار التأهيل نفسه مش بس كدالة."""
    import modules.messaging as messaging
    monkeypatch.setenv('WA_QUAL_TEST_NUMBERS', 'status')
    monkeypatch.setattr(messaging, '_wa_has_prior_chat', lambda *a: False)
    monkeypatch.setattr(messaging, '_is_fresh_ad_lead', lambda p: True)
    monkeypatch.setattr(messaging, '_qual_get', lambda p: None)
    started = []
    monkeypatch.setattr(messaging, '_qual_set',
                        lambda *a: started.append(a))

    with app_module_ctx():
        res = messaging._qual_handle(
            'acc-1', 'status', 'status@broadcast', 'c1', 'أي كلام',
            is_customer=False, ad_referral=AD)
    assert res is None, 'الحالة فتحت جلسة تأهيل'
    assert not started, 'اتكتبت جلسة لـstatus@broadcast'
    assert not qual.sent, 'اتبعت رسالة على الـbroadcast'


def app_module_ctx():
    import app as app_module
    return app_module.app.app_context()
