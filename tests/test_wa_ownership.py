"""
مين صاحب رقم الواتساب، ومين مسموح له يرد.

**المشكلة اللي بيحلها الملف ده:**
رقم الموظف الشخصي ورقم الشركة شكلهم واحد في قاعدة البيانات. لو البوت
اتشغّل بالغلط على رقم موظف، هيرد على عملاء الموظف **باسمه** — ورد
اتقال لعميل مش بيترجع.

الحماية مش في الواجهة عن قصد: زرار مخفي في الواجهة بيتخطّى بطلب
مباشر. الفحص لازم يبقى في الخادم، والاختبارات دي بتثبّته.
"""

import ast
import io


def _messaging_src():
    return open('modules/messaging.py', encoding='utf-8').read()


def _fn(name, src=None):
    """جسم دالة بالاسم — من الشجرة مش بـgrep."""
    tree = ast.parse(src or _messaging_src())
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return ast.unparse(node)
    return None


def test_toggle_refuses_owned_numbers():
    """
    تشغيل البوت على رقم ليه صاحب لازم **يترفض في الخادم**.

    لو الاختبار ده وقع، يبقى فيه طريق لتشغيل بوت على واتساب موظف.
    """
    body = _fn('wa_account_toggle_bot')
    assert body, 'مسار تشغيل/إطفاء البوت اتشال أو اتغيّر اسمه'
    assert 'owner_employee_id' in body, (
        'التبديل مابيبصّش على صاحب الرقم — يعني البوت ممكن يتشغّل '
        'على رقم موظف')
    assert '400' in body, 'المفروض يرفض بـ400 مش يعدّي'


def test_observe_mode_never_sends():
    """
    وضع المراقبة لازم **يقرا ويحلّل بس**.

    الفحص بيتأكد إن مفيش أي `send_message` في مسار المراقبة —
    التحليل بيكتب في قاعدة البيانات، والإرسال بيوصل لعميل حقيقي.
    """
    body = _fn('_wa_refresh_analysis')
    assert body, 'دالة تحديث التحليل مش موجودة'
    for forbidden in ('send_message', 'wa_gateway'):
        assert forbidden not in body, (
            f'دالة التحليل فيها {forbidden} — المراقبة بقت بتبعت')


def test_analysis_is_throttled():
    """
    التحليل مايتنداش مع كل رسالة.

    من غير الفرملة دي، محادثة فيها ٢٠ رسالة قصيرة = ٢٠ نداء موديل
    والملخّص هو هو. التكلفة بتتضاعف والفايدة صفر.
    """
    body = _fn('_wa_refresh_analysis')
    assert 'ai_analyzed_at' in body and 'min_gap_min' in body


def test_owner_column_exists_in_schema():
    """العمود لازم يكون في السكيما — الكود اللي بيقرا عمود مش موجود بيقع."""
    schema = open('schema_local.sql', encoding='utf-8').read()
    assert 'owner_employee_id' in schema
    assert 'ai_analyzed_at' in schema


def test_default_is_observe_not_reply():
    """
    رقم متربط جديد لازم يبدأ **ساكت**.

    الافتراضي هنا مش تفضيل شكلي: رقم بيبدأ بيرد معناه إن أي رقم
    يتربط بالغلط بيبدأ يكلّم ناس على طول.
    """
    schema = open('schema_local.sql', encoding='utf-8').read()
    assert 'bot_enabled BOOLEAN NOT NULL DEFAULT false' in schema
