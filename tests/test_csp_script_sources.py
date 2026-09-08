"""
مصادر السكربتات في الـCSP — الصارم يفضل صارم.

المشكلة اللي بتحلها
───────────────────
`script-src` على **كل** الصفحات كان بيسمح بـ`unpkg.com`. وunpkg
بيقدّم أي حزمة npm موجودة، فحقن زي:

    <script src="https://unpkg.com/<أي-حاجة>"></script>

كان بيعدّي من الـCSP وينفّذ. وده بيلغي نص فايدة الشغل اللي اتعمل
عشان `'unsafe-inline'` تتشال من `/admin`: الحقن كان لسه بيقدر
يجيب كود من بره.

وunpkg مكانش مستخدم على الصفحات الصارمة أصلاً — ذِكره الوحيد في
المشروع كله هو الـimportmap بتاع Three.js في `world.html`، وهي
صفحة مش صارمة. يعني كان سماح **بصفر مقابل**.

jsdelivr **لازم يفضل** على `/admin`: منه بيتحمّل `supabase-js@2`
(تسجيل الدخول نفسه) وخط أيقونات Tabler.
"""
import pytest

import app as app_mod


@pytest.fixture
def c():
    app_mod.app.config['TESTING'] = True
    return app_mod.app.test_client()


def _script_src(client, path):
    csp = client.get(path).headers.get('Content-Security-Policy', '')
    for part in csp.split('; '):
        if part.startswith('script-src'):
            return part
    return ''


STRICT = ['/admin', '/map', '/skills', '/privacy']


# ═══════════ الصفحات الصارمة ═══════════

@pytest.mark.parametrize('path', STRICT)
def test_strict_pages_do_not_allow_unpkg(c, path):
    assert 'unpkg.com' not in _script_src(c, path), path


@pytest.mark.parametrize('path', STRICT)
def test_strict_pages_do_not_allow_inline_scripts(c, path):
    assert "'unsafe-inline'" not in _script_src(c, path), path


@pytest.mark.parametrize('path', STRICT)
def test_strict_pages_still_allow_jsdelivr(c, path):
    """من غيره تسجيل الدخول بيقف — supabase-js بيتحمّل منه."""
    assert 'https://cdn.jsdelivr.net' in _script_src(c, path), path


def test_no_page_allows_unsafe_eval(c):
    for path in STRICT + ['/world']:
        assert "'unsafe-eval'" not in _script_src(c, path), path


# ═══════════ الصفحة المش صارمة ═══════════

def test_world_keeps_unpkg_for_threejs(c):
    """`world.html` فيه importmap بيجيب Three.js من unpkg — شيله بيكسر اللعبة."""
    src = _script_src(c, '/world')
    assert 'unpkg.com' in src
    assert "'unsafe-inline'" in src
