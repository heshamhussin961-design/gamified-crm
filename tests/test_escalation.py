"""Tests for the employee handoff escalation engine."""

from datetime import datetime, timezone

import escalation


def _dt(hour):
    return datetime(2026, 6, 9, hour, 0, tzinfo=timezone.utc)


def test_is_quiet_hours():
    assert escalation.is_quiet_hours(_dt(23))   # 11pm -> quiet
    assert escalation.is_quiet_hours(_dt(2))    # 2am -> quiet
    assert not escalation.is_quiet_hours(_dt(10))  # 10am -> active
    assert not escalation.is_quiet_hours(_dt(8))   # 8am boundary -> active


def test_recommend_action():
    assert escalation.recommend_action(80, None) == 'call'
    assert escalation.recommend_action(30, None) == 'whatsapp'
    assert escalation.recommend_action(10, 'call') == 'call'
    assert escalation.recommend_action(90, 'drop') == 'whatsapp'


def test_build_message_has_advice_and_name():
    msg = escalation.build_employee_message({
        'customer_name': 'أحمد', 'customer_phone': '201000',
        'summary': 'شقة JBR 2 مليون', 'ai_score': 80, 'recommended_action': 'call',
        'reminders_sent': 0,
    })
    assert 'أحمد' in msg and 'اتصل' in msg and 'JBR' in msg
    # reminder variant
    msg2 = escalation.build_employee_message({'reminders_sent': 2, 'ai_score': 30,
                                              'recommended_action': 'whatsapp'})
    assert 'تذكير' in msg2 and 'واتساب' in msg2


def test_create_handoff(fake_supabase):
    escalation.create_handoff(
        fake_supabase, lead_id='L1', employee_id='E1', customer_phone='201000',
        customer_name='أحمد', summary='شقة', recommended_action='call',
        ai_score=80, account_id='ACC1', chat_jid='201000@s.whatsapp.net')
    inserts = [c for c in fake_supabase.calls() if c.get('op') == 'insert']
    assert inserts and inserts[0]['data']['employee_id'] == 'E1'


def test_acknowledge_matches_employee_and_closes(fake_supabase):
    fake_supabase.set_table_default('employees', [{'id': 'E1'}])
    fake_supabase.set_table_default('lead_handoffs', [{'id': 'H1'}])
    res = escalation.acknowledge(fake_supabase, '201111', 'خلاص بقى معايا')
    assert res['acked'] == 1 and res['employee_id'] == 'E1'
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    assert any((c.get('data') or {}).get('status') == 'acknowledged' for c in updates)


def test_acknowledge_ignores_non_employee(fake_supabase):
    fake_supabase.set_table_default('employees', [])  # not an employee number
    res = escalation.acknowledge(fake_supabase, '209999', 'خلاص بقى معايا')
    assert res['acked'] == 0


def test_acknowledge_ignores_non_ack_text(fake_supabase):
    fake_supabase.set_table_default('employees', [{'id': 'E1'}])
    res = escalation.acknowledge(fake_supabase, '201111', 'ممكن تفاصيل اكتر')
    assert res['acked'] == 0


def test_send_next_pending(fake_supabase):
    fake_supabase.set_table_default('lead_handoffs', [
        {'id': 'H2', 'employee_id': 'E1', 'account_id': 'ACC1',
         'customer_name': 'سارة', 'customer_phone': '202', 'reminders_sent': 0}])
    fake_supabase.set_table_default('employees', [{'whatsapp': '201111'}])
    sent = []
    ok = escalation.send_next_pending(fake_supabase, 'E1',
                                      lambda acc, to, txt: sent.append((acc, to)),
                                      now=_dt(10))
    assert ok and sent and sent[0][1] == '201111'


def test_run_escalations_quiet_hours_skips(fake_supabase):
    res = escalation.run_escalations(fake_supabase, lambda *a: None, now=_dt(23))
    assert res.get('skipped') == 'quiet_hours'


def test_run_escalations_sends_due(fake_supabase):
    fake_supabase.set_table_default('lead_handoffs', [
        {'id': 'H1', 'employee_id': 'E1', 'account_id': 'ACC1', 'customer_name': 'x',
         'customer_phone': '202', 'reminders_sent': 0, 'last_reminder_at': None}])
    fake_supabase.set_table_default('employees', [{'whatsapp': '201111'}])
    sent = []
    res = escalation.run_escalations(fake_supabase, lambda acc, to, txt: sent.append(to), now=_dt(10))
    assert res['sent'] == 1 and sent == ['201111']


def test_employee_stats(fake_supabase):
    fake_supabase.set_table_default('employees', [
        {'id': 'E1', 'full_name': 'محمد', 'whatsapp': '201', 'total_calls': 5, 'total_messages': 12}])
    fake_supabase.set_table_default('lead_handoffs', [
        {'employee_id': 'E1', 'status': 'pending', 'customer_name': 'a', 'customer_phone': '1'},
        {'employee_id': 'E1', 'status': 'acknowledged', 'customer_name': 'b', 'customer_phone': '2'}])
    fake_supabase.set_table_default('actions_log', [
        {'employee_id': 'E1', 'action': 'follow_up'},
        {'employee_id': 'E1', 'action': 'call_made'}])
    stats = escalation.employee_stats(fake_supabase)
    assert stats and stats[0]['customers_total'] == 2
    assert stats[0]['customers_waiting'] == 1
    assert stats[0]['calls'] == 5 and stats[0]['whatsapp_messages'] == 12


def test_reminder_interval_is_15():
    import escalation
    assert escalation.REMINDER_MINUTES == 15


def test_notify_management_sends_to_managers(fake_supabase):
    import escalation
    fake_supabase.set_table_default('employees', [
        {'id': 'm1', 'full_name': 'مدير', 'whatsapp': '201111', 'role': 'manager'},
        {'id': 'a1', 'full_name': 'عمر', 'whatsapp': '202222', 'role': 'admin'},
    ])
    sent = []
    def fake_send(acc, to, text):
        sent.append((to, text))
    out = escalation.notify_management(
        fake_supabase, fake_send, account_id='ACC1',
        customer_phone='209999', customer_name='أحمد', complaint_text='خدمة سيئة')
    assert out['notified'] == 2
    assert {t[0] for t in sent} == {'201111', '202222'}
    assert all('تصعيد' in t[1] for t in sent)


# ═══════════════════════════════════════════════════════════════
#  التحويل لازم يحصل فعلاً — مش يتقال بس
# ═══════════════════════════════════════════════════════════════
#
#  ⚠️ الاختبارات دي بتحرس عطل حقيقي اتكشف بقياس على الإنتاج يوم
#  ١٠ سبتمبر ٢٠٢٦: `create_handoff` كان بيعمل صف تحويل ويبعت
#  إشعار، و**مايلمسش** `leads.assigned_to`.
#
#  البوت يقول للعميل «هوصّلك بمازن»، ومازن ياخد إشعار، ويفتح
#  النظام ومايلاقيش الليد — لأنه لسه متسند لبشير.
#
#  الأرقام وقتها: ٢١ من ٣٤ تحويل (٦٢٪) كان الليد فيهم متسند لحد
#  تاني. يعني أغلب التحويلات كانت كلام.

def test_handoff_actually_assigns_the_lead(fake_supabase):
    """⚠️ ده جوهر الحكاية: التحويل يغيّر صاحب الليد فعلاً."""
    # الفيك بيرجّع الحمولة نفسها للإدراج، وPostgREST بيرجّع قايمة —
    # فبنظبّط رد الجدول عشان الشكل يبقى زي الحقيقي.
    fake_supabase.set_table_default('lead_handoffs', [{'id': 'H1'}])
    fake_supabase.set_table_default('leads', [{'assigned_to': 'E1'}])
    escalation.create_handoff(
        fake_supabase, lead_id='L1', employee_id='E1', customer_phone='201000',
        customer_name='أحمد', summary='شقة', recommended_action='call',
        ai_score=80, account_id='ACC1', chat_jid='201000@s.whatsapp.net')

    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    assert any((c.get('data') or {}).get('assigned_to') == 'E1' for c in updates), \
        'التحويل مابيسندش الليد — الموظف هياخد إشعار بليد مش هيلاقيه'


def test_handoff_takes_the_lead_from_its_current_owner(fake_supabase):
    """
    ⚠️ الإسناد لازم يحصل **حتى لو** الليد متسند لحد تاني — ده معنى
    التحويل. ده كان الوضع الغالب في الإنتاج: ٢١ حالة الليد فيها
    عند موظف والتحويل رايح لموظف تاني.
    """
    fake_supabase.set_table_default('leads', [{'assigned_to': 'E_NEW'}])
    ok = escalation.assign_lead_to(fake_supabase, 'L1', 'E_NEW')
    assert ok
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    assert any((c.get('data') or {}).get('assigned_to') == 'E_NEW' for c in updates)


def test_assignment_reports_failure_instead_of_assuming_success(fake_supabase):
    """
    ⚠️ الكتابة ممكن تعدّي من غير ما تغيّر أي صف. لو صدّقنا إن
    التحديث نجح، بنرجع لنفس العطل بالظبط — بس بكود شكله متصلّح.
    """
    fake_supabase.set_table_default('leads', [{'assigned_to': 'SOMEONE_ELSE'}])
    assert escalation.assign_lead_to(fake_supabase, 'L1', 'E1') is False


def test_no_employee_means_no_assignment(fake_supabase):
    """تحويل من غير موظف مايسندش الليد لحد — وقع ٣ مرات في الإنتاج."""
    assert escalation.assign_lead_to(fake_supabase, 'L1', None) is False
    assert escalation.assign_lead_to(fake_supabase, None, 'E1') is False
