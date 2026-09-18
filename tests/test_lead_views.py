"""
مين فتح العميل وإمتى.

**المشكلة اللي بيحلها:**
عميل جديد يدخل ومحدش يفتحه = مشكلة **توزيع**.
عميل اتفتح ٥ مرات ومحصلش اتصال = مشكلة **متابعة**.
الاتنين شكلهم واحد في الأرقام القديمة (صفر حركة)، ومكانش فيه
طريقة تفرّق بينهم.

⚠️ ولأنه سجل على ناس حقيقيين، فيه خطوط حمرا مكتوبة كاختبارات تحت.
"""

import ast
from tests._server_src import server_src  # noqa: E402


def _src():
    return server_src()


def _fn(name):
    for node in ast.walk(ast.parse(_src())):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return ast.unparse(node)
    return None


def test_view_is_recorded_on_open():
    body = _fn('get_lead')
    assert body and '_record_lead_view' in body


def test_viewer_does_not_see_their_own_visit():
    """
    القراءة قبل الكتابة. لو اتعكسوا، الموظف بيشوف نفسه في القايمة
    كل مرة يفتح — والقايمة تبقى بتقول له اللي هو عارفه.
    """
    body = _fn('get_lead')
    assert body.index('_lead_views(') < body.index('_record_lead_view(')


def test_close_visits_are_merged():
    """
    الموظف بيفتح ويقفل ويرجع وهو بيشتغل على نفس العميل. من غير
    دمج، جلسة شغل واحدة بتبان ١٢ فتحة والسجل يبقى ضوضاء —
    وسجل ضوضاء محدش بيفتحه.
    """
    body = _fn('_record_lead_view')
    assert '_VIEW_DEDUPE_MIN' in body and 'view_count' in body


def test_failure_never_blocks_opening_the_lead():
    """
    ⚠️ خط أحمر: ده سجل مساعد، مش شرط للشغل. لو التسجيل فشل
    المفروض الموظف يفتح العميل عادي.
    """
    body = _fn('_record_lead_view')
    assert 'except Exception' in body
    assert 'raise' not in body


def test_failure_is_logged_not_swallowed():
    """«السجل فاضي» لازم يبقى سؤال ليه إجابة في اللوج."""
    assert 'logger.warning' in _fn('_record_lead_view')
    assert 'logger.warning' in _fn('_lead_views')


def test_opening_earns_nothing():
    """
    ⚠️ **أهم خط أحمر.** الفتحة ممنوع تدّي XP ولا كوينز ولا تتحسب
    حركة. لو اتحسبت، أسرع طريقة يبقى الموظف شاطر إنه يفتح ويقفل —
    وساعتها الرقم يقيس الفتح مش الشغل، والنظام كله يبقى بيكافئ
    التمثيل.
    """
    body = _fn('_record_lead_view')
    for forbidden in ('award_xp', 'actions_log', 'increment_employee_counter',
                      'syb_coins', 'total_xp'):
        assert forbidden not in body, f'الفتحة بقت بتكسّب: {forbidden}'


def test_view_log_respects_lead_permissions():
    """
    السجل بيترجع جوّه `get_lead` اللي محميّ بـ`lead_guard`. يعني
    مندوب مايقدرش يشوف مين فتح ليد مش بتاعه — من غير ما نضيف
    فحص صلاحية تاني ممكن ينسى يتحدّث.
    """
    body = _fn('get_lead')
    assert body.index('lead_guard') < body.index('_lead_views(')


def test_table_exists():
    schema = open('schema_local.sql', encoding='utf-8').read()
    assert 'CREATE TABLE IF NOT EXISTS lead_views' in schema
    assert 'idx_lead_views_lead' in schema


def test_ui_says_a_view_is_not_a_followup(admin_ui_src):
    """
    «٣ ناس فتحوه» مش معناها إن حد كلّمه. الواجهة لازم تقول كده
    صراحةً — رقم من غير سياق بيتقرا غلط ويتبني عليه قرار غلط.
    """
    html = admin_ui_src()
    assert 'renderLeadViews' in html
    assert 'الفتح مش متابعة' in html
