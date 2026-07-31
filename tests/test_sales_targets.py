"""
حدود المندوبين.

الاختبارات دي بتحرس القرارات اللي لو اتغيّرت النظام يبقى ظالم أو
بلا معنى:

  ١. الهدف بالوسيط مش المتوسط — مندوبة واحدة بتعمل ٨٦٪ من النشاط،
     والمتوسط كان هيرفع الهدف على الكل.
  ٢. الواقفين مايدخلوش حساب الأساس — وإلا الهدف يبقى صفر.
  ٣. النهاردة مابيتحسبش، والجمعة بتتشال.
  ٤. المكالمة من غير نتيجة مسجّلة مابتتحسبش.
  ٥. is_on_hold بتفشل **مفتوح** — عطل مايوقفش توزيع الشركة.
"""

from datetime import datetime, timedelta

import sales_targets as st


def _day(n):
    return (datetime.utcnow() - timedelta(days=n)).strftime('%Y-%m-%dT10:00:00')


def _acts(employee_id, n, days_ago=1, action='whatsapp_sent', details=None):
    return [{'employee_id': employee_id, 'action': action,
             'created_at': _day(days_ago), 'details': details or {}}
            for _ in range(n)]


# ── الأكشنات المحسوبة ──

def test_call_without_outcome_does_not_count():
    """من غير النتيجة، الحد بيبقى عدّاد ضغطات زرار."""
    assert not st._counts({'action': 'call_made', 'details': {}})
    assert not st._counts({'action': 'call_made', 'details': None})


def test_call_with_outcome_counts():
    assert st._counts({'action': 'call_made',
                       'details': {'outcome': 'no_answer'}})


def test_irrelevant_actions_do_not_count():
    for a in ('check_in', 'note_added', 'lead_updated'):
        assert not st._counts({'action': a, 'details': {}}), a


# ── حساب الأساس ──

def test_baseline_uses_median_not_mean(fake_supabase):
    """
    مندوب واحد بـ٢٠٠ حركة وتلاتة بـ١٤ — المتوسط كان هيطلع ~٦٠/١٤ يوم،
    والوسيط بيطلع ١. الهدف لازم يتبنى على الوسيط.
    """
    rows = (_acts('star', 280) + _acts('a', 28) + _acts('b', 28)
            + _acts('c', 28))
    fake_supabase.set_table_default('actions_log', rows)
    base = st.compute_daily_baseline(fake_supabase, days=14)
    assert base['source'] == 'computed'
    assert base['active_agents'] == 4
    # الوسيط = 2/يوم → النص = 1 → الأرضية = MIN_FLOOR
    assert base['target'] == st.MIN_FLOOR


def test_baseline_ignores_idle_agents(fake_supabase):
    """
    الواقفين مالهمش صفوف في actions_log أصلاً، فمابيدخلوش الحساب.
    لو دخلوا بصفر، الوسيط ينزل والهدف يبقى بلا معنى.
    """
    fake_supabase.set_table_default('actions_log', _acts('worker', 140))
    base = st.compute_daily_baseline(fake_supabase, days=14)
    assert base['active_agents'] == 1


def test_baseline_never_returns_zero(fake_supabase):
    """نظام هدفه صفر مابيكشفش حد."""
    fake_supabase.set_table_default('actions_log', [])
    base = st.compute_daily_baseline(fake_supabase, days=14)
    assert base['target'] >= st.MIN_FLOOR
    assert base['source'] == 'no_activity'


def test_baseline_respects_ceiling(fake_supabase):
    fake_supabase.set_table_default('actions_log', _acts('machine', 5000))
    assert st.compute_daily_baseline(
        fake_supabase, days=14)['target'] <= st.MIN_CEILING


def test_baseline_survives_db_error(fake_supabase):
    def _boom(*a, **k):
        raise RuntimeError('db down')
    fake_supabase.table = _boom
    base = st.compute_daily_baseline(fake_supabase)
    assert base['source'] == 'fallback'
    assert base['target'] == st.MIN_FLOOR


# ── سلّم التصعيد ──

def test_stage_ladder():
    assert st.stage_for(0) is None
    assert st.stage_for(1) == 'warn'
    assert st.stage_for(2) == 'hold'
    assert st.stage_for(3) == 'reclaim'
    assert st.stage_for(9) == 'reclaim'


def test_today_is_not_counted(fake_supabase):
    """
    محاسبة حد الساعة ١٠ الصبح على إنه ماوصلش هدف اليوم كله ظلم.
    مندوب عمل صفر النهاردة وكفاية إمبارح = مش تحت الحد.
    """
    fake_supabase.set_table_default('actions_log', _acts('a', 50, days_ago=1))
    assert st.agent_days_below(fake_supabase, 'a', target=3) == 0


def test_hold_fails_open_on_error(fake_supabase):
    """
    عطل في الحساب مايوقفش توزيع الليدز على الشركة كلها.
    الضرر من إن واقف ياخد ليد أقل بكتير من إن التوزيع يقف.
    """
    def _boom(*a, **k):
        raise RuntimeError('db down')
    fake_supabase.table = _boom
    assert st.is_on_hold(fake_supabase, 'anyone') is False


# ── الرسايل ──

def test_warn_message_has_no_owner_copy():
    """التنبيه الأول بينه وبين نفسه — مش شكوى للإدارة من أول يوم."""
    to_agent, to_owner = st.messages_for(
        {'stage': 'warn', 'days_below': 1, 'name': 'أحمد'}, 5)
    assert to_owner is None
    assert '5' in to_agent


def test_hold_and_reclaim_notify_the_owner():
    for stage in ('hold', 'reclaim'):
        _, to_owner = st.messages_for(
            {'stage': stage, 'days_below': 3, 'name': 'أحمد'}, 5)
        assert to_owner and 'أحمد' in to_owner


# ── قفل التنفيذ ──

def test_enforcement_is_off_by_default():
    """
    النظام ده بيبعت عتاب لموظفين حقيقيين وبيسحب منهم ليدز. لو اشتغل
    أول ما يتنشر، الفريق يصحى على رسايل من غير ما حد كلّمهم — وده
    بيخلّي الحد يتقابل بعناد بدل ما يتقبل.
    """
    import importlib
    import os
    os.environ.pop('TARGETS_ENFORCE', None)
    importlib.reload(st)
    assert st.ENFORCE is False


def test_hold_is_inert_while_not_enforcing(fake_supabase, monkeypatch):
    """قبل التفعيل، مافيش مندوب بيتوقف مهما كان أداؤه."""
    monkeypatch.setattr(st, 'ENFORCE', False)
    fake_supabase.set_table_default('actions_log', [])
    assert st.is_on_hold(fake_supabase, 'idle-agent') is False
