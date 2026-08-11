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

import os
import re

import pytest


def test_asset_appends_a_version():
    from app import asset
    out = asset('/static/css/tokens.css')
    assert re.match(r'^/static/css/tokens\.css\?v=\w+$', out), out


def test_version_changes_when_the_file_changes(tmp_path, monkeypatch):
    """ده جوهر الفايدة: النسخة بتتبع الملف، مش ذاكرة بني آدم."""
    import app as app_mod

    target = os.path.join(os.path.dirname(os.path.abspath(app_mod.__file__)),
                          'static', 'css', 'tokens.css')
    if not os.path.exists(target):
        pytest.skip('tokens.css مش موجود')

    app_mod._ASSET_VER_CACHE.clear()
    monkeypatch.setattr(app_mod, '_RELEASE_TAG', '')
    first = app_mod.asset('/static/css/tokens.css')

    # نغيّر وقت التعديل زي ما أي تحرير بيعمل
    st = os.stat(target)
    os.utime(target, (st.st_atime, st.st_mtime + 60))
    try:
        app_mod._ASSET_VER_CACHE.clear()
        second = app_mod.asset('/static/css/tokens.css')
    finally:
        os.utime(target, (st.st_atime, st.st_mtime))

    assert first != second, 'النسخة ماتغيرتش مع تغيّر الملف'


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
