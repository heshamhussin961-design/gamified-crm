"""
مؤقّت المتابعة موصّل بالواجهة.

المشكلة اللي بتحلها
───────────────────
الميزة كانت شغّالة في السيرفر و**مخفية تمامًا** عن الموظف:

  • `PATCH /api/leads/<id>/followup` موجود ومحمي وشغّال.
  • `followup-sweep` بيلف على المؤقّتات المنتهية و**بيسحب الليد**
    من الموظف ويعيّنه لواحد تاني.
  • وكلمة `followup` مكانتش موجودة **ولا مرة واحدة** في
    `static/js/` ولا في `templates/`.

يعني نظام بيسحب شغل من تحت إيد الناس من غير ما يبقى ليهم أي طريقة
يشوفوه أو يتحكموا فيه. ده مش نقص ميزة — ده عقوبة على قاعدة مش
معلن عنها.

الاختبارات دي بتقفل عيلة العطل كلها: «مسار في السيرفر مالوش أي
مستهلك في الواجهة». لو حد شال الواجهة تاني، أو شال العمود من
استعلام القايمة، الاختبار بيقع.
"""
import re

import pytest
from tests._server_src import server_fn, server_src  # noqa: E402


@pytest.fixture
def ui(admin_ui_src):
    return admin_ui_src()


@pytest.fixture
def backend():
    return server_src()


# ═══════════ الواجهة بتستهلك المسار ═══════════

def test_frontend_calls_the_followup_endpoint(ui):
    """لازم يبقى فيه نداء فعلي للمسار — مش مجرد ذِكر للكلمة."""
    assert '/followup' in ui, 'مفيش أي نداء لمسار المتابعة في الواجهة'
    assert 'setLeadFollowup' in ui


def test_frontend_has_a_place_to_show_the_timer(ui):
    assert 'ld-followup' in ui, 'مفيش حاوية لعرض المؤقّت في صفحة الليد'
    assert 'renderFollowupTimer' in ui


def test_timer_is_rendered_when_a_lead_opens(ui):
    """
    الحاوية لوحدها مش كفاية — لازم حد ينده الرسم.

    ده بالظبط شكل الباج اللي بيعدّي: ماركب موجود ومحدش بيملاه،
    فالمستخدم يشوف فراغ ومفيش أي خطأ في الكونسول.
    """
    assert re.search(r'renderFollowupTimer\s*\(\s*lead\s*\)', ui), \
        'renderFollowupTimer معرّفة بس محدش بينديها عند فتح الليد'


def test_agent_can_cancel_the_timer_not_only_set_it(ui):
    """الإلغاء جزء من التحكم — من غيره الموظف بيقدر يقيّد نفسه بس."""
    assert re.search(r'setLeadFollowup\([^)]*,\s*null\s*\)', ui)


# ═══════════ الشارة في القايمة ═══════════

def test_list_shows_a_countdown_badge(ui):
    """
    عشان الموظف يشوف اللي قرب يتسحب من غير ما يفتح كل ليد.
    """
    assert 'followupChip' in ui
    assert ui.count('followupChip(l)') >= 2, \
        'الشارة لازم تكون في الجدول والكروت — مش في واحد بس'


# ═══════════ العمود بيوصل من السيرفر ═══════════

def test_leads_list_endpoint_returns_the_deadline(backend):
    """
    ⚠️ `/api/leads` بيختار أعمدة **بالاسم** مش `*`. لو العمود مش
    مذكور، بيوصل `undefined` للواجهة والشارة بتختفي في صمت — من
    غير أي خطأ في الشبكة ولا في الكونسول.
    """
    # ⚠️ جوّه `get_leads` بالاسم، مش «أول استعلام leads في المصدر»: بعد تقسيم
    # app.py أول ظهور بقى في modules/gamification.py، والنمط كان بيجري
    # لحد ما يلاقي `count='exact'` في دالة تانية خالص.
    m = re.search(r"query = db\.table\('leads'\)\.select\((.*?)count='exact'",
                  server_fn('get_leads'), re.S)
    assert m, 'مالقيناش استعلام قايمة الليدز — الاختبار محتاج تحديث'
    # ⚠️ التعليقات بتتشال الأول. فوق العمود فيه تعليق بيشرح
    # «`followup_deadline` لازم يبقى هنا» — والاختبار كان بيلاقي الكلمة في
    # **التعليق** ويعدّي حتى لو العمود نفسه اتمسح. يعني كان أعمى عن
    # الباج اللي اتكتب عشانه بالظبط (اتجرّب: مسح العمود وسيب التعليق
    # → ٦ عدّوا). دلوقتي بيدوّر على العمود كنص بين علامات تنصيص.
    cols = '\n'.join(line.split('#', 1)[0] for line in m.group(1).split('\n'))
    assert re.search(r"'[^']*\bfollowup_deadline\b", cols), \
        'followup_deadline مش في أعمدة /api/leads — الشارة هتختفي في صمت'
