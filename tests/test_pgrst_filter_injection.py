"""
بناء فلاتر PostgREST بأمان (`core.pgrst_lit` / `core.or_ilike`).

⚠️ الثغرة اللي الاختبارات دي بتقفلها:

    q.or_(f'name.ilike.%{search}%,phone.ilike.%{search}%')

`.eq()` و`.ilike()` بيبعتوا القيمة كبارامتر منفصل فالمكتبة بتترميزها،
لكن `.or_()` بتاخد **تعبير الفلتر كامل** كنص واحد. يعني الفاصلة
والقوس والنقطة بقوا محارف بناء، والبحث الجاي من المستخدم كان
بيتشابك جواهم خام.

كلمة بحث زي `x,assigned_to.not.is.null` كانت بتضيف شرط جديد
للاستعلام — المستخدم بيتحكم في منطق الاستعلام مش في قيمة البحث.

كان فيه ١٠ مواضع بالنمط ده عبر app.py و modules/. الاختبارات هنا
بتغطي الحارس المشترك، والاختبار الأخير بيمسح المشروع كله عشان
يمنع رجوع النمط في أي مكان جديد.
"""

import re
from pathlib import Path

import pytest

from core import or_ilike, pgrst_lit


# ─── pgrst_lit ───────────────────────────────────────────────────

def test_plain_value_is_quoted():
    assert pgrst_lit('ahmed') == '"ahmed"'


@pytest.mark.parametrize('payload', [
    'x,role.eq.admin',            # حقن شرط جديد
    'x)',                         # قفل مجموعة الـor
    'x),(role.eq.admin',          # قفل وفتح مجموعة تانية
    'x,assigned_to.not.is.null',  # تجاوز فلتر الملكية
    'a.b.c',                      # النقطة فاصل عامل/قيمة
])
def test_structural_characters_stay_inside_the_value(payload):
    """
    المحارف البنائية لازم تفضل **جوه** القيمة المغلّفة.

    الشرط الحقيقي: النص كله محاط بعلامتي تنصيص، ومفيش أي علامة
    تنصيص غير مهرّبة في النص — يعني مستحيل الخروج من القيمة.
    """
    out = pgrst_lit(payload)
    assert out.startswith('"') and out.endswith('"')
    inner = out[1:-1]
    # أي `"` جوه لازم تكون مهرّبة بـ backslash
    assert not re.search(r'(?<!\\)"', inner), (
        f'{payload!r} خرج من التغليف: {out!r}'
    )


def test_quote_is_escaped():
    assert pgrst_lit('say "hi"') == '"say \\"hi\\""'


def test_backslash_is_escaped_before_quote():
    """
    الترتيب مهم: `\\` لازم تتهرّب **الأول**.

    لو هرّبنا `"` قبل `\\`، الـbackslash اللي ضفناه هيتهرّب هو كمان
    ويرجّع الـ`"` حرف عادي — يعني الهروب يشتغل من تاني.
    """
    assert pgrst_lit('a\\"b') == '"a\\\\\\"b"'


def test_none_becomes_empty_string():
    assert pgrst_lit(None) == '""'


def test_non_string_is_coerced():
    assert pgrst_lit(42) == '"42"'


# ─── or_ilike ────────────────────────────────────────────────────

def test_builds_one_condition_per_column():
    out = or_ilike(('name', 'phone'), 'ali')
    assert out == 'name.ilike."%ali%",phone.ilike."%ali%"'


def test_wildcards_wrap_the_term_inside_the_quotes():
    """`%` بتوع البحث لازم تبقى جوه القيمة عشان تفضل نمط LIKE."""
    assert '"%ali%"' in or_ilike(('name',), 'ali')


def test_injection_in_term_does_not_add_conditions():
    """
    الاختبار الجوهري: الفواصل اللي المستخدم يكتبها ماتزوّدش شروط.

    عدد الفواصل الفاصلة بين الشروط لازم يفضل (عدد الأعمدة - ١)
    مهما كان اللي المستخدم كتبه.
    """
    out = or_ilike(('name', 'phone'), 'x,assigned_to.not.is.null')
    # شيل القيم المغلّفة، وشوف الهيكل اللي فضل
    skeleton = re.sub(r'"(?:[^"\\]|\\.)*"', 'V', out)
    assert skeleton == 'name.ilike.V,phone.ilike.V', (
        f'الحقن غيّر هيكل التعبير: {skeleton!r}'
    )


def test_empty_term_matches_everything_not_breaks():
    out = or_ilike(('name',), '')
    assert out == 'name.ilike."%%"'


# ─── حارس ضد رجوع النمط ──────────────────────────────────────────

_SRC_FILES = [
    Path(__file__).resolve().parent.parent / 'app.py',
    Path(__file__).resolve().parent.parent / 'core.py',
    *sorted((Path(__file__).resolve().parent.parent / 'modules').glob('*.py')),
]

def _or_arguments(source):
    """
    يطلّع وسيط كل `.or_(...)` في الملف، مع رقم سطره.

    ⚠️ لازم أقواس متوازنة مش regex على السطر. النداء ممكن يتفرّد على
    كذا سطر — زي `join_competition` في gamification.py — والفحص
    السطري بيشوف `.or_(` لوحدها ويعدّي على التشابك اللي تحتها.
    """
    for m in re.finditer(r'\.or_\(', source):
        start = m.end()
        depth, i = 1, start
        while i < len(source) and depth:
            if source[i] == '(':
                depth += 1
            elif source[i] == ')':
                depth -= 1
            i += 1
        line_no = source.count('\n', 0, m.start()) + 1
        yield line_no, source[start:i - 1]


def _strip_comment_lines(source):
    """
    يفضّي أسطر التعليق الكاملة، مع الحفاظ على **عدد** الأسطر.

    ضروري لسببين:
      ١. الشرح في core.py فيه النمط القديم مكتوب كمثال — من غير
         التفضية ده كان هيتحسب مخالفة.
      ٢. الشرح جوه نداء متعدد السطور (زي اللي في gamification.py)
         بيقع **جوه** الوسيط المستخرج.

    بنفضّي الأسطر اللي **كلها** تعليق بس — مش أي `#` في أي مكان.
    التفضية العمياء ممكن تقطع نص فيه `#` وتبوّظ توازن الأقواس،
    والنتيجة وسيط عملاق بيطلّع مخالفة وهمية.

    الحفاظ على عدد الأسطر بيخلّي أرقام الأسطر في رسالة الفشل صحيحة.
    """
    return '\n'.join(
        '' if line.lstrip().startswith('#') else line
        for line in source.splitlines()
    )


def test_no_raw_interpolation_into_or_filters():
    """
    مفيش أي `.or_()` في المشروع بتشابك قيمة خام.

    ده الاختبار اللي بيمنع الثغرة ترجع: أي مسار جديد يكتب
    `.or_(f'...{x}...')` هيفشل هنا ويتوجّه لـ`or_ilike`/`pgrst_lit`.
    """
    offenders = []
    for path in _SRC_FILES:
        if not path.exists():
            continue
        source = _strip_comment_lines(path.read_text(encoding='utf-8'))
        for line_no, code in _or_arguments(source):
            if '{' not in code:
                continue                      # نص ثابت — مفيش تشابك
            if 'pgrst_lit' in code or 'or_ilike' in code:
                continue                      # عدّى على الحارس
            offenders.append(
                f'{path.name}:{line_no}: '
                + ' '.join(code.split())[:100]
            )

    assert not offenders, (
        'فيه `.or_()` بتشابك قيمة خام — ده حقن فلاتر PostgREST.\n'
        'استخدم `or_ilike(cols, term)` للبحث أو `pgrst_lit(v)` للقيم:\n  '
        + '\n  '.join(offenders)
    )


def test_the_guard_actually_catches_the_old_pattern():
    """
    الحارس نفسه لازم يتحرس.

    اختبار بيعدّي على كل حاجة مش مفيد. ده بيتأكد إن `_or_arguments`
    فعلاً بتمسك النمط القديم — بشكليه: سطر واحد ومتعدد السطور.
    """
    one_line = ".or_(f'name.ilike.%{search}%')"
    multi = ".or_(\n    f'employee_id.eq.{uid}' +\n    f',team_id.eq.{tid}'\n)"

    for sample in (one_line, multi):
        args = list(_or_arguments(_strip_comment_lines(sample)))
        assert args, f'الحارس مشافش النداء أصلاً: {sample!r}'
        assert '{' in args[0][1], (
            f'الحارس مامسكش التشابك في: {sample!r}'
        )
