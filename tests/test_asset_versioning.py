"""
ترقيم نسخ الملفات الثابتة.

⚠️ الـ`?v=` كان بيتكتب **بالإيد**: `v=1, v=2, v=3, v=5, v=hc1,
v=emp1` — وسبعة ملفات من غير أي نسخة خالص.

ومع قاعدة الكاش في `add_security_headers` الخطأ ده مكلّف:
  • عليه `?v=` → `immutable, max-age=31536000` (**سنة**)
  • من غيره   → `max-age=0` (طلب تحقق في كل تحميل صفحة)

يعني تعديل ملف ونسيان بمب الرقم = المستخدم متعلّق على النسخة
القديمة سنة كاملة. والملفات اللي من غير نسخة بتدفع طلب زيادة في
كل مرة. الاتنين نتيجة إن الرقم بيتكتب بإيد بني آدم.

`asset()` بيشتق النسخة من وقت تعديل الملف — بتتغير لوحدها.
"""

import re


def test_asset_appends_a_version():
    from app import asset
    out = asset('/static/css/tokens.css')
    assert re.match(r'^/static/css/tokens\.css\?v=\w+$', out), out


def test_version_changes_when_the_file_changes(monkeypatch):
    """
    ده جوهر الفايدة: النسخة بتتبع الملف، مش ذاكرة بني آدم.

    بنزوّر `getmtime` بدل ما نلمس الملف فعلاً: الاختبار بيجري جوه
    كونتينر بمستخدم مش مالك الملفات، فـ`os.utime` بترمي
    `Operation not permitted` — وده يخلّي الاختبار يفشل لسبب مالوش
    علاقة باللي بنقيسه.
    """
    import app as app_mod
    monkeypatch.setattr(app_mod, '_RELEASE_TAG', '')

    fake_mtime = [1000.0]
    monkeypatch.setattr(app_mod.os.path, 'getmtime',
                        lambda _p: fake_mtime[0])

    app_mod._ASSET_VER_CACHE.clear()
    first = app_mod.asset('/static/css/tokens.css')

    fake_mtime[0] = 2000.0          # زي ما أي تحرير بيعمل
    app_mod._ASSET_VER_CACHE.clear()
    second = app_mod.asset('/static/css/tokens.css')

    assert first != second, 'النسخة ماتغيرتش مع تغيّر الملف'
    assert first.endswith('=1000') and second.endswith('=2000')


def test_version_is_cached_between_calls(monkeypatch):
    """`stat` لكل ملف في كل رسمة صفحة مصرف مالوش لزوم."""
    import app as app_mod
    monkeypatch.setattr(app_mod, '_RELEASE_TAG', '')
    calls = []
    monkeypatch.setattr(app_mod.os.path, 'getmtime',
                        lambda p: calls.append(p) or 1234.0)
    app_mod._ASSET_VER_CACHE.clear()
    app_mod.asset('/static/css/tokens.css')
    app_mod.asset('/static/css/tokens.css')
    assert len(calls) == 1, f'قرا وقت التعديل {len(calls)} مرة بدل مرة'


def test_release_tag_wins_when_set(monkeypatch):
    """في الإنتاج قيمة واحدة لكل إصدار أرخص من `stat` لكل ملف."""
    import app as app_mod
    monkeypatch.setattr(app_mod, '_RELEASE_TAG', 'abc123')
    assert app_mod.asset('/static/x.css') == '/static/x.css?v=abc123'


def test_missing_file_does_not_raise(monkeypatch):
    """ملف مش موجود مايوقّعش رسم الصفحة كلها."""
    import app as app_mod
    app_mod._ASSET_VER_CACHE.clear()
    monkeypatch.setattr(app_mod, '_RELEASE_TAG', '')
    assert app_mod.asset('/static/nope/missing.css').startswith(
        '/static/nope/missing.css?v=')


# ─── القالب ──────────────────────────────────────────────────────

def _admin_html():
    from pathlib import Path
    return (Path(__file__).resolve().parent.parent
            / 'templates' / 'admin.html').read_text(encoding='utf-8')


def test_no_hand_written_versions_left_in_the_template():
    """
    ⚠️ الحارس ضد الرجوع.

    أي `href="/static/x.css?v=3"` جديد هيفشل هنا ويتوجّه لـ`asset()`.
    """
    src = _admin_html()
    offenders = re.findall(r'(?:href|src)="/static/[^"]*\?v=[^"]*"', src)
    assert not offenders, (
        'فيه نسخ مكتوبة بالإيد — استخدم {{ asset(\'/static/…\') }}:\n  '
        + '\n  '.join(offenders)
    )


def test_no_unversioned_static_assets_left():
    """
    الملفات من غير نسخة بتاخد `max-age=0` — طلب تحقق في كل تحميل.

    `sw.js` و`manifest.json` مستثنيين عن قصد: الـservice worker
    المخزّن بيقفل التحديثات على المستخدم للأبد، فلازم يفضلوا
    `no-store` من غير نسخة.
    """
    src = _admin_html()
    raw = re.findall(r'(?:href|src)="(/static/[^"?]+)"', src)
    allowed = {'/static/sw.js', '/static/manifest.json'}
    offenders = [p for p in raw if p not in allowed]
    assert not offenders, (
        'ملفات ثابتة من غير نسخة — هتتطلب في كل تحميل صفحة:\n  '
        + '\n  '.join(sorted(set(offenders)))
    )


def test_rendered_page_has_real_versions(client, fake_supabase):
    """الجيني اتنفّذ فعلاً — مش سايب `{{ asset(...) }}` كنص."""
    res = client.get('/admin')
    body = res.get_data(as_text=True)
    assert '{{ asset(' not in body, 'الـtemplate tag اتقدّم كنص خام'
    assert re.search(r'/static/css/tokens\.css\?v=\w+', body)


# ══════════════════════════════════════════════════════════════
#  ختم النسخة — /api/build
# ══════════════════════════════════════════════════════════════
#
# ⚠️ الختم كان مشتق من **ملف واحد** (`01-config-supabase.js`).
#
# اتقاس على الإنتاج (٢٣ سبتمبر ٢٠٢٦): اتنشرت تلات إصلاحات في
# `04-` و`05-` و`06-`. الملفات وصلت فعلاً، بس `01-` ماتغيّرش —
# فالختم فضل زي ما هو، وكل تبويب مفتوح فضل يقول «انت على أحدث
# نسخة» وهو شغّال على الكود القديم.
#
# يعني الحارس كان بيفشل في **نفس السيناريو اللي اتعمل عشانه**،
# وبيفشل في صمت.

def _stamp():
    import app as app_module
    app_module._BUILD_STAMP = None          # الكاش لكل عملية
    return app_module._build_stamp()


def test_stamp_follows_a_file_that_is_not_the_first_one(monkeypatch):
    """
    الفحص الحقيقي: عدّل ملف **غير** `01-config-supabase.js`
    ولازم الختم يتغيّر. ده اللي كان بيقع.
    """
    import os
    import app as app_module

    before = _stamp()
    real = os.path.getmtime

    target = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'static', 'js', 'app', '06-accounts-integrations.js')

    def fake(p):
        if os.path.abspath(p) == os.path.abspath(target):
            # A worktree can retain this file's timestamp from an older checkout.
            # Simulate an edit after the current build, not after that old timestamp.
            return max(real(p), int(before)) + 5000
        return real(p)

    monkeypatch.setattr(app_module.os.path, 'getmtime', fake)
    after = _stamp()
    assert after != before, (
        'الختم مابيتحركش مع ملفات الواجهة — أي نشر مايلمسش '
        'الملف الأول هيفضل مستخبّي عن كل تبويب مفتوح')
    assert int(after) > int(before)


def test_stamp_is_a_plain_number(client, fake_supabase):
    res = client.get('/api/build')
    assert res.status_code == 200
    body = res.get_json()
    assert str(body['build']).isdigit(), body


def test_page_and_endpoint_report_the_same_stamp(client, fake_supabase):
    """
    ⚠️⚠️ **العطل اللي حصل فعلاً — والاختبار ده هو اللي كان ناقص.**

    الواجهة بتقارن رقمها برقم `/api/build`. لو الاتنين من مصدرين
    مختلفين، مايتساووش **أبدًا**، وشريط «فيه نسخة جديدة» بيفضل
    يطلع كل ٥ دقايق ومع كل رجوع للتبويب — حتى بعد التحديث.

    ده حصل بالظبط لما اتغيّر السيرفر لوحده: الصفحة كانت لسه بتقرا
    `?v=` بتاع `01-config-supabase.js` والسيرفر بقى بيحسب من كل
    الملفات. المستخدم شاف «تحديث» كل شوية من غير أي سبب.

    الاختبار ده بيقفل الباب: الرقمين لازم يطلعوا من نفس المصدر.
    """
    import re
    page = client.get('/admin').get_data(as_text=True)
    m = re.search(r'<html[^>]*\sdata-build="([^"]+)"', page)
    assert m, 'القالب مش بيكتب data-build — الواجهة مش هتعرف نسختها'
    in_page = m.group(1)

    from_api = str(client.get('/api/build').get_json()['build'])
    assert in_page == from_api, (
        'الصفحة بتقول %s والمسار بيقول %s — الشريط هيفضل يطلع للأبد'
        % (in_page, from_api))


def test_frontend_reads_the_stamp_from_the_page():
    """الواجهة لازم تقرا من `data-build`، مش من `?v=` بتاع ملف."""
    src = open('static/js/app/01-config-supabase.js', encoding='utf-8').read()
    fn = src[src.index('function _readMyBuild'):]
    fn = fn[:fn.index('\n}\n') + 3]
    assert 'data-build' in fn, '_readMyBuild رجع يقرا من مصدر تاني'
    assert '/static/js/app/01-' not in fn, (
        'رجع يقرا `?v=` بتاع ملف واحد — ده اللي سبّب الإنذار المتكرر')
