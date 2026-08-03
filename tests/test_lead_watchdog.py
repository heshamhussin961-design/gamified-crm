"""
اختبارات حارس الليدز.

الفراغ اللي الحارس بيسدّه: كل الكرونات الموجودة بتراقب
`bot_conversations` و`handoffs` — يعني مسار البوت. جدول `leads`
(٩,٦٢٩ صف، منهم ٩,٤٨٩ حالتهم `new` من شهرين) مكان فيه أي مراقبة.

الاختبارات دي بتثبت تلات قواعد:
  ١. العميل المهتم الساكت أولوية أعلى من الجديد الساكت — النافذة
     بتتقفل أسرع والخسارة أغلى.
  ٢. العميل اللي بعت ومحدش ردّ عليه هو أعلى أولوية على الإطلاق.
  ٣. الاسترجاع للبول بيتسجّل في التاريخ — مايحصلش في الخفاء.
"""

from datetime import datetime, timedelta

import lead_watchdog as wd


def _ago(days=0, hours=0):
    return (datetime.utcnow() - timedelta(days=days, hours=hours)).isoformat()


# ══════════════════════════════════════════════════════════════
#  حساب المدة
# ══════════════════════════════════════════════════════════════

def test_days_since_handles_missing():
    assert wd._days_since(None) == 9999
    assert wd._days_since('كلام غلط') == 9999


def test_days_since_counts():
    assert wd._days_since(_ago(days=5)) == 5


def test_last_touch_prefers_contact_over_creation():
    lead = {'created_at': _ago(days=30), 'last_contact_at': _ago(days=2)}
    assert wd._days_since(wd._last_touch(lead)) == 2


def test_last_touch_falls_back_to_creation():
    lead = {'created_at': _ago(days=10)}
    assert wd._days_since(wd._last_touch(lead)) == 10


# ══════════════════════════════════════════════════════════════
#  الليدز الساكتة
# ══════════════════════════════════════════════════════════════

def test_hot_lead_flagged_earlier_than_new(fake_supabase):
    """
    عميل `interested` ساكت يومين لازم يتنبّه عليه، والجديد الساكت
    يومين لأ. الفرق ده هو كل قيمة الحارس.
    """
    fake_supabase.set_table_default('leads', [
        {'id': 'HOT', 'status': 'interested', 'assigned_to': 'e1',
         'last_contact_at': _ago(days=2), 'name': 'مهتم'},
        {'id': 'NEW', 'status': 'new', 'assigned_to': 'e1',
         'last_contact_at': _ago(days=2), 'name': 'جديد'},
    ])
    out = wd.find_idle_leads(fake_supabase, idle_days=3, hot_idle_days=2)
    ids = [x['lead_id'] for x in out]
    assert 'HOT' in ids
    assert 'NEW' not in ids


def test_hot_lead_sorted_first(fake_supabase):
    fake_supabase.set_table_default('leads', [
        {'id': 'NEW', 'status': 'new', 'assigned_to': 'e1',
         'last_contact_at': _ago(days=20), 'name': 'جديد قديم'},
        {'id': 'HOT', 'status': 'negotiation', 'assigned_to': 'e1',
         'last_contact_at': _ago(days=3), 'name': 'تفاوض'},
    ])
    out = wd.find_idle_leads(fake_supabase, idle_days=3, hot_idle_days=2)
    assert out[0]['lead_id'] == 'HOT', 'المرحلة المتقدمة الأول حتى لو أقل سكوتاً'


def test_fresh_lead_not_flagged(fake_supabase):
    fake_supabase.set_table_default('leads', [
        {'id': 'L1', 'status': 'new', 'assigned_to': 'e1',
         'last_contact_at': _ago(hours=3), 'name': 'لسه'},
    ])
    assert wd.find_idle_leads(fake_supabase, idle_days=3) == []


def test_query_failure_returns_empty(fake_supabase, monkeypatch):
    """فشل الاستعلام مايرميش استثناء يوقّف الكرون كله."""
    def boom(*_a, **_k):
        raise RuntimeError('db down')
    monkeypatch.setattr(fake_supabase, 'table', boom)
    assert wd.find_idle_leads(fake_supabase) == []


# ══════════════════════════════════════════════════════════════
#  الاسترجاع للبول
# ══════════════════════════════════════════════════════════════

def test_reclaim_dry_run_changes_nothing(fake_supabase):
    fake_supabase.set_table_default('leads', [
        {'id': 'L1', 'status': 'new', 'assigned_to': 'e1',
         'last_contact_at': _ago(days=20)},
    ])
    out = wd.reclaim_untouched_leads(fake_supabase, days=7, dry_run=True)
    assert len(out) == 1
    assert not [c for c in fake_supabase.calls() if c.get('op') == 'update']


def test_reclaim_clears_owner_and_logs_history(fake_supabase):
    fake_supabase.set_table_default('leads', [
        {'id': 'L1', 'status': 'new', 'assigned_to': 'e1',
         'last_contact_at': _ago(days=20)},
    ])
    wd.reclaim_untouched_leads(fake_supabase, days=7)
    updates = [c['data'] for c in fake_supabase.calls()
               if c.get('op') == 'update' and isinstance(c.get('data'), dict)]
    assert any(u.get('assigned_to') is None for u in updates), 'لازم يتفضّى'
    inserts = [c['data'] for c in fake_supabase.calls()
               if c.get('op') == 'insert' and isinstance(c.get('data'), dict)]
    assert any('تلقائي' in str(i.get('reason', '')) for i in inserts), \
        'الاسترجاع لازم يتسجّل — مايحصلش في الخفاء'


def test_reclaim_leaves_recent_leads(fake_supabase):
    fake_supabase.set_table_default('leads', [
        {'id': 'L1', 'status': 'new', 'assigned_to': 'e1',
         'last_contact_at': _ago(days=2)},
    ])
    assert wd.reclaim_untouched_leads(fake_supabase, days=7) == []


# ══════════════════════════════════════════════════════════════
#  التشغيل الكامل
# ══════════════════════════════════════════════════════════════

def test_run_watchdog_caps_alerts(fake_supabase, monkeypatch):
    """سقف التنبيهات موجود عشان مانغرقش الفريق في يوم واحد."""
    monkeypatch.setattr(wd, 'MAX_ALERTS', 3)
    fake_supabase.set_table_default('leads', [
        {'id': f'L{i}', 'status': 'new', 'assigned_to': 'e1',
         'last_contact_at': _ago(days=30), 'name': f'ع{i}'}
        for i in range(20)
    ])
    res = wd.run_watchdog(fake_supabase, dry_run=True)
    assert len(res['alerts']) <= 3


def test_run_watchdog_one_alert_per_lead(fake_supabase):
    """نفس الليد ماياخدش تنبيهين في نفس التشغيل."""
    fake_supabase.set_table_default('leads', [
        {'id': 'L1', 'status': 'interested', 'assigned_to': 'e1',
         'last_contact_at': _ago(days=30), 'name': 'ع'},
    ])
    res = wd.run_watchdog(fake_supabase, dry_run=True)
    ids = [a['lead_id'] for a in res['alerts']]
    assert len(ids) == len(set(ids))


def test_run_watchdog_returns_counts(fake_supabase):
    fake_supabase.set_table_default('leads', [])
    res = wd.run_watchdog(fake_supabase, dry_run=True)
    for k in ('unanswered', 'idle', 'alerts_sent', 'reclaimed', 'inactive_employees'):
        assert k in res['counts']


def test_unassigned_leads_produce_no_alerts(fake_supabase):
    """ليد بلا صاحب مفيش حد نبعتله — بيرجع للبول مش لتنبيه."""
    fake_supabase.set_table_default('leads', [
        {'id': 'L1', 'status': 'new', 'assigned_to': None,
         'last_contact_at': _ago(days=30), 'name': 'ع'},
    ])
    res = wd.run_watchdog(fake_supabase, dry_run=True)
    assert res['alerts'] == []


# ══════════════════════════════════════════════════════════════
#  تنبيه الإدارة — مين واقف
# ══════════════════════════════════════════════════════════════

def test_owner_alert_none_when_everyone_works():
    """مفيش حد واقف = مفيش رسالة. مانبعتش تنبيه فاضي."""
    assert wd.owner_alert([]) is None


def test_owner_alert_names_them_and_counts_leads():
    """
    التنبيه بيقول العدد والأسماء وكام ليد متعلّق — لأن «فيه ناس واقفة»
    لوحدها مش معلومة يتصرّف عليها حد.
    """
    msg = wd.owner_alert([
        {'employee_id': 'a', 'name': 'ريم', 'open_leads': 300, 'days': 7},
        {'employee_id': 'b', 'name': 'سارة', 'open_leads': 120, 'days': 7},
    ])
    assert '2 مندوب' in msg
    assert 'ريم' in msg and 'سارة' in msg
    assert '420' in msg
    assert 'افتح السيستم' in msg


def test_owner_alert_truncates_long_lists():
    """١١ مندوب مايتحطوش بالاسم في إشعار موبايل."""
    msg = wd.owner_alert([
        {'employee_id': str(i), 'name': f'مندوب{i}', 'open_leads': 20, 'days': 7}
        for i in range(11)])
    assert 'و7 غيرهم' in msg
    assert 'مندوب10' not in msg


def test_run_watchdog_exposes_owner_alert(fake_supabase):
    """المفتاح موجود دايماً في النتيجة — الـcaller مايفحصش وجوده."""
    fake_supabase.set_table_default('leads', [])
    fake_supabase.set_table_default('employees', [])
    fake_supabase.set_table_default('actions_log', [])
    assert 'owner_alert' in wd.run_watchdog(fake_supabase, dry_run=True)


# ══════════════════════════════════════════════════════════════
#  نتايج المكالمات
# ══════════════════════════════════════════════════════════════

def test_call_summary_counts_by_outcome(fake_supabase):
    fake_supabase.set_table_default('actions_log', [
        {'details': {'outcome': 'answered'}},
        {'details': {'outcome': 'answered'}},
        {'details': {'outcome': 'no_answer'}},
    ])
    s = wd.call_outcome_summary(fake_supabase)
    assert s['total'] == 3
    assert s['by_outcome']['answered'] == 2
    assert s['answer_rate'] == 66.7


def test_call_summary_excludes_unlogged_from_rate(fake_supabase):
    """
    المكالمات اللي مالهاش نتيجة مابتدخلش في النسبة.

    لو دخلت، الفريق هيبان كأنه بيفشل بينما المشكلة إن حد نسي يسجّل.
    رقم بيتّهم الناس غلط أسوأ من إنه مايبانش.
    """
    fake_supabase.set_table_default('actions_log', [
        {'details': {'outcome': 'answered'}},
        {'details': {}},
        {'details': {}},
    ])
    s = wd.call_outcome_summary(fake_supabase)
    assert s['total'] == 3
    assert s['by_outcome']['غير مسجّل'] == 2
    assert s['answer_rate'] == 100.0


def test_call_summary_handles_no_calls(fake_supabase):
    fake_supabase.set_table_default('actions_log', [])
    assert wd.call_outcome_summary(fake_supabase)['answer_rate'] is None


# ═══════════════════════════════════════════════════════════════
#  السحب كعقوبة على شخص بعينه
# ═══════════════════════════════════════════════════════════════
#  ⚠️ سلّم الحدود بيوصل مندوب لدرجة السحب، وكان بينده الدالة من
#  غير اسمه — فالسحب بيقع على **كل الفريق**. زميل في درجة «وقف»
#  بس كانت ليداته بتتسحب بسبب حكم على حد تاني.
#
#  عقوبة على واحد بتنفّذ على الباقي مش عقوبة، دي عشوائية.

class _CapturingQ:
    """بيسجّل الفلاتر اللي اتحطت — عشان نشوف الاستعلام اتبنى إزاي."""

    def __init__(self, store):
        self.store = store

    def select(self, *a, **k):
        return self

    def eq(self, col, val):
        self.store.setdefault('eq', []).append((col, val))
        return self

    def limit(self, *a, **k):
        return self

    @property
    def not_(self):
        self.store['not_is_called'] = True
        return self

    def is_(self, col, val):
        self.store.setdefault('is_', []).append((col, val))
        return self

    def execute(self):
        class R:
            data = []
        return R()


class _CapturingDB:
    def __init__(self):
        self.store = {}

    def table(self, _):
        return _CapturingQ(self.store)


def test_reclaim_can_target_one_employee():
    """
    لما السحب يبقى عقوبة، لازم يتحصر على اللي اتحكم عليه.
    """
    db = _CapturingDB()
    wd.reclaim_untouched_leads(db, employee_id='emp-1')
    assert ('assigned_to', 'emp-1') in db.store.get('eq', []), \
        'السحب مااتحصرش على المندوب — هيقع على الفريق كله'


def test_reclaim_without_employee_still_scans_everyone():
    """
    ⚠️ الفحص ده بيمنع «نجاح كاذب»: لو الفلتر بقى إجباري بالغلط،
    الحارس اللي بيلف على النظام كله كان هيبطّل يشتغل خالص وكل
    الاختبارات التانية هتعدّي.
    """
    db = _CapturingDB()
    wd.reclaim_untouched_leads(db)
    cols = [c for c, _ in db.store.get('eq', [])]
    assert 'assigned_to' not in cols, 'الحارس العام اتحصر على مندوب'
    assert ('assigned_to', 'null') in db.store.get('is_', []), \
        'الحارس العام بطّل يستثني الليدز اللي ملهاش صاحب'


def test_escalation_passes_the_employee():
    """
    الوصلة نفسها: `_run_target_escalation` لازم يبعت اسم المندوب.
    الدالة ممكن تبقى بتقبل الفلتر ومحدش بيبعته — وساعتها التصليح
    موجود في الكود ومش شغّال في الواقع.
    """
    import ast
    src = open('modules/messaging.py', encoding='utf-8').read()
    body = None
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.FunctionDef) and node.name == '_run_target_escalation':
            body = ast.unparse(node)
    assert body, 'دالة التصعيد اتغيّر اسمها'
    i = body.index('reclaim_untouched_leads')
    assert 'employee_id=' in body[i:i + 200], \
        'التصعيد بينده السحب من غير اسم المندوب'
