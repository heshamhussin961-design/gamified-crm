"""
التوزيع التلقائي اليومي.

**ليه ده موجود:**
الحدود (`TARGETS_ENFORCE`) بتسحب من المندوب اللي مش شغّال. من غير
توزيع تلقائي، النظام بيسحب أسرع ما الأونر بيوزّع بإيده — وده اللي
حصل فعلاً: اتوزّع ٦٠٠ ليد وفضل ٩١ عند الفريق كله.

والأهم: **الترتيب**. التوزيع لازم يجري قبل التصعيد. تحاسب حد على
إنه مش شغّال وهو معندوش شغل = اتهام ظالم.
"""

import ast


def _src():
    return open('modules/messaging.py', encoding='utf-8').read()


def _fn(name):
    for node in ast.walk(ast.parse(_src())):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return ast.unparse(node)
    return None


def test_distribute_runs_before_escalation():
    """
    ⚠️ أهم اختبار في الملف. لو الترتيب اتعكس، النظام يبقى بيعاقب
    ناس على غياب شغل هو نفسه اللي مأخّره.
    """
    body = _fn('bot_run_followups')
    assert body, 'مسار الكرون اتغيّر اسمه'
    d = body.index('_run_auto_distribute')
    e = body.index('run_watchdog')
    assert d < e, 'التصعيد بقى قبل التوزيع — ده بيظلم المندوبين'


def test_off_by_default():
    """
    نشر جديد مايبدأش يحرّك ليدز ٩٦٠٠ لوحده. الافتراضي مطفي،
    والتشغيل قرار مكتوب في .env.
    """
    body = _fn('_run_auto_distribute')
    assert 'DISTRIBUTE_ON' in body
    assert "os.getenv('AUTO_DISTRIBUTE', '0')" in _src()


def test_runs_once_a_day():
    """
    الكرون بيجري كل ساعة. توزيع كل ساعة = المندوب يصحى على ١٢
    دفعة ومايعرفش يبدأ منين.
    """
    body = _fn('_run_auto_distribute')
    assert '_DISTRIBUTE_EVENT' in body
    assert 'اتوزّع النهاردة' in body


def test_lock_check_fails_closed():
    """
    لو فحص القفل نفسه فشل، المفروض **مانوزّعش**. التوزيع ١٢ مرة
    أسوأ من عدم التوزيع مرة.
    """
    body = _fn('_run_auto_distribute')
    i = body.index('فشل فحص القفل')
    assert 'return' in body[max(0, i - 120):i + 40]


def test_tops_up_by_deficit_not_evenly():
    """
    التوزيع بالتساوي بيدي اللي معاه ٦٦ نفس اللي معاه صفر —
    فبيوسّع الفرق بدل ما يقفله.
    """
    body = _fn('_run_auto_distribute')
    assert 'DISTRIBUTE_FLOOR' in body and 'deficits' in body


def test_respects_hold():
    """
    المندوب الموقوف مابياخدش جديد. سبب وقفه إنه مش بيلمس اللي
    معاه — فزيادة رصيده بتزوّد المشكلة.
    """
    assert 'is_on_hold' in _fn('_run_auto_distribute')


def test_assignment_is_race_safe():
    """
    ٤ عمال جونيكورن ممكن يوصلوا مع بعض. الشرط في التحديث نفسه
    بيمنع إن ليد يتاخد مرتين.
    """
    body = _fn('_run_auto_distribute')
    i = body.index("'assigned_to': a['id']")
    assert "is_('assigned_to', 'null')" in body[i:i + 400]


def test_owner_is_told():
    """حركة بحجم كده من غير إخطار بتبان بعدين كأن حد لعب في الأرقام."""
    assert '_notify_owners' in _fn('_run_auto_distribute')


def test_reclaim_logs_when_the_trail_is_lost():
    """
    السحب والتسجيل كانوا في `suppress` واحدة: لو التسجيل فشل، الليد
    بيتشال من غير أثر وماينحسبش في العدد — فالرقم اللي بيتقالك غلط.

    دلوقتي منفصلين، والفشل بيتكتب في اللوج.
    """
    wd = open('lead_watchdog.py', encoding='utf-8').read()
    body = None
    for node in ast.walk(ast.parse(wd)):
        if isinstance(node, ast.FunctionDef) and node.name == 'reclaim_untouched_leads':
            body = ast.unparse(node)
    assert body
    assert 'contextlib.suppress' not in body, 'السحب رجع يبلع الأخطاء'
    assert body.count('logger.error') >= 2, 'مفيش تسجيل للفشل'


def test_reason_never_lies():
    """
    ⚠️ النسخة الأولى كانت بترجّع «كله فوق الحد» في تلات حالات
    مختلفة — منها إن العدّ نفسه فشل. الفريق كله أصفار والتقرير
    بيقول إنهم متخمين.

    تقرير بيقول السبب الغلط أسوأ من تقرير مابيقولش سبب: بيوديك
    تدوّر في مكان مفيهوش حاجة.
    """
    body = _fn('_run_auto_distribute')
    assert 'count_failed' in body and 'on_hold' in body
    i = body.index("'كله فوق الحد'")
    before = body[:i]
    assert 'count_failed' in before and 'elif' in before, \
        'السبب لسه بيتقال من غير ما يفرّق بين الحالات'


def test_counting_reuses_the_proven_query():
    """
    العدّ بينده `sales_targets._open_leads` بدل استعلام جديد.
    النسخة الأولى كتبت واحد من الأول وطلع بيرجّع صفر محتاجين
    والفريق كله أصفار.
    """
    body = _fn('_run_auto_distribute')
    assert '_open_leads' in body
    assert "count='exact'" not in body, 'رجع يكتب استعلام عدّ خاص بيه'
