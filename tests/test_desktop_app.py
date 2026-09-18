"""
برنامج سطح المكتب (Electron) — المسارات والحضور.

**المشكلة اللي بيحلها:**
البرنامج بيتبني مرة وبيتوزّع على أجهزة الفريق. لو فيه مسار ميت في
القايمة، مش هيتصلّح غير بنسخة جديدة يتنصّبها كل واحد — يعني الغلطة
بتعيش شهور. الاختبارات دي بتمسك ده **قبل البناء** مش بعده.
"""

import ast
import re
from tests._server_src import server_src  # noqa: E402


def _main_js():
    return open('apps/desktop/main.js', encoding='utf-8').read()


def _desktop_routes():
    """
    كل مسار البرنامج بيوديك له — من القايمة **ومن اللانشر**.

    ⚠️ أول نسخة من الفحص ده بصّت على `main.js` بس، ونفس المسار
    الميت كان لسه موجود في `launcher.html` (الشاشة اللي بتفتح
    أول ما البرنامج يشتغل). حارس بيبص على نص المكان بيدّي
    طمأنينة مش حماية.
    """
    js = _main_js()
    html = open('apps/desktop/launcher.html', encoding='utf-8').read()
    return (set(re.findall(r"go\('(/[^']*)'\)", js))
            | set(re.findall(r'data-route="(/[^"]*)"', html)))


def _app_src():
    return server_src()


def _dead_routes():
    """
    المسارات اللي بترد 302 — يعني بتوديك لمكان تاني.

    بند في قايمة بيوديك لنفس المكان اللي إنت فيه بيخلّي اللي
    بيستخدمه يفتكر إنه ضغط غلط أو إن البرنامج واقف.
    """
    dead = set()
    for node in ast.walk(ast.parse(_app_src())):
        if not isinstance(node, ast.FunctionDef):
            continue
        body = ast.unparse(node)
        if 'status=302' not in body:
            continue
        for d in node.decorator_list:
            src = ast.unparse(d)
            m = re.search(r"route\('(/[^']*)'", src)
            if m:
                dead.add(m.group(1))
    return dead


def test_desktop_menu_has_no_dead_routes():
    """
    ⚠️ `/agent` فضل في القايمة شهور بعد ما اتلغى. اللي يدوس عليه
    بيروح `/admin` — نفس المكان اللي جاي منه.
    """
    dead = _desktop_routes() & _dead_routes()
    assert not dead, f'مسارات ميتة في قايمة البرنامج: {sorted(dead)}'


def test_desktop_routes_exist_on_the_server():
    """كل مسار في القايمة لازم يكون موجود فعلاً في `app.py`."""
    src = _app_src()
    missing = [r for r in _desktop_routes() if f"@app.route('{r}')" not in src]
    assert not missing, f'مسارات مش موجودة على السيرفر: {sorted(missing)}'


def test_no_hidden_window_claiming_auto_checkin():
    """
    ⚠️ كانت فيه نافذة خفية بتفتح صفحة وتستنى دقيقتين «عشان تسجيل
    الحضور التلقائي». **مافيش أي كود تسجيل تلقائي في الصفحة.**

    والتعليق كان أخطر من الكود: بيقول إن فيه ميزة شغّالة وهي مش
    موجودة، فحد ممكن يعتمد عليها ويفتكر إن حضوره اتسجّل.
    """
    js = _main_js()
    assert 'الحضور التلقائي\n' not in js or 'اتشالت' in js
    assert "bg.loadURL" not in js, 'النافذة الخفية رجعت'


def test_checkin_never_blocks_on_location(admin_ui_src):
    """
    الموقع مساعد مش شرط. الكمبيوتر المكتبي مافيهوش GPS، فانتظار
    قراءة مش هتيجي بيخلّي الزرار يبان واقف.
    """
    html = admin_ui_src()
    i = html.index('async function doCheckin')
    body = html[i:i + 1800]
    assert 'timeout: 3000' in body, 'المهلة لسه طويلة على جهاز مفيهوش GPS'
    assert 'send({})' in body, 'فشل الموقع بقى بيمنع تسجيل الحضور'


def test_checkin_cannot_fire_twice(admin_ui_src):
    """
    بعض المتصفحات بتنده النجاح والفشل مع بعض. من غير الحارس ده،
    الموظف بيسجّل حضورين والسيرفر بيرفض التاني برسالة محيّرة.
    """
    html = admin_ui_src()
    i = html.index('async function doCheckin')
    assert 'sent = false' in html[i:i + 1800]


def test_location_requirement_is_off_by_default():
    """
    ⚠️ لو اتشغّل من غير ما إحداثيات المكتب تتظبط، الفريق كله
    مايقدرش يسجّل حضور — والرسالة بتقول «فعّل الموقع» وهي مش
    المشكلة.
    """
    env = open('env.example', encoding='utf-8').read()
    assert 'REQUIRE_GPS_CHECKIN=false' in env


def test_home_button_is_not_a_dead_link(admin_ui_src):
    """
    ⚠️ زرار «الرئيسية» كان `href="/"`. بعد ما صفحة الهبوط اتقفلت
    بقى `/` مايوديش لحاجة — فالزرار بيرجّعك لنفس مكانك.

    زرار بيبان شغّال ومابيعملش حاجة أسوأ من زرار مش موجود: بيخلّي
    اللي بيستخدمه يفتكر إن البرنامج واقف.
    """
    html = open('templates/admin.html', encoding='utf-8').read()
    i = html.index('id="home-btn"')
    tag = html[i - 200:i + 200]
    assert 'href="/"' not in tag, 'الزرار رجع يشاور على الجذر الميت'
    # ⚠️ `goHome` مابقاش في الوسم — الوسم بقى `data-h-click="N"`
    # والنداء في `handlers-generated.js`. الفحص على كود الصفحة كله.
    assert 'goHome' in admin_ui_src(), 'نداء goHome اتشال'


def test_home_button_hidden_outside_the_desktop_app(admin_ui_src):
    """
    في المتصفح مفيش «رئيسية» يروحها — فالزرار بيختفي بدل ما
    يبان ومايعملش حاجة.
    """
    html = open('templates/admin.html', encoding='utf-8').read()
    i = html.index('id="home-btn"')
    assert 'style="display:none' in html[i:i + 300]
    # ⚠️ الفحص كان بيدوّر على `window.alsaeb` في الـ١٢٠٠ حرف اللي بعد
    # الزرار — يعني بيفترض إن `goHome` مكتوبة inline جنبه. الدالة
    # اتنقلت لـ`static/js/inline/admin-03.js` عشان الـCSP، فالمسافة
    # بقت بلا معنى. اللي المفروض يتفحص إن **الشرط موجود في كود الصفحة**
    # مش إنه على بُعد كذا حرف من الوسم.
    assert 'window.alsaeb' in admin_ui_src(), \
        'شرط إخفاء زرار الرئيسية خارج تطبيق الديسكتوب اتشال'


def test_launcher_bridge_exists():
    """
    الزرار بينده `window.alsaeb.goLauncher` — لازم يكون متاح فعلاً
    من preload، وإلا الزرار يبان في البرنامج ومايعملش حاجة.
    """
    pre = open('apps/desktop/preload.js', encoding='utf-8').read()
    assert 'goLauncher' in pre
    js = _main_js()
    assert "ipcMain.handle('go-launcher'" in js, 'مفيش معالج للنداء'
