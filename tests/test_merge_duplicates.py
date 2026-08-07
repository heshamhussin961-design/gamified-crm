"""
سكريبت دمج المكرر.

⚠️ السكريبت ده بيعدّل على بيانات حقيقية مرة واحدة ومحدش بيراجعه بعد
كده. الاختبارات دي بتشغّل منطق الاختيار والدمج على حالات مصنوعة —
عشان الغلط يبان هنا مش على ١٠ آلاف ليد.
"""

import importlib.util
import os

_spec = importlib.util.spec_from_file_location(
    'merge_dups', os.path.join('scripts', 'merge_duplicate_leads.py'))
merge = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(merge)


def _lead(i, **kw):
    base = {'id': i, 'phone_clean': '971500000000', 'name': None, 'email': None,
            'assigned_to': None, 'notes': None, 'created_at': '2026-01-01',
            'is_active': True}
    base.update(kw)
    return base


def test_the_one_with_an_owner_wins():
    """
    الليد اللي عند مندوب هو اللي بيفضل — حتى لو الأحدث. الأقدم في
    الأرشيف محدش شغّال عليه؛ المندوب شغّال.
    """
    old_orphan = _lead('A', created_at='2026-01-01')
    newer_owned = _lead('B', created_at='2026-06-01', assigned_to='EMP-1')
    winner, losers, warn = merge._pick_winner([old_orphan, newer_owned])
    assert winner['id'] == 'B'
    assert [x['id'] for x in losers] == ['A']
    assert warn is None


def test_the_oldest_wins_when_nobody_owns_them():
    """الأقدم عنده أطول تاريخ — أكشنات ورسايل وتغييرات حالة."""
    winner, losers, _ = merge._pick_winner([
        _lead('B', created_at='2026-06-01'),
        _lead('A', created_at='2026-01-01'),
    ])
    assert winner['id'] == 'A'


def test_two_different_owners_raise_a_warning_not_a_silent_choice():
    """
    ⚠️ الحالة الحقيقية في القاعدة (971502849254). لو السكريبت اختار
    لوحده وسكت، مندوب هيلاقي ليد كان شغّال عليه اختفى من غير سبب
    ومن غير ما حد يعرف.

    السكريبت بيختار الأقدم عشان يكمّل، **بس بيطلع تحذير** عشان تراجع.
    """
    winner, losers, warn = merge._pick_winner([
        _lead('A', created_at='2026-01-01', assigned_to='EMP-1'),
        _lead('B', created_at='2026-02-01', assigned_to='EMP-2'),
    ])
    assert warn, 'اختار لوحده وسكت'
    assert 'مناديب' in warn
    assert winner['id'] == 'A'


def test_notes_from_every_copy_are_kept():
    """ملاحظة المندوب على النسخة الخاسرة ماتضيعش."""
    w = _lead('A', notes='كلمته الاتنين، مهتم')
    lo = _lead('B', notes='رد وقال يكلمه الأسبوع الجاي')
    updates = merge._merge_payload(w, [lo])
    assert 'كلمته الاتنين' in updates['notes']
    assert 'الأسبوع الجاي' in updates['notes']


def test_the_winners_data_is_never_overwritten():
    """الخانة المليانة في الرابح بتفضل زي ما هي — الفاضية بس بتتملى."""
    w = _lead('A', name='أحمد الشامي', email=None)
    lo = _lead('B', name='عميل واتساب', email='a@b.com')
    updates = merge._merge_payload(w, [lo])
    assert 'name' not in updates, 'الاسم الحقيقي اتكتب فوقه'
    assert updates['email'] == 'a@b.com'


def test_the_owner_is_never_transferred_by_the_merge():
    """
    `assigned_to` محمي: الدمج مايحوّلش ملكية. لو الرابح في الأرشيف
    والخاسر عند مندوب، ده بيبان في التحذير — مش بيتنفّذ بالسكوت.
    """
    w = _lead('A', assigned_to=None)
    lo = _lead('B', assigned_to='EMP-9')
    assert 'assigned_to' not in merge._merge_payload(w, [lo])


def test_child_rows_move_before_the_copy_is_disabled():
    """
    ⚠️ الأكشنات والرسايل بتشاور على `lead_id`. لو النسخة اتعطّلت
    قبل ما تتنقل، السجلات دي بتفضل معلّقة في ليد محدش شايفه —
    والمندوب بيفقد إثبات إنه اتصل.
    """
    src = open('scripts/merge_duplicate_leads.py', encoding='utf-8').read()
    body = src[src.index('if not args.apply'):]
    assert body.index('CHILD_TABLES') < body.index("'is_active': False"), \
        'النسخة بتتعطّل قبل ما سجلاتها تتنقل'
    for t in ('actions_log', 'lead_status_history', 'messages'):
        assert t in merge.CHILD_TABLES


def test_nothing_is_deleted():
    """
    ⚠️ دمج مش حذف. النسخة بتتعطّل (`is_active=false`) عشان القرار
    يبقى قابل للرجوع لو طلع غلط.
    """
    src = open('scripts/merge_duplicate_leads.py', encoding='utf-8').read()
    assert '.delete()' not in src, 'السكريبت بقى بيمسح'
    assert "'is_active': False" in src


def test_preview_is_the_default():
    """التنفيذ لازم يبقى قرار صريح — `--apply` مش الافتراضي."""
    src = open('scripts/merge_duplicate_leads.py', encoding='utf-8').read()
    assert "'--apply', action='store_true'" in src
    assert 'if not args.apply:\n            continue' in src


def test_an_alternate_spelling_of_the_name_is_kept():
    """
    ⚠️ اتلاحظ في المعاينة على بيانات حقيقية: «زاهد» و«Mr Zahid»،
    «رقية عبد الرب» و«Ms Roqia»، «شاهين» و«Gholami Bongahi».

    الاسم الخاسر كان بيتمسح خالص لأن الرابح ليه اسم. والمندوب اللي
    بيدوّر بالإنجليزي مش هيلاقي العربي — فالليد موجود ومش موصول له.
    """
    w = _lead('A', name='زاهد')
    lo = _lead('B', name='Mr Zahid')
    updates = merge._merge_payload(w, [lo])
    assert 'Mr Zahid' in (updates.get('notes') or ''), 'الاسم التاني اتمسح'
    assert 'name' not in updates, 'الاسم الأساسي اتغيّر'


def test_junk_names_are_not_saved_as_alternates():
    """
    «unknown» و«غير معروف» مش صيغة تانية للاسم — دي «مافيش اسم».
    حفظها بيملا الملاحظات بزبالة ويخفي المعلومة الحقيقية.
    """
    w = _lead('A', name='أحمد')
    for junk in ('unknown', 'غير معروف', 'no name', '—', 'x'):
        updates = merge._merge_payload(w, [_lead('B', name=junk)])
        assert 'اسم تاني' not in (updates.get('notes') or ''), f'حفظ زبالة: {junk}'


def test_the_same_name_in_a_different_case_is_not_duplicated():
    """«ahmed» و«Ahmed» نفس الاسم — مش محتاجين سطر في الملاحظات."""
    updates = merge._merge_payload(_lead('A', name='Ahmed'), [_lead('B', name='ahmed')])
    assert 'اسم تاني' not in (updates.get('notes') or '')
