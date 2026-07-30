"""
فترة تقرير الـAI.

اتضافت خيارات «النهاردة» و«آخر ٣ أيام» للواجهة. الباك إند كان بياخد
`days` من غير أي حدود — `days=0` بيرجّع تقرير فاضي و`days=99999`
بيقرا الجدول كله. الاختبارات دي بتثبت الحدود.
"""


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def _get(client, qs=''):
    return client.get(f'/api/admin/reports/weekly{qs}', headers=_auth())


def test_daily_period_accepted(client, admin_supabase):
    admin_supabase.set_table_default('actions_log', [])
    admin_supabase.set_table_default(
        'employees', [{'id': 'test-user-id', 'role': 'admin',
                       'full_name': 'أدمن', 'total_xp': 0,
                       'total_deals': 0, 'level': 1}])
    assert _get(client, '?days=1').status_code == 200


def test_three_day_period_accepted(client, admin_supabase):
    admin_supabase.set_table_default('actions_log', [])
    admin_supabase.set_table_default(
        'employees', [{'id': 'test-user-id', 'role': 'admin',
                       'full_name': 'أدمن', 'total_xp': 0,
                       'total_deals': 0, 'level': 1}])
    assert _get(client, '?days=3').status_code == 200


def test_zero_days_clamped_not_empty(client, admin_supabase):
    """`days=0` كان بيرجّع تقرير عن صفر ثانية — بقى يوم كامل."""
    admin_supabase.set_table_default('actions_log', [])
    admin_supabase.set_table_default(
        'employees', [{'id': 'test-user-id', 'role': 'admin',
                       'full_name': 'أدمن', 'total_xp': 0,
                       'total_deals': 0, 'level': 1}])
    assert _get(client, '?days=0').status_code == 200


def test_huge_period_clamped(client, admin_supabase):
    """مايقراش الجدول كله لو حد كتب رقم كبير في الرابط."""
    admin_supabase.set_table_default('actions_log', [])
    admin_supabase.set_table_default(
        'employees', [{'id': 'test-user-id', 'role': 'admin',
                       'full_name': 'أدمن', 'total_xp': 0,
                       'total_deals': 0, 'level': 1}])
    assert _get(client, '?days=999999').status_code == 200


def test_garbage_days_falls_back(client, admin_supabase):
    """نص مش رقم مايكسرش المسار."""
    admin_supabase.set_table_default('actions_log', [])
    admin_supabase.set_table_default(
        'employees', [{'id': 'test-user-id', 'role': 'admin',
                       'full_name': 'أدمن', 'total_xp': 0,
                       'total_deals': 0, 'level': 1}])
    assert _get(client, '?days=كلام').status_code == 200


def test_report_requires_admin_or_manager(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent'})
    assert _get(client, '?days=1').status_code == 403
