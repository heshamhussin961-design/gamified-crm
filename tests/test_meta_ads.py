"""
ربط ميتا — استقبال الليدز وقياس الأداء.

**أخطر حاجة في الملف ده:** ميتا **بتعيد إرسال أي طلب مايردّش 200**.
من غير منع تكرار، نفس الليد بيتسجّل كذا مرة؛ ومع عطل مستمر، بيتكرر
كل ساعة. الاتنين بيلوّثوا قاعدة الليدز اللي الفريق بيشتغل عليها.
"""

import ast

import meta_ads


def _app_src():
    # ⚠️ الإعلانات والويبهوك اتنقلوا لـ`modules/ads.py` وقت تقسيم app.py.
    import glob
    parts = []
    for path in ['app.py', 'core.py'] + sorted(glob.glob('modules/*.py')):
        with open(path, encoding='utf-8') as fh:
            parts.append(fh.read())
    return chr(10).join(parts)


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

def test_every_write_to_meta_is_admin_only_and_audited():
    """
    ⚠️ **خط أحمر.** حساب الإعلانات فلوس حقيقية.

    الاختبار ده كان بيقول «ممنوع أي كتابة خالص» — وكان صح ساعتها.
    بعدين اتضافت بقصد ٣ عمليات كتابة (تفعيل/تعطيل · حذف · نسخ)،
    فالاختبار فضل أحمر شهور وهو بيحرس قاعدة **بطّلت** تكون
    القاعدة. اختبار أحمر دايمًا = اختبار بيتجاهل، ومعاه بتضيع
    البلاغات الحقيقية اللي جنبه.

    القاعدة الحقيقية دلوقتي أضيق وأنفع: الكتابة مسموحة، بس **كل
    مسار** بيوصلها لازم يكون:
      · محمي بحارس صلاحية صريح
      · ومسجّل في التدقيق بـ@audit_log
    عشان مفيش صرف يحصل من غير ما نعرف مين عمله وإمتى.

    ⚠️ **الحارس المقبول بقى اتنين مش واحد**، والسبب مش تخفيف:

      · `@check_role(['admin'])` — زي ما كان.
      · `@require_marketing` — بيسمح للأدمن والمالك **زائد** ناس
        محدّدين بالاسم في `app_settings.marketing_access`
        (`core.can_see_marketing`).

    التاني اتضاف عشان مدير التسويق يقدر يوقّف حملة بتحرق فلوس من
    غير ما يستنى أدمن. وهو **أضيق** من ترقيته لأدمن — الترقية كانت
    هتديله سجل الأدمن والفوترة وقاعدة البيانات كمان.

    اللي الاختبار بيحرسه ثابت زي ما هو: **مفيش مسار كتابة من غير
    حارس، ومفيش صرف من غير أثر.** أي حارس تالت يتضاف لازم يتكتب
    هنا صراحةً — والافتراضي إن المسار المكشوف بيفشل.
    """
    src = _app_src()

    writers = ('set_campaign_status', 'delete_campaign', 'duplicate_campaign')
    checked = 0
    for w in writers:
        i = src.find(f'meta_ads.{w}(')
        if i < 0:
            continue                      # الدالة مش متستخدمة في أي مسار
        checked += 1
        # ارجع لبداية تعريف المسار اللي بينده الدالة دي
        # ⚠️ المسارات اتنقلت لـBlueprint (`@bp.route`) — ندوّر على الاتنين،
        # وإلا الاختبار بيقول «بتتنده من بره أي مسار» على كود سليم.
        start = max(src.rfind('@app.route', 0, i), src.rfind('@bp.route', 0, i))
        assert start >= 0, f'{w} بتتنده من بره أي مسار — مين بيحميها؟'
        block = src[start:i]
        guards = ("@check_role(['admin'])", '@require_marketing')
        assert any(g in block for g in guards), (
            f'مسار بينده {w} من غير أي حارس صلاحية — '
            'أي حد يقدر يصرف فلوس على ميتا. '
            f'الحرّاس المقبولة: {" أو ".join(guards)}'
        )
        assert '@audit_log(' in block, (
            f'مسار بينده {w} من غير @audit_log — صرف من غير أثر.'
        )

    assert checked, (
        'مالقيتش أي نداء لعمليات الكتابة — الاختبار بقى أعمى. '
        'لو الأسماء اتغيّرت، حدّث القايمة.'
    )


def test_duplicated_campaigns_start_paused():
    """
    النسخ بيعمل حملة جديدة. لو طلعت ACTIVE، الصرف بيبدأ في نفس
    اللحظة من غير ما حد يراجع. المفروض تطلع PAUSED والمستخدم
    يشغّلها بإيده.
    """
    src = open('meta_ads.py', encoding='utf-8').read()
    i = src.find('def duplicate_campaign')
    assert i > 0, 'duplicate_campaign اتشالت — حدّث الاختبار'
    body = src[i:i + 3000]
    assert 'PAUSED' in body, 'النسخة مابتطلعش PAUSED — ده صرف فوري'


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


# ═══════════════════════════════════════════════════════════════
#  قايمة الحملات — لازم تبقى كاملة
# ═══════════════════════════════════════════════════════════════
#
# ٢٣ سبتمبر ٢٠٢٦: صاحب الحساب لاحظ إن حملة (تركيا) كانت ظاهرة
# إمبارح وضاعت النهاردة. السبب: إندبوينت `/campaigns` في ميتا
# بيرجّع افتراضيًا **غير المؤرشفة وغير المحذوفة** بس، فأول ما
# اتأرشفت من مدير الإعلانات اختفت من هنا من غير أي أثر.
#
# والأرشفة مش حذف: الفلوس المصروفة والتاريخ لسه موجودين. إخفاؤها
# بيخبّي صرف حقيقي عن صاحب الحساب.

def _list_campaigns_src():
    import inspect
    return inspect.getsource(meta_ads.list_campaigns)


def test_archived_and_deleted_campaigns_are_requested():
    """من غير الفلتر ده، أي حملة تتأرشف بتختفي من الشاشة صامتة."""
    assert 'ARCHIVED' in meta_ads._ALL_EFFECTIVE_STATUSES
    assert 'DELETED' in meta_ads._ALL_EFFECTIVE_STATUSES


def test_all_pages_are_followed():
    """
    ميتا بترجّع صفحة واحدة ومعاها مؤشر `paging.next`. من غير
    تتبّعه، أي حساب عدّى حد الصفحة بيفقد الحملات الزيادة.
    """
    src = _list_campaigns_src()
    assert "'next'" in src or '"next"' in src, 'التصفّح اتشال'
    assert '_MAX_PAGES' in src, 'مفيش سقف — لوب لا نهائي محتمل'


def test_pagination_is_bounded():
    assert 0 < meta_ads._MAX_PAGES <= 50


def test_campaigns_are_marked_archived_for_the_ui():
    """
    الواجهة محتاجة تفرّق: حملة مؤرشفة مش زرار «تشغيل». `status`
    بيفضل PAUSED عليها، فالعلامة لازم تيجي من `effective_status`.
    """
    src = _list_campaigns_src()
    assert "'archived'" in src
    assert "ARCHIVED" in src and "DELETED" in src

    js = open('static/js/app/04-workflow-approvals.js', encoding='utf-8').read()
    card = js[js.index('function renderLiveAdCard'):]
    card = card[:card.index('\n}\n')]
    assert 'c.archived' in card, 'الواجهة بتعرض المؤرشفة كإنها شغّالة'


def test_a_failed_middle_page_keeps_what_arrived():
    """
    لو الصفحة التالتة وقعت، اللي جه في الأولى والتانية أحسن من
    شاشة فاضية — بس لازم يتسجّل تحذير مايضيعش صامت.
    """
    src = _list_campaigns_src()
    assert 'logger.warning' in src


# ── سلوك حقيقي، مش قراءة كود ──
#
# الاختبارات اللي فوق بتقرا المصدر — بتمسك الشيل، بس مابتثبتش إن
# التصفّح شغّال فعلاً. دول بيشغّلوا الدالة على ميتا مزيّفة.

class _FakeResp:
    def __init__(self, payload, status=200):
        self._p = payload
        self.status_code = status
        self.text = str(payload)

    def json(self):
        return self._p


def _camp(cid, name, status='PAUSED', eff=None, created='2026-09-01T00:00:00+0000'):
    return {'id': cid, 'name': name, 'status': status,
            'effective_status': eff or status, 'created_time': created}


def _fake_meta(monkeypatch, pages):
    """pages = قايمة من (payload, status). بترجّع سجل الطلبات."""
    calls = []
    seq = list(pages)

    def _get(url, params=None, timeout=None):
        calls.append({'url': url, 'params': params})
        payload, status = seq.pop(0)
        return _FakeResp(payload, status)

    monkeypatch.setattr(meta_ads.requests, 'get', _get)
    monkeypatch.setattr(meta_ads, 'is_configured', lambda: True)
    monkeypatch.setattr(meta_ads, '_token', lambda: 'tok')
    monkeypatch.setattr(meta_ads, '_ad_account', lambda: 'act_1')
    return calls


def test_campaigns_from_every_page_are_returned(monkeypatch):
    """الحملة اللي في الصفحة التانية لازم توصل للمستخدم."""
    calls = _fake_meta(monkeypatch, [
        ({'data': [_camp('1', 'Dubai')],
          'paging': {'next': 'https://graph.facebook.com/next-page'}}, 200),
        ({'data': [_camp('2', 'Turkey')], 'paging': {}}, 200),
    ])
    out = meta_ads.list_campaigns()
    names = [c['name'] for c in out['campaigns']]
    assert out['ok'] and names == ['Dubai', 'Turkey'], names
    assert len(calls) == 2, 'مامشيش على الصفحة التانية'
    # الصفحة التانية بمؤشرها هي، من غير باراميترز تتضارب معاه
    assert calls[1]['params'] is None


def test_archived_campaign_still_shows_and_is_flagged(monkeypatch):
    """دي الحالة اللي اتبلّغ عنها بالحرف: حملة اتأرشفت واختفت."""
    _fake_meta(monkeypatch, [
        ({'data': [
            _camp('1', 'Dubai', 'ACTIVE'),
            _camp('2', 'Turkey', 'PAUSED', eff='ARCHIVED'),
        ], 'paging': {}}, 200),
    ])
    out = meta_ads.list_campaigns()
    by_name = {c['name']: c for c in out['campaigns']}
    assert 'Turkey' in by_name, 'الحملة المؤرشفة اختفت تاني'
    assert by_name['Turkey']['archived'] is True
    assert by_name['Dubai']['archived'] is False
    # المؤرشفة تحت، والشغّالة فوق
    assert [c['name'] for c in out['campaigns']] == ['Dubai', 'Turkey']


def test_failed_first_page_is_an_error_not_an_empty_list(monkeypatch):
    """شاشة فاضية بتتقري «مفيش حملات» — وده كدب لو ميتا وقعت."""
    _fake_meta(monkeypatch, [({'error': {'message': 'boom'}}, 500)])
    out = meta_ads.list_campaigns()
    assert out['ok'] is False and out['campaigns'] == []


def test_failed_second_page_keeps_the_first(monkeypatch):
    _fake_meta(monkeypatch, [
        ({'data': [_camp('1', 'Dubai')],
          'paging': {'next': 'https://graph.facebook.com/next-page'}}, 200),
        ({'error': {'message': 'boom'}}, 500),
    ])
    out = meta_ads.list_campaigns()
    assert out['ok'] is True
    assert [c['name'] for c in out['campaigns']] == ['Dubai']


def test_a_looping_cursor_cannot_hang_the_request(monkeypatch):
    """مؤشر بيلف على نفسه = طلب مابيخلصش. السقف بيقطعه."""
    page = ({'data': [_camp('1', 'Dubai')],
             'paging': {'next': 'https://graph.facebook.com/same'}}, 200)
    calls = _fake_meta(monkeypatch, [page] * (meta_ads._MAX_PAGES + 5))
    out = meta_ads.list_campaigns()
    assert len(calls) == meta_ads._MAX_PAGES
    assert len(out['campaigns']) == 1, 'المكرر اتعدّ أكتر من مرة'


def test_the_request_actually_carries_the_status_filter(monkeypatch):
    """
    ⚠️ النسخة الأولى من الاختبار ده كانت بتدوّر على كلمة 'filtering'
    في المصدر — وعدّت وأنا مغيّر اسم المفتاح لحاجة ميتا مش بتفهمها،
    يعني كانت بتحرس الاسم مش السلوك. الفحص الوحيد اللي بيعتمد عليه:
    الباراميترز اللي اتبعتت لميتا فعلاً.
    """
    import json as _json
    calls = _fake_meta(monkeypatch, [({'data': [], 'paging': {}}, 200)])
    meta_ads.list_campaigns()
    params = calls[0]['params']
    assert 'filtering' in params,         'الفلتر اتشال — رجعنا لسلوك ميتا الافتراضي اللي بيخفي المؤرشف'
    spec = _json.loads(params['filtering'])
    assert spec[0]['field'] == 'campaign.effective_status'
    assert spec[0]['operator'] == 'IN'
    assert 'ARCHIVED' in spec[0]['value'] and 'DELETED' in spec[0]['value']
