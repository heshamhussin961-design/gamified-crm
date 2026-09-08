"""
تراجع بدل «هل أنت متأكد؟».

المشكلة اللي بتحلها
───────────────────
في الواجهة كان فيه ٤٠ نداء لـ`confirm()` الأصلي و**صفر** تراجع في
النظام كله.

`confirm()` نافذة نظام: شكلها وحش على الموبايل، بتقفل الصفحة، ومش
قابلة للتنسيق ولا الترجمة. وأهم من الشكل إنها **ضغطة زيادة على كل
عملية صح** عشان تحمي من الغلط النادر — والموظف بيدوس «تمام» من غير
ما يقرا، فأول ما يغلط بجد بيدوس بنفس السرعة.

الطريقة الجديدة: الفعل بيحصل في الواجهة على طول والنداء الحقيقي
بيتأجّل. «تراجع» بيلغي النداء **قبل** ما يحصل، فمفيش حاجة محتاجة
استرجاع من السيرفر.

⚠️ الخط الفاصل مقصود: الأفعال **الفردية** بقت تراجع، والأفعال
**الجَماعية** (حذف ٥٠ ليد) والنظامية (تحديث كل الأجهزة، تنظيف
القاعدة) لسه بتأكيد — دي مخاطرها أعلى من إن مهلة ٦ ثواني تغطيها.
"""
import io
import os
import re

import pytest

UNDO_SRC = os.path.join('static', 'js', 'undo-toast.js')
APP_PARTS = [
    os.path.join('static', 'js', 'app', f)
    for f in sorted(os.listdir(os.path.join('static', 'js', 'app')))
    if f.endswith('.js')
]

# الدوال اللي اتحوّلت للتراجع
CONVERTED = [
    'deleteLead', 'deleteLeadNote', 'deleteDocument', 'deleteES',
    'deleteListing', 'deleteOwner', 'deleteTransaction', 'deleteOffplan',
    'deleteCustomField', 'deleteRotation',
]


@pytest.fixture
def undo_src():
    with open(UNDO_SRC, encoding='utf-8') as fh:
        return fh.read()


@pytest.fixture
def app_src():
    out = []
    for p in APP_PARTS:
        with open(p, encoding='utf-8') as fh:
            out.append(fh.read())
    return '\n'.join(out)


# ═══════════ الآلية موجودة ═══════════

def test_undo_module_exists_and_is_loaded(admin_ui_src):
    assert os.path.exists(UNDO_SRC)
    assert 'undo-toast.js' in admin_ui_src()


def test_exposes_undo_action(undo_src):
    assert 'window.undoAction' in undo_src


def test_action_is_deferred_not_reversed(undo_src):
    """
    الفعل الحقيقي بيتأجّل ويتلغى — مش بيتنفّذ وبعدين يترجع.
    ده اللي بيخلّي الميزة شغّالة من غير أي مسار استرجاع في السيرفر.
    """
    assert 'setTimeout' in undo_src
    assert 'clearTimeout' in undo_src


def test_pending_actions_are_flushed_when_the_page_hides(undo_src):
    """
    ⚠️ لو المستخدم قفل التاب والمهلة شغّالة، الفعل كان هيضيع في صمت:
    الموظف شايف إنه اتمسح والسيرفر مايعرفش حاجة.
    """
    assert 'pagehide' in undo_src
    assert 'visibilitychange' in undo_src
    assert 'flushAll' in undo_src


# ═══════════ الأفعال الفردية اتحوّلت ═══════════

@pytest.mark.parametrize('fn', CONVERTED)
def test_single_delete_uses_undo_not_confirm(app_src, fn):
    """كل دالة من دول لازم تستخدم `undoAction` ومفيهاش `confirm`."""
    m = re.search(
        r'async function %s\s*\([^)]*\)\s*\{(.*?)\n\}' % re.escape(fn),
        app_src, re.S)
    assert m, 'مالقيناش الدالة %s' % fn
    body = m.group(1)
    assert 'undoAction' in body, '%s لسه مش بتستخدم التراجع' % fn
    assert 'confirm(' not in body, '%s لسه فيها confirm' % fn


# ═══════════ الوصولية واللمس ═══════════

def test_bar_is_announced_without_stealing_focus(undo_src):
    """
    قارئ الشاشة لازم يقرا الرسالة، من غير ما التركيز يتسرق من
    المستخدم وهو بيشتغل.
    """
    assert "'aria-live', 'polite'" in undo_src


def test_undo_button_is_touch_sized():
    """
    الزرار ده بيتضغط تحت ضغط وقت — لازم يتصاد من أول مرة.
    """
    with open(os.path.join('static', 'css', 'components.css'),
                 encoding='utf-8') as fh:
        css = fh.read()
    m = re.search(r'\.undo-btn\s*\{(.*?)\}', css, re.S)
    assert m, 'مفيش ستايل لزرار التراجع'
    assert 'min-height: 44px' in m.group(1)


def test_respects_reduced_motion(undo_src):
    assert 'prefers-reduced-motion' in undo_src


# ═══════════ الخط الفاصل ═══════════

def test_bulk_actions_still_confirm(app_src):
    """
    ⚠️ حذف ٥٠ ليد مرة واحدة **مايتحوّلش** لتراجع بمهلة. الخطر أعلى
    من إن ٦ ثواني تغطيه، والتأكيد هنا في محله.

    الاختبار ده بيمنع «تحسين» يشيل التأكيد من الأفعال الجَماعية.
    """
    m = re.search(r'async function deleteSelectedLeads\s*\(\)\s*\{(.*?)\n\}',
                  app_src, re.S)
    assert m, 'مالقيناش deleteSelectedLeads'
    assert 'confirm(' in m.group(1), \
        'الحذف الجَماعي لازم يفضل بتأكيد — مش بمهلة تراجع'
