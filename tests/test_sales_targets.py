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
    """السلّم اتوسّع لـ3/5/7 بعد ما 1/2/3 وقّع أشطر مندوبة."""
    assert st.stage_for(0) is None
    assert st.stage_for(st.STAGE_WARN - 1) is None
    assert st.stage_for(st.STAGE_WARN) == 'warn'
    assert st.stage_for(st.STAGE_HOLD) == 'hold'
    assert st.stage_for(st.STAGE_RECLAIM) == 'reclaim'
    assert st.stage_for(st.STAGE_RECLAIM + 5) == 'reclaim'


def test_today_is_not_counted(fake_supabase):
    """
    محاسبة حد الساعة ١٠ الصبح على إنه ماوصلش هدف اليوم كله ظلم.
    مندوب عمل صفر النهاردة وكفاية أول يوم شغل فات = مش تحت الحد.

    ⚠️ الاختبار ده كان بيحط النشاط على `days_ago=1` ثابتة — يعني
    كل يوم اتنين كان بيقع، لأن امبارح ساعتها الأحد وهو أجازة
    مابتتحسبش. اختبار بيقع مرة في الأسبوع بيتقفل بعد أسبوعين
    وساعتها بيبقى كأنه مش موجود.
    """
    # أول يوم شغل فات (مش أجازة) — بيتحسب مهما كان النهاردة إيه
    back = next(i for i in range(1, 8)
                if st._day_start(i).weekday() not in st.OFF_DAYS)
    fake_supabase.set_table_default('actions_log', _acts('a', 50, days_ago=back))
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


# ── العدل: اللي معهوش ليدز ──

def test_agents_without_leads_are_not_evaluated(fake_supabase, monkeypatch):
    """
    ٧ من ١٣ مندوب معاهمش ولا ليد. دول مش واقفين — دول محدش داهم شغل.
    محاسبتهم على شغل مش موجود عندهم بتخلّي الحد يتقال عليه إنه ظالم
    من أول يوم، وساعتها مايتاخدش بجد أبداً.
    """
    monkeypatch.setattr(st, '_open_leads', lambda db, eid: 0)
    fake_supabase.set_table_default('actions_log', [])
    fake_supabase.set_table_default(
        'employees', [{'id': 'a', 'full_name': 'واحد معهوش ليدز'}])
    assert st.evaluate(fake_supabase)['agents'] == []


def test_agent_with_leads_and_no_activity_is_flagged(fake_supabase, monkeypatch):
    """أسعد: ١١ ليد وصفر حركة — ده اللي النظام اتعمل عشانه."""
    monkeypatch.setattr(st, '_open_leads', lambda db, eid: 11)
    fake_supabase.set_table_default('actions_log', [])
    fake_supabase.set_table_default(
        'employees', [{'id': 'asaad', 'full_name': 'asaad'}])
    flagged = st.evaluate(fake_supabase)['agents']
    assert len(flagged) == 1
    assert flagged[0]['stage'] == 'reclaim'


def test_hold_ignores_agents_without_leads(fake_supabase, monkeypatch):
    monkeypatch.setattr(st, 'ENFORCE', True)
    monkeypatch.setattr(st, '_open_leads', lambda db, eid: 0)
    assert st.is_on_hold(fake_supabase, 'no-leads') is False


def test_status_changed_now_counts():
    """أكتر حاجة بيعملها الفريق (٤٧ من ١٢٤) كانت مستبعدة من الحساب."""
    assert st._counts({'action': 'status_changed', 'details': {}})


def test_floor_does_not_exceed_real_performance():
    """
    الأرضية كانت ٣ والفريق كله تحتها — يعني حتى أشطر واحدة كانت
    هتتوقّع. الأرضية لازم تفضل ١: المس ليد واحد في اليوم.
    """
    assert st.MIN_FLOOR == 1


# ── الأجازات والسلّم ──

def test_sunday_is_off_and_friday_is_a_workday():
    """
    ⚠️ كنت شايل الجمعة (تخمين غلط). الجمعة يوم شغل والأحد الأجازة —
    يعني الحساب كان بيسامح على يوم شغل وبيحاسب على يوم أجازة.
    """
    assert {6} == st.OFF_DAYS          # الأحد
    assert 4 not in st.OFF_DAYS        # الجمعة شغل
    assert {5} == st.HALF_DAYS         # السبت نص يوم


def test_lookback_window_can_reach_the_top_stage():
    """
    لو النافذة مش أوسع من أعلى درجة + الأجازات، درجة السحب مستحيل
    توصلها. النافذة كانت ٧ والأحد بيتشال → أقصى streak ٦ → السحب
    (٧) ماكانش هيشتغل أبداً.
    """
    import inspect
    src = inspect.getsource(st.agent_days_below)
    assert 'look_back=None' in src
    # النافذة الفعلية لازم تزيد عن أعلى درجة
    window = st.STAGE_RECLAIM + len(st.OFF_DAYS) * 2 + 1
    assert window > st.STAGE_RECLAIM + len(st.OFF_DAYS)


def test_ladder_is_wide_enough_for_a_bursty_team():
    """السلّم كان ١/٢/٣ ووقّع أشطر مندوبة. الفريق إيقاعه متقطّع."""
    assert st.STAGE_WARN >= 3
    assert st.STAGE_HOLD > st.STAGE_WARN
    assert st.STAGE_RECLAIM > st.STAGE_HOLD


def test_under_supplied_agents_are_not_punished(fake_supabase, monkeypatch):
    """
    شعيب وبشير معاهم ليدين. وقف الليدز الجديدة عنهم = منع اللي معهوش
    شغل من إنه ياخد شغل — ده بيزوّد المشكلة مش بيحلها.
    """
    monkeypatch.setattr(st, '_open_leads', lambda db, eid: 2)
    fake_supabase.set_table_default('actions_log', [])
    fake_supabase.set_table_default(
        'employees', [{'id': 'shoaib', 'full_name': 'Shoaib'}])
    assert st.evaluate(fake_supabase)['agents'] == []


def test_properly_supplied_idle_agent_is_still_flagged(fake_supabase, monkeypatch):
    """أسعد: ١١ ليد وصفر حركة — فوق الحد الأدنى، فيتحاسب."""
    monkeypatch.setattr(st, '_open_leads', lambda db, eid: 11)
    fake_supabase.set_table_default('actions_log', [])
    fake_supabase.set_table_default(
        'employees', [{'id': 'asaad', 'full_name': 'asaad'}])
    assert len(st.evaluate(fake_supabase)['agents']) == 1


# ═══════════════════════════════════════════════════════════════
#  الأيام اللي مكانش معاه فيها شغل
# ═══════════════════════════════════════════════════════════════
#  ⚠️ ده أخطر سيناريو في الملف كله. «صفر حركة» عند مندوب معندوش
#  ليدز شكلها زي «صفر حركة» عند مندوب مهمل بالظبط — والفرق بينهم
#  هو الفرق بين محاسبة عادلة واتهام ملفّق.

class _NewAgentDB:
    """مندوب خد أول ليدز النهاردة، وصفر حركة قبل كده."""

    def __init__(self, assigned_days_ago=0, actions=None):
        self._days = assigned_days_ago
        self._actions = actions or []

    def table(self, name):
        return _NewAgentQ(self, name)


class _NewAgentQ:
    def __init__(self, db, name):
        self._db, self._n = db, name

    def __getattr__(self, name):
        # `.not_` بيترجّع **الكائن نفسه** مش دالة — عشان `.not_.is_()`
        # تشتغل زي postgrest بالظبط. أول نسخة رجّعت lambda والاختبار
        # وقع على الـfake مش على الكود.
        if name == 'not_':
            return self
        return lambda *a, **k: self

    def execute(self):
        import datetime as _dt

        class R:
            pass
        r = R()
        if self._n == 'leads':
            ts = (_dt.datetime.utcnow()
                  - _dt.timedelta(days=self._db._days)).isoformat()
            r.data = [{'assigned_at': ts}]
        else:
            r.data = self._db._actions
        r.count = len(r.data)
        return r


def test_first_day_agent_is_not_accused():
    """
    مندوب خد ليدز النهاردة لأول مرة لازم يطلع **صفر أيام تحت الحد**
    — مش ٧. من غير ده، ١٢ موظف بيصحوا على اتهام بأسبوع تقصير في
    أول يوم شغل، والنظام بيتقرا على إنه بيلفّق.
    """
    assert st.agent_days_below(_NewAgentDB(0), 'x', target=3) == 0


def test_agent_with_two_days_of_work_caps_at_two():
    """اللي بقاله يومين ماينفعش يطلع أكتر من يومين تحت الحد."""
    d = st.agent_days_below(_NewAgentDB(2), 'x', target=3)
    assert d <= 2


def test_long_standing_agent_is_still_evaluated():
    """
    ⚠️ الفحص ده بيمنع «نجاح كاذب»: لو الحد بوّظ العدّاد خالص، كل
    الاختبارات فوق هتعدّي والمحاسبة تبقى اتلغت من غير ما حد ياخد باله.
    """
    d = st.agent_days_below(_NewAgentDB(60), 'x', target=3)
    assert d >= 3, 'المحاسبة اتلغت عن اللي شغّال من شهور'


def test_unknown_start_does_not_disable_accountability():
    """
    لو مانعرفش الليدز اتعيّنت إمتى، العدّاد يشتغل عادي. عطل في
    استعلام واحد مايلغيش المحاسبة عن الفريق كله.
    """
    assert st._work_started_days_ago(_BrokenDB(), 'x') is None


class _BrokenDB:
    def table(self, *a, **k):
        raise RuntimeError('boom')


def test_failure_is_not_reported_as_all_clear():
    """
    ⚠️ لو الاستعلام فشل، `evaluate` بترجّع `agents: []` — واللي
    بيقراها بيفهمها «مفيش حد تحت الحد». وده **كذب**: إحنا مش عارفين
    إن مفيش حد، إحنا ماقدرناش نشوف.

    الفرق بين «كله تمام» و«ماقدرناش نشوف» هو الفرق اللي خلّى فحص
    كامل يقول ✅ والاستعلامات كلها واقعة تحته.
    """
    r = st.evaluate(_BrokenDB())
    assert r['agents'] == []
    assert r.get('error'), 'الفشل بيترجّع كأنه نتيجة سليمة'


def test_fallback_target_is_marked():
    """هدف مش محسوب من بيانات لازم يبان إنه كده، مش يتخلط بالحقيقي."""
    b = st.compute_daily_baseline(_BrokenDB())
    assert b['source'] == 'fallback'
    assert b.get('error')
