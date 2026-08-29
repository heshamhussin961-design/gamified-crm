"""
اختبارات الوحدة المالية / المحاسبة.

تغطي: المصروفات، دفعات الفواتير، صرف العمولات، التقارير، ودور المحاسب.
تستخدم FakeSupabase — لا تتصل بالشبكة إطلاقاً.
"""

import pytest

AUTH = {'Authorization': 'Bearer test-token'}


@pytest.fixture
def accountant_supabase(fake_supabase):
    """FakeSupabase بدور محاسب — يمرّر فحوصات الصلاحية المالية."""
    fake_supabase.set_table_default('employees', {'role': 'accountant', 'id': 'test-user-id'})
    return fake_supabase


@pytest.fixture
def agent_supabase(fake_supabase):
    """FakeSupabase بدور موظف مبيعات — مرفوض من الوحدة المالية."""
    fake_supabase.set_table_default('employees', {'role': 'sales_agent', 'id': 'test-user-id'})
    return fake_supabase


# ═══════════════════════ المصروفات ═══════════════════════

def test_list_expenses_returns_summary(client, admin_supabase):
    admin_supabase.set_table_default('expenses', [
        {'id': '1', 'category': 'rent', 'amount': 5000, 'status': 'paid'},
        {'id': '2', 'category': 'marketing', 'amount': 1500, 'status': 'pending'},
        {'id': '3', 'category': 'rent', 'amount': 2000, 'status': 'approved'},
    ])
    res = client.get('/api/expenses', headers=AUTH)
    assert res.status_code == 200
    data = res.get_json()['data']
    assert data['summary']['total_count'] == 3
    assert data['summary']['total_amount'] == 8500
    assert data['summary']['pending_amount'] == 1500
    assert data['summary']['paid_amount'] == 5000
    assert data['summary']['by_category'] == {'rent': 7000, 'marketing': 1500}


def test_list_expenses_forbidden_for_agent(client, agent_supabase):
    res = client.get('/api/expenses', headers=AUTH)
    assert res.status_code == 403


def test_create_expense_requires_description(client, admin_supabase):
    res = client.post('/api/expenses', json={'amount': 100}, headers=AUTH)
    assert res.status_code == 400
    assert 'وصف' in res.get_json()['message']


def test_create_expense_rejects_zero_amount(client, admin_supabase):
    res = client.post('/api/expenses', json={'description': 'إيجار', 'amount': 0}, headers=AUTH)
    assert res.status_code == 400


def test_create_expense_rejects_bad_category(client, admin_supabase):
    res = client.post(
        '/api/expenses',
        json={'description': 'حاجة', 'amount': 50, 'category': 'nonsense'},
        headers=AUTH,
    )
    assert res.status_code == 400


def test_create_expense_persists_row(client, admin_supabase):
    res = client.post('/api/expenses', json={
        'description': 'إيجار المكتب', 'amount': 12000,
        'category': 'rent', 'vendor': 'برج الصائب', 'payment_method': 'bank',
    }, headers=AUTH)
    assert res.status_code == 201
    inserts = [c for c in admin_supabase.calls() if c['op'] == 'insert']
    row = inserts[0]['data']
    assert row['description'] == 'إيجار المكتب'
    assert row['amount'] == 12000
    assert row['category'] == 'rent'
    assert row['status'] == 'pending'
    assert row['created_by'] == 'test-user-id'
    assert row['expense_no'].startswith('EXP-')


def test_approve_expense_stamps_approver(client, admin_supabase):
    res = client.post('/api/expenses/exp-1/status', json={'status': 'approved'}, headers=AUTH)
    assert res.status_code == 200
    updates = [c for c in admin_supabase.calls() if c['op'] == 'update']
    assert updates[0]['data']['status'] == 'approved'
    assert updates[0]['data']['approved_by'] == 'test-user-id'
    assert 'approved_at' in updates[0]['data']


def test_expense_status_rejects_unknown_value(client, admin_supabase):
    res = client.post('/api/expenses/exp-1/status', json={'status': 'whatever'}, headers=AUTH)
    assert res.status_code == 400


def test_update_expense_ignores_unknown_fields(client, admin_supabase):
    res = client.patch(
        '/api/expenses/exp-1',
        json={'amount': 999, 'status': 'paid', 'hacker': 'x'},
        headers=AUTH,
    )
    assert res.status_code == 200
    updates = [c for c in admin_supabase.calls() if c['op'] == 'update']
    assert updates[0]['data'] == {'amount': 999}


def test_delete_expense(client, admin_supabase):
    res = client.delete('/api/expenses/exp-1', headers=AUTH)
    assert res.status_code == 200
    assert any(c['op'] == 'delete' for c in admin_supabase.calls())


# ═══════════════════════ دفعات الفواتير ═══════════════════════

def test_record_payment_calls_rpc_with_args(client, admin_supabase):
    admin_supabase.set_rpc_response('record_invoice_payment', {
        'amount_paid': 500, 'remaining': 0, 'status': 'paid',
    })
    res = client.post('/api/invoices/inv-1/payments', json={
        'amount': 500, 'payment_method': 'cash', 'reference': 'REC-9',
    }, headers=AUTH)
    assert res.status_code == 201
    rpc = admin_supabase.rpc_calls()[0]
    assert rpc['name'] == 'record_invoice_payment'
    assert rpc['args']['p_invoice_id'] == 'inv-1'
    assert rpc['args']['p_amount'] == 500
    assert rpc['args']['p_payment_method'] == 'cash'
    assert rpc['args']['p_recorded_by'] == 'test-user-id'


def test_record_payment_rejects_zero(client, admin_supabase):
    res = client.post('/api/invoices/inv-1/payments', json={'amount': 0}, headers=AUTH)
    assert res.status_code == 400
    assert admin_supabase.rpc_calls() == []


def test_list_invoice_payments_totals(client, admin_supabase):
    admin_supabase.set_table_default('invoice_payments', [
        {'id': 'p1', 'amount': 300}, {'id': 'p2', 'amount': 200},
    ])
    res = client.get('/api/invoices/inv-1/payments', headers=AUTH)
    assert res.status_code == 200
    assert res.get_json()['data']['total_paid'] == 500


# ═══════════════════════ العمولات ═══════════════════════

def test_commissions_statement_aggregates_per_agent(client, admin_supabase):
    admin_supabase.set_table_default('transactions', [
        {'agent_id': 'a1', 'commission_amount': 1000, 'commission_paid': True},
        {'agent_id': 'a1', 'commission_amount': 500,  'commission_paid': False},
        {'agent_id': 'a2', 'commission_amount': 800,  'commission_paid': False},
        {'agent_id': None, 'commission_amount': 999,  'commission_paid': False},
    ])
    res = client.get('/api/commissions/statement', headers=AUTH)
    assert res.status_code == 200
    data = res.get_json()['data']
    agents = {a['agent_id']: a for a in data['agents']}
    assert agents['a1']['earned'] == 1500
    assert agents['a1']['paid'] == 1000
    assert agents['a1']['pending'] == 500
    assert agents['a1']['deals_count'] == 2
    assert agents['a2']['pending'] == 800
    # الصف اللي مالوش agent_id يتجاهل
    assert None not in agents
    assert data['summary']['total_pending'] == 1300


def test_agent_can_see_own_statement(client, fake_supabase):
    fake_supabase.set_table_default('transactions', [
        {'agent_id': 'test-user-id', 'commission_amount': 700, 'commission_paid': False},
    ])
    res = client.get('/api/commissions/statement/test-user-id', headers=AUTH)
    assert res.status_code == 200
    assert res.get_json()['data']['summary']['pending'] == 700


def test_agent_cannot_see_other_statement(client, agent_supabase):
    res = client.get('/api/commissions/statement/someone-else', headers=AUTH)
    assert res.status_code == 403


def test_accountant_can_see_other_statement(client, accountant_supabase):
    res = client.get('/api/commissions/statement/someone-else', headers=AUTH)
    assert res.status_code == 200


def test_create_payout_calls_rpc(client, admin_supabase):
    admin_supabase.set_rpc_response('create_commission_payout', {
        'payout_no': 'PAY-1', 'amount': 1500, 'deals_count': 2,
    })
    res = client.post('/api/payouts', json={
        'agent_id': 'a1', 'period_start': '2026-01-01', 'period_end': '2026-01-31',
    }, headers=AUTH)
    assert res.status_code == 201
    rpc = admin_supabase.rpc_calls()[0]
    assert rpc['name'] == 'create_commission_payout'
    assert rpc['args']['p_agent_id'] == 'a1'
    assert rpc['args']['p_period_start'] == '2026-01-01'
    assert rpc['args']['p_created_by'] == 'test-user-id'


def test_create_payout_requires_agent(client, admin_supabase):
    res = client.post('/api/payouts', json={}, headers=AUTH)
    assert res.status_code == 400
    assert admin_supabase.rpc_calls() == []


def test_payout_creation_forbidden_for_manager(client, fake_supabase):
    """المدير يشوف بس — الصرف للأدمن والمحاسب."""
    fake_supabase.set_table_default('employees', {'role': 'manager', 'id': 'test-user-id'})
    res = client.post('/api/payouts', json={'agent_id': 'a1'}, headers=AUTH)
    assert res.status_code == 403


def test_update_payout_marks_paid(client, admin_supabase):
    res = client.patch('/api/payouts/po-1', json={'status': 'paid'}, headers=AUTH)
    assert res.status_code == 200
    updates = [c for c in admin_supabase.calls() if c['op'] == 'update']
    assert updates[0]['data']['status'] == 'paid'
    assert 'paid_at' in updates[0]['data']


# ═══════════════════════ التقارير ═══════════════════════

def test_finance_summary_computes_net_profit(client, admin_supabase):
    admin_supabase.set_table_default('transactions', [
        {'amount': 1000000, 'commission_amount': 20000, 'commission_paid': True},
        {'amount': 500000,  'commission_amount': 10000, 'commission_paid': False},
    ])
    admin_supabase.set_table_default('invoices', [
        {'total': 30000, 'amount_paid': 18000},
    ])
    admin_supabase.set_table_default('expenses', [
        {'category': 'rent', 'amount': 12000},
        {'category': 'marketing', 'amount': 3000},
    ])
    res = client.get('/api/finance/summary', headers=AUTH)
    assert res.status_code == 200
    d = res.get_json()['data']
    assert d['sales_volume'] == 1500000
    assert d['gross_revenue'] == 30000
    assert d['deals_count'] == 2
    assert d['invoiced'] == 30000
    assert d['collected'] == 18000
    assert d['outstanding'] == 12000
    assert d['expenses'] == 15000
    assert d['commissions_paid'] == 20000
    assert d['commissions_due'] == 10000
    assert d['net_profit'] == 15000  # 30000 إيراد - 15000 مصروفات


def test_finance_summary_handles_empty_data(client, admin_supabase):
    res = client.get('/api/finance/summary', headers=AUTH)
    assert res.status_code == 200
    d = res.get_json()['data']
    assert d['net_profit'] == 0
    assert d['deals_count'] == 0


def test_finance_summary_passes_period(client, admin_supabase):
    res = client.get('/api/finance/summary?from=2026-01-01&to=2026-03-31', headers=AUTH)
    assert res.status_code == 200
    assert res.get_json()['data']['period'] == {'from': '2026-01-01', 'to': '2026-03-31'}


def test_finance_report_ranks_top_agents(client, admin_supabase):
    admin_supabase.set_table_default('transactions', [
        {'agent_id': 'a1', 'amount': 100, 'commission_amount': 50},
        {'agent_id': 'a2', 'amount': 200, 'commission_amount': 90},
    ])
    res = client.get('/api/finance/report', headers=AUTH)
    assert res.status_code == 200
    top = res.get_json()['data']['top_agents']
    assert top[0]['agent_id'] == 'a2'
    assert top[0]['commission'] == 90


def test_finance_report_forbidden_for_agent(client, agent_supabase):
    assert client.get('/api/finance/report', headers=AUTH).status_code == 403


def test_finance_export_returns_xlsx(client, admin_supabase):
    res = client.get('/api/finance/export', headers=AUTH)
    assert res.status_code == 200
    assert 'spreadsheetml' in res.headers['Content-Type']
    assert res.data[:2] == b'PK'  # ملف xlsx = أرشيف zip


# ═══════════════════════ دور المحاسب ═══════════════════════

def test_accountant_role_accepted_on_create(client, admin_supabase):
    import app
    created = {}

    class _FakeAdminAuth:
        @staticmethod
        def create_user(payload):
            created.update(payload)
            import types
            return types.SimpleNamespace(user=types.SimpleNamespace(id='new-uid'))

    admin_supabase.auth.admin = _FakeAdminAuth()
    res = client.post('/api/admin/employees', json={
        'email': 'accountant@al-saeb-crm.online',
        'password': 'StrongPass123',
        'full_name': 'محاسب الشركة',
        'role': 'accountant',
    }, headers=AUTH)
    assert res.status_code in (200, 201), res.get_json()
    assert created['user_metadata']['role'] == 'accountant'
    upserts = [c for c in admin_supabase.calls() if c['op'] == 'upsert']
    assert upserts[-1]['data']['role'] == 'accountant'
    assert upserts[-1]['data']['title'] == 'محاسب'
    assert 'accountant' in app.VALID_ROLES


def test_unknown_role_rejected(client, admin_supabase):
    res = client.post('/api/admin/employees', json={
        'email': 'x@y.com', 'password': 'StrongPass123',
        'full_name': 'X', 'role': 'ceo',
    }, headers=AUTH)
    assert res.status_code == 400


def test_accountant_can_manage_expenses(client, accountant_supabase):
    res = client.post('/api/expenses', json={
        'description': 'اشتراك برنامج', 'amount': 400, 'category': 'software',
    }, headers=AUTH)
    assert res.status_code == 201


def test_accountant_can_view_payouts(client, accountant_supabase):
    assert client.get('/api/payouts', headers=AUTH).status_code == 200
