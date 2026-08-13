"""
ربط ميتا — استقبال الليدز وقياس الأداء.

**أخطر حاجة في الملف ده:** ميتا **بتعيد إرسال أي طلب مايردّش 200**.
من غير منع تكرار، نفس الليد بيتسجّل كذا مرة؛ ومع عطل مستمر، بيتكرر
كل ساعة. الاتنين بيلوّثوا قاعدة الليدز اللي الفريق بيشتغل عليها.
"""

import ast

import meta_ads


def _app_src():
    return open('app.py', encoding='utf-8').read()


def _fn(name, src=None):
    for node in ast.walk(ast.parse(src or _app_src())):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return ast.unparse(node)
    return None


# ═══════════════════════════════════════════════════════════════
#  الويبهوك
# ═══════════════════════════════════════════════════════════════

def test_duplicate_events_are_blocked_in_the_database():
    """
    منع التكرار لازم يكون في **قاعدة البيانات** مش في الكود:
    ٤ عمال جونيكورن ممكن يستقبلوا نفس الإعادة مع بعض، وفحص
    «موجود؟ لأ → أضف» في بايثون بيعدّي من بينهم.
    """
    schema = open('schema_local.sql', encoding='utf-8').read()
    assert 'leadgen_id   TEXT UNIQUE NOT NULL' in schema, \
        'العمود مش UNIQUE — التكرار هيعدّي'
    assert 'meta_leadgen_events' in _fn('facebook_webhook_receive')


def test_raw_event_is_stored_before_processing():
    """
    ⚠️ التسجيل لازم يحصل **قبل** نداء Graph API. لو الترتيب
    اتعكس ونداء ميتا وقع، الليد بيضيع ومفيش أثر إنه جه أصلاً.
    """
    body = _fn('facebook_webhook_receive')
    assert body.index("'status': 'received'") < body.index('_fetch_facebook_lead')


def test_webhook_answers_200_even_on_failure():
    """
    ميتا بتعيد الإرسال على أي رد مش 200. رد 500 مع عطل مستمر
    = نفس الحدث كذا مرة في الساعة للأبد.
    """
    body = _fn('facebook_webhook_receive')
    assert '500' not in body.split('except Exception as e:')[-1], \
        'الويبهوك لسه بيرد 500 — ميتا هتفضل تعيد'
    assert "'logged': True" in body


def test_leads_without_a_phone_are_not_dropped_silently():
    """
    فورم ميتا ممكن تجمّع إيميل بس. الكود القديم كان بيعمل
    `continue` من غير أي أثر — يعني عميل حقيقي بيتترمي.
    """
    # ⚠️ الفحص على المعنى مش على نص السطر: `ast.unparse` بتعيد
    # صياغة الشرط (بتحط أقواس)، فمقارنة حرفية بتقع على تنسيق
    # مش على سلوك.
    body = _fn('facebook_webhook_receive')
    assert "'no_contact'" in body
    assert 'not phone and' in body and 'not email' in body


def test_every_paid_lead_gets_assigned():
    """
    ⚠️ التوزيع كان بيحصل لما `campaign.auto_assign` تكون مفعّلة بس.
    ليد إعلان **مدفوع** بيقعد في البول محدش شايفه = فلوس اتصرفت
    على عميل محدش كلّمه. والحملة أصلاً ممكن تكون مش متعرّفة.
    """
    body = _fn('facebook_webhook_receive')
    assert "campaign.get('auto_assign')" not in body, \
        'التوزيع لسه مشروط بإعداد الحملة'
    assert '_auto_assign_lead(lead_id)' in body


def test_graph_failure_is_recorded_not_swallowed():
    """«الإعلان شغّال ومفيش ليدز» لازم يبقى سؤال ليه إجابة."""
    body = _fn('facebook_webhook_receive')
    assert "'failed'" in body
    assert 'logger.error' in body


# ═══════════════════════════════════════════════════════════════
#  الأداء
# ═══════════════════════════════════════════════════════════════

def test_reads_only_never_changes_ads():
    """
    ⚠️ **خط أحمر.** حساب الإعلانات فلوس حقيقية. الملف ده ممنوع
    يعمل أو يوقف أو يعدّل أي إعلان — القراءة بس.
    """
    src = open('meta_ads.py', encoding='utf-8').read()
    for forbidden in ('requests.post', 'requests.delete', 'requests.put',
                      '.post(', '.delete(', '.put('):
        assert forbidden not in src, f'الملف بقى بيغيّر على ميتا: {forbidden}'


def test_failure_is_not_an_empty_list(monkeypatch):
    """
    قايمة فاضية بتتقري «مفيش حملات». الفشل لازم يبان — الفرق
    بين «مفيش صرف» و«مقدرناش نشوف الصرف» بيتبني عليه قرار.

    ⚠️ كان بينده `fetch_insights()` على البيئة زي ما هي. على جهاز
    التطوير مفيش توكن فبيرجع ok=False والاختبار بيعدّي؛ على السيرفر
    التوكن **متظبّط**، فالاختبار كان بيعمل **نداء شبكة حقيقي لميتا**
    ويرجع ok=True ويقع. الاختبار كان بيقيس وجود الإعداد مش سلوك الكود.
    """
    monkeypatch.setattr(meta_ads, 'is_configured', lambda: False)
    res = meta_ads.fetch_insights()
    assert res['ok'] is False
    assert res['error'], 'الفشل رجع من غير سبب'
    assert res['campaigns'] == []


def test_http_failure_is_not_an_empty_list(monkeypatch):
    """
    نفس القاعدة على المسار التاني: ميتا ردّت بخطأ (توكن خلص، صلاحية
    ناقصة، حساب غلط) — لازم يبان السبب، مش قايمة فاضية.
    """
    class _Resp:
        status_code = 190
        text = 'Error validating access token'

        def json(self):
            return {'error': {'message': 'Error validating access token'}}

    monkeypatch.setattr(meta_ads, 'is_configured', lambda: True)
    monkeypatch.setattr(meta_ads, '_token', lambda: 'x')
    monkeypatch.setattr(meta_ads, '_ad_account', lambda: 'act_1')
    monkeypatch.setattr(meta_ads.requests, 'get', lambda *a, **k: _Resp())

    res = meta_ads.fetch_insights()
    assert res['ok'] is False
    assert res['campaigns'] == []
    assert 'access token' in res['error'], 'رسالة ميتا اتبلعت — السبب ضاع'


def test_account_id_accepts_both_shapes(monkeypatch):
    """
    لوحة ميتا بتعرض الرقم بشكلين. اللي بيظبّط .env مش لازم
    يفتكر أنهي واحد.
    """
    monkeypatch.setenv('META_AD_ACCOUNT_ID', '123456')
    assert meta_ads._ad_account() == 'act_123456'
    monkeypatch.setenv('META_AD_ACCOUNT_ID', 'act_123456')
    assert meta_ads._ad_account() == 'act_123456'


def test_no_division_by_zero_on_a_campaign_with_no_leads():
    """
    حملة صرفت ومجابتش ليد لازم ترجّع None مش رقم ضخم يبان
    كأنه تكلفة حقيقية.
    """
    class _Q:
        def __init__(s, d, t): s._d, s._t = d, t
        def __getattr__(s, _): return lambda *a, **k: s
        def execute(s):
            class R: pass
            r = R()
            r.data = ([{'id': 'c1', 'name': 'حملة', 'platform': 'facebook',
                        'spent': 500, 'currency': 'AED',
                        'impressions': 0, 'clicks': 0}]
                      if s._t == 'ad_campaigns' else [])
            r.count = 0
            return r

    class _DB:
        def table(s, t): return _Q(s, t)

    res = meta_ads.cost_per_lead(_DB())
    assert res['ok']
    assert res['rows'][0]['cost_per_lead'] is None
    assert res['rows'][0]['spent'] == 500


def test_unmatched_campaigns_are_not_auto_created():
    """
    حملة على ميتا مالهاش مقابل عندك بترجع في `unmatched` عشان
    تقرر — مش بتتعمل لوحدها. التوليد التلقائي بيملا النظام
    بحملات مالهاش صاحب ولا مشروع.
    """
    src = open('meta_ads.py', encoding='utf-8').read()
    i = src.index('def sync_to_db')
    body = src[i:]
    assert 'unmatched' in body
    assert '.insert(' not in body, 'بقى بيولّد حملات لوحده'


# ═══════════════════════════════════════════════════════════════
#  ويبهوك رسايل الواتساب
# ═══════════════════════════════════════════════════════════════

def _messaging_fn(name):
    src = open('modules/messaging.py', encoding='utf-8').read()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return ast.unparse(node)
    return None


def test_inbound_logs_that_a_request_arrived():
    """
    ⚠️ المسار كان مافيهوش أي تسجيل عند الدخول. يعني «الإعلان
    شغّال ومفيش ليدز» سؤال مالوش إجابة: مش عارف الطلب وصل ووقع
    ولا مجاش أصلاً.

    اتضيّع وقت في الجلسة بسبب ده — كنا بنقرا لوج فاضي ونستنتج
    إن مفيش حاجة وصلت، والحقيقة إننا مش شايفين.
    """
    body = _messaging_fn('whatsapp_inbound')
    assert body, 'مسار الواتساب اتغيّر اسمه'
    i = body.index('WHATSAPP_APP_SECRET')
    assert 'logger.info' in body[:i], 'التسجيل مش قبل فحص التوقيع'


def test_signature_rejection_is_not_silent():
    """
    رفض التوقيع كان صامت. ميتا بتقول «الويبهوك فشل» وإنت مش
    لاقي أي سبب — والسبب غالباً السر غلط أو ناقص.
    """
    body = _messaging_fn('whatsapp_inbound')
    i = body.index('Invalid signature')
    assert 'logger.error' in body[max(0, i - 400):i], \
        'الرفض لسه بيعدّي من غير ما يتكتب'


# ═══════════════════════════════════════════════════════════════
#  «موجود» ≠ «حقيقي»
# ═══════════════════════════════════════════════════════════════

def test_template_placeholder_is_not_configured(monkeypatch):
    """
    ⚠️ ده حصل فعلاً: `WHATSAPP_TOKEN` فضل `your_access_token` من
    القالب، وفحص «موجود ومش فاضي؟» قال **متظبط ✅** — والربط
    ماشتغلش ولا مرة.

    «موجود» و«حقيقي» حاجتين مختلفتين، والخلط بينهم بيدّي طمأنينة
    كاذبة على حاجة مكسورة.
    """
    monkeypatch.setenv('META_AD_ACCOUNT_ID', '123')
    for fake in ('your_access_token', 'your_token', 'changeme', 'x' * 10):
        monkeypatch.setenv('META_ADS_TOKEN', fake)
        assert not meta_ads.is_configured(), f'قبل قيمة وهمية: {fake!r}'


def test_a_realistic_token_is_accepted(monkeypatch):
    """
    ⚠️ الفحص ده بيمنع «نجاح كاذب»: لو الحارس بقى صارم أوي ورفض
    كل حاجة، كل الاختبارات فوق هتعدّي والربط يبقى مستحيل يشتغل.
    """
    monkeypatch.setenv('META_AD_ACCOUNT_ID', '123')
    monkeypatch.setenv('META_ADS_TOKEN', 'EAAG' + 'a1b2c3' * 30)
    assert meta_ads.is_configured()


def test_status_says_placeholder_not_just_missing():
    """
    «ناقص» و«قيمة قالب اتنسيت» محتاجين حلّين مختلفين. الرسالة
    لازم تفرّق، وإلا اللي بيقراها يدوّر في المكان الغلط.
    """
    body = _fn('meta_status')
    assert 'looks_real' in body and 'وهمية' in body
