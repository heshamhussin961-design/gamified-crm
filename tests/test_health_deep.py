"""
الفحص العميق لازم يمسك انحراف سكيما PostgREST.

المشكلة اللي بتحلها
───────────────────
PostgREST بيحتفظ بنسخة من السكيما في الذاكرة. جدول جديد بيتعمل في
Postgres **مايظهرش** ليه لحد ما حد يقوله يحدّث — وبيرجّع **404**،
بينما الجداول القديمة شغّالة عادي.

⚠️ حصل فعلاً على الإنتاج (١٠ سبتمبر ٢٠٢٦): `agent_runs` رجّع 404
ليوم كامل. جدول قياس الوكيل فضل فاضي، والقراءة اتفسّرت «محدش
بيستخدم الوكيل» — والحقيقة إن التسجيل نفسه هو اللي كان مكسور.

قراءة غلط أخطر من عطل واضح: بتوديك تشتغل على مشكلة مش موجودة.

الفحص كان بيشوف `employees` بس — أقدم جدول في النظام — فكان بيقول
«سليم» والنص التاني مكسور.
"""
import app as app_mod


def test_deep_health_checks_more_than_one_table():
    """⚠️ جدول واحد مش فحص: القديم بيفضل شغّال والجديد بيقع."""
    assert len(app_mod._HEALTH_TABLES) >= 4, \
        'الفحص العميق بيشوف جداول قليلة — انحراف السكيما هيعدّي'
    assert 'agent_runs' in app_mod._HEALTH_TABLES, \
        'الجدول اللي وقع فعلاً مش متفحوص'


def test_deep_health_ok_when_tables_answer(client, fake_supabase):
    r = client.get('/api/health/deep')
    assert r.status_code == 200
    assert r.get_json()['db'] == 'up'


def test_deep_health_fails_when_a_table_is_missing(client, monkeypatch):
    """⚠️ لازم يرجّع 503 عشان المراقب الخارجي يصحّى — مش 200 بتحذير."""
    def boom(name, *a, **k):
        if name == 'agent_runs':
            raise RuntimeError('404 Not Found')
        return _orig(name, *a, **k)

    _orig = app_mod.db.table
    monkeypatch.setattr(app_mod.db, 'table', boom)
    r = client.get('/api/health/deep')
    assert r.status_code == 503
    body = r.get_json()
    assert any(b['table'] == 'agent_runs' for b in body['broken_tables'])
    assert 'reload schema' in body['hint'], \
        'الرد مابيقولش إزاي يتصلّح — اللي هيقراه الساعة ٣ الفجر محتاج الخطوة'
