"""
صفحة الهبوط.

⚠️ كان فيه **صفحتين هبوط**: واحدة مكتوبة HTML جوّه `app.py` على `/`
(بوابة روابط داخلية بألوان دهبية قديمة)، وواحدة تسويقية كاملة على
`/landing`. يعني أول انطباع لأي زائر كان الصفحة الغلط.

الاختبارات دي بتمنع رجوع الصفحة التانية.
"""

import os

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
    assert 'AL SAEB' in body
    assert 'data-i18n' in body


def test_old_portal_page_is_gone():
    """
    ⚠️ صفحة هبوط مكتوبة HTML جوّه بايثون بتفضل تتنسى لما الهوية
    تتغيّر — والزائر يشوف نسخة قديمة من البراند. البوابة القديمة
    كانت لسه بالألوان الدهبية بعد ما النظام كله بقى أزرق.

    الصفحات الخدمية المتضمّنة (Swagger مثلاً) مالهاش علاقة.
    """
    src = open(os.path.join(ROOT, 'app.py'), encoding='utf-8').read()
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
