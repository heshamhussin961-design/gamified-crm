"""
حاجتين صغيرين بيبانوا كتير.

١ — وميض قايمة الأدمن
─────────────────────
`currentRoleRaw()` كان بيرجّع `'admin'` كقيمة افتراضية:

    return e.role || 'admin';

يعني في كل لحظة `currentUser` مش متحمّل فيها — وهي كل اللحظات من
أول رسم الصفحة لحد ما `/api/me` يرد — النظام بيفتكر إن اللي قدامه
أدمن. المندوب بيشوف قايمة الأدمن كاملة ترمش قدامه وبعدين تختفي.

مش ثغرة (السيرفر بيرفض أي طلب مش من حقه)، بس شكلها إن البرنامج
بايظ، والموظف بيسأل «كنت شايف حاجات راحت فين؟» — وده شكل باج بياخد
وقت طويل في التشخيص لأن مفيش خطأ بيتسجّل.

٢ — الجداول بتقفز وقت التحميل
──────────────────────────────
٣٧ مكان كانوا بيعرضوا سطر «جاري التحميل…». الجدول بينكمش لارتفاع
صف واحد وبعدين يفرد لعشرين — فالصفحة بتقفز، واللي بيدوس في اللحظة
دي بتقع إيده على حاجة تانية.
"""
import io
import os
import re

import pytest

APP = os.path.join('static', 'js', 'app')


@pytest.fixture
def src():
    out = []
    for f in sorted(os.listdir(APP)):
        if f.endswith('.js'):
            with open(os.path.join(APP, f), encoding='utf-8') as fh:
                out.append(fh.read())
    return '\n'.join(out)


# ═══════════ ١. الدور ═══════════

def test_unknown_role_is_not_admin(src):
    """
    ⚠️ ده جوهر الإصلاح. `|| 'admin'` معناها إن «مش عارف» بتتحول
    لـ«أعلى صلاحية» — وهو أسوأ اتجاه ممكن للتخمين.
    """
    m = re.search(r'function currentRoleRaw\(\)\s*\{(.*?)\n\}', src, re.S)
    assert m, 'مالقيناش currentRoleRaw'
    body = m.group(1)
    assert "|| 'admin'" not in body, \
        'الدور لسه بيرجع admin كافتراضي — الوميض هيفضل موجود'


def test_missing_profile_returns_empty_role(src):
    """`currentUser` فاضي = لسه ماعرفناش، مش «أدمن»."""
    m = re.search(r'function currentRoleRaw\(\)\s*\{(.*?)\n\}', src, re.S)
    assert re.search(r"if\s*\(!currentUser\)\s*return\s*''", m.group(1))


def test_loaded_profile_without_role_gets_least_privilege(src):
    """
    لو السجل وصل من غير دور، الاحتياطي لازم يكون أقل صلاحية —
    السيرفر كمان مش هيديله صلاحيات إدارية، فإظهارها كذب.
    """
    m = re.search(r'function currentRoleRaw\(\)\s*\{(.*?)\n\}', src, re.S)
    assert "'sales_agent'" in m.group(1)


def test_nav_hides_until_the_role_is_known(src):
    """
    ⚠️ من غير ده الإصلاح مايكملش: `ROLE_ALLOW['']` بيطلع `undefined`،
    و`!s` بترجّع true — يعني **كل** الشاشات مسموحة. الفشل المفتوح
    ده كان هيرجّع نفس الوميض من باب تاني.
    """
    m = re.search(r'function roleAllows\(view\)\s*\{(.*?)\n\}', src, re.S)
    assert m, 'مالقيناش roleAllows'
    assert re.search(r'if\s*\(!currentRoleRaw\(\)\)\s*return\s*false', m.group(1)), \
        'roleAllows مش بيخفي لما الدور لسه مش معروف'


# ═══════════ ٢. هياكل التحميل ═══════════

def test_skeleton_helper_exists(src):
    assert 'function skeletonRows' in src


def test_skeleton_is_actually_used(src):
    """الدالة لوحدها مش كفاية — لازم تحل محل الجملة فعلاً."""
    assert src.count('skeletonRows(') >= 3, \
        'الهيكل معرّف بس مش مستخدم في الجداول'


def test_screen_reader_still_hears_loading(src):
    """
    الصفوف نفسها زخرفة (`aria-hidden`) — لازم يفضل فيه رسالة
    مقروءة، وإلا مستخدم قارئ الشاشة مايعرفش إن فيه تحميل شغّال.
    """
    m = re.search(r'function skeletonRows\([^)]*\)\s*\{(.*?)\n\}', src, re.S)
    assert m
    assert 'aria-hidden' in m.group(1)
    assert "role=\"status\"" in m.group(1)


def test_skeleton_respects_reduced_motion():
    """الحركة بتتلغى من الـCSS — الكلاس لازم يكون متعرّف هناك."""
    with open(os.path.join('static', 'css', 'components.css'),
                 encoding='utf-8') as fh:
        css = fh.read()
    assert '.skeleton' in css
