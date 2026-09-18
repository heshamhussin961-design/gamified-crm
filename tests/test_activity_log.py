"""
سجل النشاط: مين عمل إيه وامتى.

**السياق:**
حسين سأل «عمر دخل عمل إيه بالظبط؟» ومكانش فيه إجابة — النظام
مابيتبعش الطلبات لكل موظف. أقصى اللي طلعناه كان ٧ صفوف من
`rate_limit_log` (بيسجّل المسارات المحدودة بمعدّل بس).

⚠️ **وطلب صراحةً إنه يظهر لحسابه هو بس** — عشان كده الصلاحية
`owner` مش `admin`. الأدمن بيشوف بيانات العملاء، لكن «مين بيراقب
مين» قرار مالك النظام لوحده.
"""

import re

import app as app_module
from tests._server_src import server_src  # noqa: E402


def _src():
    return server_src()


# ─── الصلاحية ─────────────────────────────────────────────────────

def test_activity_endpoints_are_owner_only():
    """
    ⚠️ أهم اختبار في الملف. لو الأدمن قدر يفتح السجل، بيبقى شايف
    حركة زمايله كلها — وده اللي حسين طلب صراحةً إنه مايحصلش.
    """
    src = _src()
    for route in ("/api/admin/activity'", "/api/admin/activity/sessions/<employee_id>'"):
        i = src.index(route)
        block = src[i:i + 260]
        assert "@check_role(['owner'])" in block, f'{route} مش مقصور على المالك'
        assert "'admin'" not in block.split('def ')[0], f'{route} فيه admin'


def test_owner_role_is_not_aliased_to_admin_here():
    """
    `ROLE_ALIASES` في core بتخلّي الـowner يورث صلاحيات الأدمن —
    الاتجاه ده مطلوب. الممنوع العكس: إن أدمن يعدّي كـowner.
    """
    import core
    aliases = getattr(core, 'ROLE_ALIASES', {})
    assert 'owner' not in (aliases.get('admin') or []), \
        'الأدمن بقى بيورث صلاحيات المالك — السجل بقى مكشوف'


# ─── فلتر الضجيج ──────────────────────────────────────────────────

def test_polling_endpoints_are_excluded():
    """
    من غير الفلتر ده، ٧٠٪ من الصفوف بتبقى «التطبيق بيسأل هل فيه
    جديد» — ضجيج بيغرق النشاط الحقيقي ويضخّم الجدول.
    """
    deny = app_module._ACT_DENY
    for noisy in ('/api/my/notifications', '/api/admin/online-users/presence',
                  '/api/heartbeat', '/api/keepalive', '/api/_clientlog'):
        assert deny.search(noisy), f'{noisy} مش متستثنى'


def test_real_work_is_not_excluded():
    """⚠️ الفلتر لو وسّع أوي، بيخفي الشغل الحقيقي — وساعتها السجل بيكدب."""
    deny = app_module._ACT_DENY
    for real in ('/api/leads', '/api/leads/abc-123', '/api/actions/call',
                 '/api/actions/whatsapp', '/api/attendance/checkin',
                 '/api/admin/employees', '/api/transactions'):
        assert not deny.search(real), f'{real} اتستثنى بالغلط'


# ─── الأمان التشغيلي ──────────────────────────────────────────────

def test_recording_runs_off_the_request_thread():
    """
    الهوك بيشتغل على **كل** طلب موثّق. كتابة متزامنة في القاعدة
    معناها إن كل نداء في النظام بيستنى كتابة زيادة — يعني بطّأنا
    الفريق كله عشان نراقبه.
    """
    src = _src()
    i = src.index('def _activity_record')
    assert 'threading.Thread' in src[i:i + 900], 'التسجيل بيتم على خيط الطلب'


def _func_body(name):
    """
    جسم الدالة لحد أول سطر تاني على الهامش — مش شريحة بعدد حروف.

    ⚠️ نسخة قبل كده كانت بتدوّر على `\\ndef ` و`\\n@app.` بس، فلما
    اتحطّ ثابت على مستوى الملف بعد الدالة (`_PRIVATE_IP`) الجسم
    امتدّ عليه والاختبار وقع. أي سطر مش مُزاح = الدالة خلصت.

    ⚠️ والتعليق على الهامش نهاية برضه — نسخة استثنته، فلما اتكتب
    تعليق قبل `_GEO_URL` امتدّ الجسم عليه ووقع بنفس الطريقة.
    """
    src = _src()
    i = src.index(f'def {name}')
    rest = src[i:]
    m = re.search(r'\n(?=\S)', rest[rest.index('\n'):])
    return rest[:rest.index('\n') + m.start()] if m else rest


def test_recording_failure_cannot_break_the_request():
    """
    سجل مراقبة بيكسّر الشغل اللي بيراقبه = عطل أسوأ من اللي بيحله.

    ⚠️ النسخة الأولى من الاختبار ده أخدت شريحة ٩٠٠ حرف — وعدّت على
    الدالة اللي بعدها فوقعت. الحدود بتتقرا من الكود مش بالعد.
    """
    block = _func_body('_activity_record')
    assert 'except Exception' in block
    assert block.rstrip().endswith('return response')


def test_disabled_under_testing():
    """
    المسجّل بيكتب على كل طلب موثّق وبيشارك عميل القاعدة الوهمي في
    الاختبارات — فأي اختبار بيعدّ عمليات الكتابة كان بيلاقي صف زيادة.
    (وقع فعلاً في `test_push_subscribe_web` و`_native`.)
    """
    block = _func_body('_activity_record')
    assert "config.get('TESTING')" in block


def test_unauthenticated_requests_are_not_logged():
    """
    طلب من غير مستخدم مالوش صاحب — تسجيله بيلوّث السجل بصفوف يتيمة.

    ⚠️ الاختبار ده كان بياخد شريحة ٤٠٠ حرف، وأول ما اتضاف تعليق فوق
    الشرط اتدفع برّا الشريحة والاختبار وقع من غير أي عطل حقيقي.
    ده تالت اختبار في نفس الملف يقع لنفس السبب — القياس بالحروف
    بيربط الاختبار بشكل الكود مش بسلوكه.
    """
    block = _func_body('_activity_record')
    assert 'if not uid' in block
    assert 'return response' in block


# ─── سياسة الاحتفاظ ───────────────────────────────────────────────

def test_retention_function_exists():
    """من غيرها الجدول بينمو للأبد — ~٦٠ ألف صف في الشهر."""
    sql = open('migrations/2026_08_15_activity_log.sql', encoding='utf-8').read()
    assert 'prune_activity_log' in sql
    assert re.search(r'DELETE FROM activity_log\s+WHERE created_at <', sql)


def test_indexes_match_the_queries():
    """
    الاستعلام الأساسي «نشاط موظف مرتّب بالوقت». من غير الفهرس
    المركّب، كل فتحة للشاشة بتمسح الجدول كله.
    """
    sql = open('migrations/2026_08_15_activity_log.sql', encoding='utf-8').read()
    assert 'idx_activity_emp_time' in sql
    assert '(employee_id, created_at DESC)' in sql
