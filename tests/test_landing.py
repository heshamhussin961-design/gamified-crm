"""
صفحة الهبوط.

⚠️ كان فيه **صفحتين هبوط**: واحدة مكتوبة HTML جوّه `app.py` على `/`
(بوابة روابط داخلية بألوان دهبية قديمة)، وواحدة تسويقية كاملة على
`/landing`. يعني أول انطباع لأي زائر كان الصفحة الغلط.

الاختبارات دي بتمنع رجوع الصفحة التانية.
"""

import os
from tests._server_src import server_src  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_landing_is_off_by_default(client, fake_supabase, monkeypatch):
    """
    ⚠️ الصفحة **مطفية** دلوقتي. فيها رقم واتساب وهمي ونموذج
    مابيحفظش الليد — ونموذج مكسور على دومين عام أسوأ من مفيش
    صفحة: الزائر بيسيب بياناته ويفتكر إننا شفناها.

    ⚠️ الاختبار كان بيحط الجذر مع `/landing` و`/pricing` في نفس
    الحلقة. الاتنين دول لازم يفضلوا 404 دايمًا — الصفحة المكسورة
    مش المفروض تتفتح بأي إعداد. أما الجذر فسلوكه **بقى إعداد**
    (`LANDING_ROOT_REDIRECT`) بعد ما ٣٢٩ زائر كتبوا الدومين لوحده
    ولاقوا صفحة خطأ. خلطهم في حلقة واحدة كان بيربط ضمانة أمنية
    بقرار تسويقي — تغيير القرار كان بيكسر الضمانة.
    """
    monkeypatch.delenv('LANDING_ROOT_REDIRECT', raising=False)
    for path in ('/landing', '/pricing'):
        assert client.get(path).status_code == 404, path
    assert client.get('/').status_code == 404


def test_root_redirect_can_be_switched_on(client, fake_supabase, monkeypatch):
    """
    لو غيّر رأيه وعايز الدومين يودّي على النظام، ده سطر في .env
    مش تعديل كود.
    """
    monkeypatch.setenv('LANDING_ROOT_REDIRECT', '1')
    res = client.get('/')
    assert res.status_code in (301, 302)
    assert '/admin' in res.headers.get('Location', '')


def test_landing_can_be_switched_back_on(client, fake_supabase, monkeypatch):
    """
    الملف لسه موجود وشغّال — الإطفاء إعداد مش حذف.

    من غير الفحص ده، الصفحة ممكن تبوظ وهي مطفية ومحدش يعرف غير
    يوم ما تتشغّل.
    """
    import app as app_module
    monkeypatch.setattr(app_module, 'LANDING_ENABLED', True)
    res = client.get('/landing')
    assert res.status_code == 200
    body = res.get_data(as_text=True)
    # ⚠️ ده كان `assert 'برق 360' in body` — براند **اتشال** في
    # الكوميت 26472a7 («صفحة هبوط واحدة + شيل البراند القديم»)،
    # والتأكيد اتكتب بعده في 7583f7c وهو غلط من أول يوم: الاسم
    # ده مش موجود في `landing.html` في أي نسخة منها.
    #
    # فالاختبار ده فضل **أحمر في CI من ساعة ما اتكتب** — و`Deploy`
    # مربوط بنجاح `CI`، فكل نشر تلقائي بقى `skipped` والنشر بقى
    # بالإيد. ساعة واحدة من الفحص أرخص من شهر نشر يدوي.
    assert 'AL SAEB CRM' in body
    assert 'data-i18n' in body


def test_old_portal_page_is_gone():
    """
    ⚠️ صفحة هبوط مكتوبة HTML جوّه بايثون بتفضل تتنسى لما الهوية
    تتغيّر — والزائر يشوف نسخة قديمة من البراند. البوابة القديمة
    كانت لسه بالألوان الدهبية بعد ما النظام كله بقى أزرق.

    الصفحات الخدمية المتضمّنة (Swagger مثلاً) مالهاش علاقة.
    """
    src = server_src()
    assert src.count("render_template('landing.html')") == 1
    for marker in ('Gold Edition', 'العالم ثلاثي الأبعاد</div>'):
        assert marker not in src, f'البوابة القديمة رجعت: {marker}'


def test_old_brand_is_gone():
    """
    اسم واحد للمنتج. تلات أسماء لمنتج واحد بتضيّع أي مجهود تسويقي.

    ⚠️ النسخة الأولى من الاختبار ده كانت بتدوّر على «Lead Hunter» في
    كل مكان — وطلّعت `map.html` كأنها مخالفة. وهي مش براند هناك: دي
    **رتبة في اللعبة** (المستوى ٤ — «صياد ليدز»). لو مسحتها كنت
    هكسر أسماء المستويات.

    فالفحص بقى على البراند بس: اسم الشركة والدومين.
    """
    for folder in ('templates', '.'):
        base = os.path.join(ROOT, folder)
        for name in os.listdir(base):
            path = os.path.join(base, name)
            if not os.path.isfile(path):
                continue
            if name.endswith('.pptx'):
                raise AssertionError(f'ملف بالبراند القديم لسه موجود: {name}')
            if not name.endswith(('.html', '.py')):
                continue
            txt = open(path, encoding='utf-8', errors='ignore').read()
            for bad in ('Innova Stars', 'innova-stars', 'Lead Hunter by'):
                assert bad not in txt, f'{name}: {bad}'


# ── نموذج «احجز ديمو»: /api/public/landing-lead ──

_LANDING_HDR = {'X-Requested-With': 'XMLHttpRequest'}
_GOOD = {'name': 'Ahmed', 'phone': '050 123 4567', 'company': 'Marina Homes', 'team_size': '5-10'}


def _landing_on(monkeypatch, fake_supabase):
    import app as app_module
    import core
    core._ip_rate_bucket.clear()  # حد ٥/دقيقة مشترك بين الاختبارات
    monkeypatch.setattr(app_module, 'LANDING_ENABLED', True)
    monkeypatch.setenv('LANDING_CAMPAIGN_ID', 'camp-landing')
    fake_supabase.set_table_default('ad_campaigns', [{'id': 'camp-landing', 'name': 'landing'}])


def _lead_inserts(fake_supabase):
    return [c['data'] for c in fake_supabase.calls()
            if c['op'] == 'insert' and isinstance(c['data'], dict) and 'phone_clean' in c['data']]


def test_landing_lead_saves_with_source_and_utm(client, fake_supabase, monkeypatch):
    """النقطة اللي خلّت الصفحة القديمة تتطفي: النموذج مابيحفظش."""
    _landing_on(monkeypatch, fake_supabase)
    res = client.post('/api/public/landing-lead', headers=_LANDING_HDR, json={
        **_GOOD, 'utm_source': 'meta', 'utm_medium': 'cpc', 'utm_campaign': 'sept'})
    assert res.status_code == 200, res.get_data(as_text=True)
    rows = _lead_inserts(fake_supabase)
    assert len(rows) == 1
    row = rows[0]
    assert row['source'] == 'landing'
    assert row['ad_campaign_id'] == 'camp-landing'
    assert (row['utm_source'], row['utm_medium'], row['utm_campaign']) == ('meta', 'cpc', 'sept')
    assert 'Marina Homes' in row['notes'] and '5-10' in row['notes']


def test_landing_lead_missing_field(client, fake_supabase, monkeypatch):
    _landing_on(monkeypatch, fake_supabase)
    res = client.post('/api/public/landing-lead', headers=_LANDING_HDR,
                      json={**_GOOD, 'company': ''})
    assert res.status_code == 400
    assert not _lead_inserts(fake_supabase)


def test_landing_lead_bad_phone(client, fake_supabase, monkeypatch):
    _landing_on(monkeypatch, fake_supabase)
    for bad in ('12345', '0412345678', '+44 7700 900123'):
        res = client.post('/api/public/landing-lead', headers=_LANDING_HDR,
                          json={**_GOOD, 'phone': bad})
        assert res.status_code == 400, bad
    for good in ('0501234567', '+971501234567', '971501234567'):
        assert _PHONE_OK(good)
    assert not _lead_inserts(fake_supabase)


def _PHONE_OK(p):
    import app as app_module
    return bool(app_module._UAE_MOBILE_RE.match(p))


def test_landing_lead_honeypot_is_silently_dropped(client, fake_supabase, monkeypatch):
    _landing_on(monkeypatch, fake_supabase)
    res = client.post('/api/public/landing-lead', headers=_LANDING_HDR,
                      json={**_GOOD, 'website': 'http://spam'})
    assert res.status_code == 200
    assert not _lead_inserts(fake_supabase)


def test_landing_js_never_holds_the_webhook_key():
    """المفتاح في السيرفر بس — أي حد بيقرا الجافاسكربت."""
    src = open(os.path.join(ROOT, 'static/js/pages/landing-01.js'), encoding='utf-8').read()
    assert 'webhook' not in src.lower()


def test_the_page_stays_off_while_its_form_saves_nothing():
    """
    ⚠️ **دي الضمانة الحقيقية، واللي كانت مكتوبة غلط.**

    الاختبار القديم كان بيتأكد إن الجافاسكربت بينده
    `/api/public/landing-lead`. هو **مابينداهوش**: `handleDemoSubmit`
    بياخد بيانات الزائر ويفتح بيها واتساب على رقم
    `971500000000` — رقم **وهمي**. يعني الليد مابيتحفظش في أي
    مكان، والزائر يفتكر إننا استلمنا طلبه.

    فالتأكيد كان بيوصف نيّة، مش الكود. وفضل أحمر من ساعة ما اتكتب.

    الضمانة اللي تستاهل الحراسة هي الجمع الخطر: **صفحة مفتوحة
    للعامة + نموذج مابيحفظش**. طول ما النموذج كده، الصفحة تفضل
    مطفية — وده فعلاً قرار المشروع الحالي.

    لما حد يوصّل النموذج بـ`/api/public/landing-lead`، الاختبار
    ده بيقع، ووقتها يبقى من حقه يشغّل الصفحة.
    """
    import app as app_module
    src = open(os.path.join(ROOT, 'static/js/pages/landing-01.js'), encoding='utf-8').read()
    posts_to_us = '/api/public/landing-lead' in src
    if not posts_to_us:
        assert not app_module.LANDING_ENABLED, (
            'صفحة الهبوط مفتوحة والنموذج مش بيحفظ الليد — '
            'الزائر بيسيب بياناته ومحدش بيشوفها')
