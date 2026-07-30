"""
التعيين التلقائي للليدز الجديدة.

الباج اللي الاختبارات دي بتقفله: `_auto_assign_lead` كان بيسأل عن
`role = 'agent'` — وهي **مش** قيمة موجودة في نوع `user_role`
(الصح `sales_agent`). الاستعلام كان بيرجّع فاضي دايماً، فكل ليد جاي
من ويبهوك أو واتساب كان بينزل بلا صاحب، و`except: pass` كان بيبلع
السكات. النتيجة: ٩,١٥٥ ليد من ٩,٦٢٩ ملهمش صاحب.

الدرس: الاستعلام بقيمة دور غلط مابيرميش استثناء — بيرجّع فاضي.
والصمت التام في `except` بيخلّي ده يعدّي شهور.
"""

import app as app_module

VALID_ROLE = 'sales_agent'


def test_auto_assign_queries_the_real_role_value(fake_supabase):
    """لازم يسأل عن sales_agent — 'agent' مش قيمة موجودة في الـenum."""
    fake_supabase.set_table_default('employees', [{'id': 'agent-1'}])
    app_module._auto_assign_lead('lead-1')
    role_filters = [c['filters'].get('role') for c in fake_supabase.calls()
                    if 'role' in (c.get('filters') or {})]
    assert role_filters, 'المفروض يفلتر بالدور'
    assert VALID_ROLE in role_filters
    assert 'agent' not in role_filters


def test_auto_assign_sets_assigned_to(fake_supabase):
    fake_supabase.set_table_default('employees', [{'id': 'agent-1'}])
    app_module._auto_assign_lead('lead-1')
    updates = [c['data'] for c in fake_supabase.calls()
               if c.get('op') == 'update' and isinstance(c.get('data'), dict)]
    assert any(u.get('assigned_to') == 'agent-1' for u in updates), \
        'الليد لازم يتعيّن للمندوب'


def test_no_active_agents_leaves_lead_in_pool(fake_supabase):
    """مفيش مندوبين = الليد يفضل في البول، من غير ما ينكسر أي حاجة."""
    fake_supabase.set_table_default('employees', [])
    app_module._auto_assign_lead('lead-1')
    updates = [c['data'] for c in fake_supabase.calls()
               if c.get('op') == 'update' and isinstance(c.get('data'), dict)]
    assert not any('assigned_to' in u for u in updates)


def test_failure_is_logged_not_swallowed(fake_supabase, caplog):
    """
    الصمت هو اللي خلّى الباج يعيش. أي فشل لازم يظهر في اللوج.
    """
    fake_supabase.set_table_default('employees', [])
    with caplog.at_level('WARNING'):
        app_module._auto_assign_lead('lead-1')
    assert any('auto-assign' in r.message or 'auto-assign' in str(r.msg)
               for r in caplog.records), 'لازم يتسجّل تحذير'
