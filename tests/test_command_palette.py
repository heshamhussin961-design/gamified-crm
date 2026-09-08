"""
لوحة الأوامر (Ctrl+K).

المشكلة اللي بتحلها
───────────────────
النظام فيه ٢٧ شاشة ومفيش أي بحث شامل. عشان تدوّر على عميل برقمه
لازم تفتح الشاشة الصح الأول، تستنى تحمّل، وبعدين تكتب — وده أكتر
فعل بيتكرر في اليوم.

وفي الـSPA كلها كان فيه **مستمعين اتنين بس** للكيبورد، يعني برنامج
كله ماوس على شاشة الموظف قاعد قدامها ٨ ساعات.

الاختبارات دي بتحرس تلات حاجات بتتكسر بسهولة:
  • الأمان: اللوحة ماتبقاش باب خلفي لشاشات الدور مايشوفهاش.
  • الـCSP: مفيش `onclick` — الصفحة صارمة والزرار بيموت في صمت.
  • الاكتشاف: الاختصار لوحده = ميزة لواحد بس.
"""
import io
import os

import pytest

SRC = os.path.join('static', 'js', 'command-palette.js')


@pytest.fixture
def src():
    with open(SRC, encoding='utf-8') as fh:
        return fh.read()


# ═══════════ موجودة وموصّلة ═══════════

def test_file_exists():
    assert os.path.exists(SRC)


def test_template_loads_it(admin_ui_src):
    assert 'command-palette.js' in admin_ui_src()


def test_shortcut_is_ctrl_or_cmd_k(src):
    assert 'ctrlKey' in src and 'metaKey' in src
    assert "OPEN_KEY = 'k'" in src


# ═══════════ الأمان: مش باب خلفي ═══════════

def test_screens_are_filtered_by_role(src):
    """
    ⚠️ من غير الفلتر ده اللوحة بتبقى طريق مختصر لشاشات الموظف
    مايشوفهاش في القايمة الجانبية — تصعيد صلاحية في الواجهة.
    """
    assert 'roleAllows' in src, 'اللوحة مش بتفلتر الشاشات بالدور'


def test_user_content_is_escaped(src):
    """
    أسماء وأرقام العملاء بتتحط في `innerHTML`. لازم تعدّي على
    التهريب — ومش أي دالة اسمها esc، دي بتهرّب فعلاً عن طريق
    `textContent`.
    """
    assert 'function escHtml' in src
    assert 'd.textContent' in src
    assert 'escHtml(it.label)' in src
    assert 'escHtml(it.sub)' in src


# ═══════════ الـCSP ═══════════

def test_no_inline_handlers(src):
    """
    الصفحة تحت CSP بلا `unsafe-inline`. أي `onclick=` أو
    `setAttribute('onclick')` بيخلي الزرار ميت من غير أي خطأ.
    """
    for bad in ('onclick=', 'onkeydown=', "setAttribute('on"):
        assert bad not in src, bad
    assert 'addEventListener' in src


# ═══════════ الاكتشاف ═══════════

def test_there_is_a_visible_button_too(admin_ui_src, src):
    """
    ⚠️ محدش بيكتشف Ctrl+K من نفسه. من غير زرار ظاهر، الميزة موجودة
    لواحد بس: اللي كتبها.
    """
    assert 'cmdk-open' in admin_ui_src(), 'مفيش زرار ظاهر للبحث السريع'
    assert 'cmdk-open' in src, 'الزرار موجود بس مش مربوط'


# ═══════════ الكيبورد ═══════════

@pytest.mark.parametrize('key', ['Escape', 'ArrowDown', 'ArrowUp', 'Enter'])
def test_keyboard_navigation_is_handled(src, key):
    assert key in src, 'مفيش تعامل مع %s' % key


def test_focus_is_restored_on_close(src):
    """مستخدم الكيبورد بيضيع لو التركيز ماترجعش لمكانه بعد القفل."""
    assert 'lastFocus' in src


# ═══════════ الشبكة ═══════════

def test_search_is_debounced(src):
    """من غير التهدئة كل ضغطة زرار بتبعت طلب بحث على آلاف الليدز."""
    assert 'DEBOUNCE_MS' in src
    assert 'clearTimeout' in src


def test_stale_responses_are_dropped(src):
    """
    ⚠️ رد قديم ممكن يوصل بعد رد أحدث. من غير الفحص ده المستخدم
    بيشوف نتايج كلمة كتبها ومسحها.
    """
    assert 'reqSeq' in src
    assert 'seq !== reqSeq' in src


# ═══════════ الوصولية ═══════════

def test_has_dialog_and_listbox_roles(src):
    for role in ("'dialog'", "'listbox'", "'option'", "'combobox'"):
        assert role in src, role
    assert 'aria-modal' in src
    assert 'aria-activedescendant' in src


def test_respects_reduced_motion(src):
    assert 'prefers-reduced-motion' in src
