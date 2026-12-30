"""Check Dubai reporting windows, scope and totals with synthetic CRM records."""
from datetime import date, datetime
from types import SimpleNamespace

import pytest

import report_dates as dates


def test_days_are_whole_dubai_calendar_days_including_last_day():
    period = dates.report_period(2, end=date(2027, 1, 1))
    assert period.start == date(2026, 12, 31)
    assert period.start_utc == '2026-12-30T20:00:00+00:00'
    assert period.stop_utc == '2027-01-01T20:00:00+00:00'
    assert period.contains('2027-01-01T19:59:59.999999Z')
    assert not period.contains('2027-01-01T20:00Z')
    assert dates.dubai_date('2026-12-31') == date(2026, 12, 31)
    assert dates.dubai_date(datetime(2026, 12, 31, 20)) == date(2027, 1, 1)
    assert dates.dubai_date('2026-12-31T16:00:00-04:00') == date(2027, 1, 1)
    assert dates.dubai_date('invalid') is None
    assert dates.dubai_date(None) is None


@pytest.fixture
def report_db(fake_supabase, monkeypatch):
    """Use the normal auth fixture plus a deliberately tiny server-side row cap."""
    import core
    from tests.conftest import _Chain

    monkeypatch.setattr(dates, 'dubai_today', lambda: date(2027, 1, 1))
    monkeypatch.setattr('modules.reports.dubai_today', dates.dubai_today)
    monkeypatch.setattr(core, 'private_team_member_ids', lambda: {'private-agent'})
    records = {
        'employees': [
            {'role': 'manager', 'id': 'test-user-id', 'full_name': 'Manager', 'is_active': True},
            {'role': 'sales_agent', 'id': 'a', 'full_name': 'A', 'is_active': True},
            {'role': 'telesales', 'id': 'b', 'full_name': 'B', 'is_active': True},
        ],
        'leads': [
            {'id': '1', 'assigned_to': 'a', 'status': 'closed_won', 'created_at': '2026-12-31T20:00:00+00:00'},
            {'id': '2', 'assigned_to': 'a', 'status': 'new', 'created_at': '2027-01-01T19:59:59+00:00'},
            {'id': '3', 'assigned_to': None, 'status': 'new', 'created_at': '2027-01-01T02:00:00+00:00'},
            {'id': '4', 'assigned_to': 'a', 'status': 'new', 'created_at': '2026-12-31T19:59:59+00:00'},
            {'id': '5', 'assigned_to': 'private-agent', 'status': 'new', 'created_at': '2027-01-01T00:00:00+00:00'},
        ],
        'transactions': [
            {'id': 't1', 'agent_id': 'a', 'amount': 2000, 'commission_amount': '80.15',
             'status': 'approved', 'contract_date': '2027-01-01', 'created_at': '2026-03-01',
             'payment_status': 'partial', 'collected_date': '2027-01-01', 'collected_amount': '20.10'},
            {'id': 't2', 'agent_id': 'a', 'amount': 1000, 'commission_amount': '20.10',
             'status': 'completed', 'created_at': '2026-12-31T20:05:00Z', 'payment_status': 'due'},
            {'id': 't3', 'agent_id': 'a', 'amount': 99000, 'commission_amount': 990,
             'status': 'cancelled', 'contract_date': '2027-01-01', 'collected_amount': 990},
            {'id': 't4', 'agent_id': 'b', 'amount': 9000, 'commission_amount': 900,
             'status': 'pending', 'contract_date': '2027-01-01'},
        ],
        'actions_log': [
            {'id': str(i), 'employee_id': 'a', 'xp_earned': 5, 'action': 'call_made',
             'created_at': '2026-12-31T20:00:00+00:00'}
            for i in range(5)
        ],
        'revenues': [
            {'id': 'r1', 'entry_date': '2026-12-01', 'paid_date': '2027-01-01',
             'status': 'paid', 'amount': '100.01'},
            {'id': 'r2', 'entry_date': '2027-01-01', 'status': 'cancelled', 'amount': '99999'},
            {'id': 'r3', 'entry_date': '2027-01-01', 'status': 'pending', 'amount': '99999'},
        ],
        'expenses': [
            {'id': 'e1', 'expense_date': '2027-01-01', 'category': 'ads', 'amount': '10.10', 'status': 'paid'},
            {'id': 'e2', 'expense_date': '2027-01-01', 'category': 'ads', 'amount': '599', 'status': 'cancelled'},
            {'id': 'e3', 'expense_date': '2027-01-02', 'category': 'ads', 'amount': '999', 'status': 'paid'},
        ],
    }
    for row in records['leads']:
        row.update(is_active=True, source='manual', name='customer-secret', phone='private-phone')

    class Query(_Chain):
        def __init__(self, table):
            super().__init__(fake_supabase._store)
            self.table = table
            self.records = records.get(table, [])
            self.offset = 0
            self.page = 2

        def select(self, *args, **kwargs):
            return Query(self.table)

        def range(self, start, stop):
            self.offset, self.page = start, min(self.page, stop - start + 1)
            return self

        def eq(self, key, value):
            self.records = [r for r in self.records if r.get(key) == value]
            return self

        def in_(self, key, values):
            self.records = [r for r in self.records if r.get(key) in values]
            return self

        def gte(self, key, value):
            self.records = [r for r in self.records if r.get(key, '') >= value]
            return self

        def lt(self, key, value):
            self.records = [r for r in self.records if r.get(key, '') < value]
            return self

        def lte(self, key, value):
            self.records = [r for r in self.records if r.get(key, '') <= value]
            return self

        def execute(self):
            rows = self.records[self.offset:self.offset + self.page]
            return SimpleNamespace(data=(rows[0] if rows else None) if self._single else rows,
                                   count=len(self.records))

    monkeypatch.setattr(fake_supabase, 'table', Query)
    return records


def get(client, path):
    return client.get('/api/' + path, headers={'Authorization': 'Bearer test.e30.test'})


def test_master_respects_date_filters_private_leads_and_payment_date(client, report_db):
    response = get(client, 'reports/master?days=1')
    assert response.status_code == 200
    report = response.json['data']
    assert report['period_start'] == report['period_end'] == '2027-01-01'
    assert report['leads']['total'] == 3 and report['leads']['by_source'] == {'manual': 3}
    money = report['financial']
    assert money['deals'] == 2 and money['sales_total'] == 3000
    assert money['commission_total'] == 100.25
    assert money['revenue_total'] == 120.11 and money['expense_total'] == 10.1
    assert money['net_profit'] == 110.01 and money['expense_by_category'] == {'ads': 10.1}
    assert report['employees'][0]['commission'] == 100.25
    assert report['employees'][0]['actions'] == 5


def test_weekly_performance_has_seven_whole_days_and_no_cancelled_deals(client, report_db):
    data = get(client, 'reports/weekly-performance').json['data']
    assert data['period_start'] == '2026-12-26' and data['period_end'] == '2027-01-01'
    assert data['agents'][0]['deals'] == 2 and data['agents'][0]['commission'] == 100.25
    assert data['average']['deals'] == 1 and data['agents'][0]['xp'] == 25
    assert data['average']['commission'] == 50.13


def test_manager_preview_never_returns_customer_rows(client, report_db):
    result = get(client, 'reports/section/leads?days=1')
    assert result.status_code == 200
    page = result.json['data']
    assert page['count'] == 3 and page['rows'] == [] and not page['can_export']
    assert 'customer-secret' not in result.text and 'private-phone' not in result.text
    assert not get(client, 'reports/sections').json['data']['can_export']


def test_owner_gets_all_rows_including_private_and_display_dates_in_dubai(client, report_db):
    report_db['employees'][0]['role'] = 'owner'
    data = get(client, 'reports/section/leads?days=1').json['data']
    assert data['can_export'] and data['count'] == len(data['rows']) == 4
    assert all(r[2] == 'private-phone' and r[-1] == '2027-01-01' for r in data['rows'])
    transactions = get(client, 'reports/section/transactions?days=1').json['data']
    assert transactions['count'] == 4
    assert transactions['totals']['deals'] == 2 and transactions['totals']['sales_total'] == 3000
    assert transactions['totals']['commission_total'] == 100.25
    assert transactions['totals']['collected_total'] == 20.1
    expenses = get(client, 'reports/section/expenses?days=1').json['data']
    assert expenses['totals']['amount'] == 10.1
    assert expenses['groups'][0]['rows'][0][1] == '10.10'
    assert get(client, 'reports/section/revenues?days=1').json['data']['totals']['amount'] == 120.11


@pytest.mark.parametrize('role', ['sales_agent', 'telesales', 'accountant'])
def test_restricted_roles_cannot_view_company_report(client, report_db, role):
    report_db['employees'][0]['role'] = role
    for path in ('reports/master', 'reports/weekly-performance', 'reports/section/leads',
                 'admin/dashboard/stats', 'kpi'):
        assert get(client, path).status_code == 403


def test_dashboard_kpi_and_staff_agree_on_approved_sales(client, report_db):
    dashboard = get(client, 'admin/dashboard/stats').json['data']
    assert dashboard['sales']['today'] == 3
    assert dashboard['sales']['deals'] == len(dashboard['trends']) == 2
    assert dashboard['assigned_count'] == 3 and dashboard['pool_count'] == 1
    assert sum(r['count'] for r in dashboard['pipeline']) == 4
    kpi = get(client, 'kpi').json['data']
    assert kpi['kpis']['monthly_deals'] == 2
    assert kpi['kpis']['monthly_revenue'] == 120.11
    assert kpi['kpis']['conversion_rate'] == 33.3
    assert kpi['team_performance'][0]['value'] == 3000
    staff = get(client, 'staff/targets').json['data']['staff']
    achievement = next(r['achieved'] for r in staff if r['id'] == 'a')
    assert achievement['deals'] == 2 and achievement['commission'] == 100.25
    assert achievement['calls'] == 5


def test_prior_contract_split_receipts_and_stale_ledger_are_never_double_counted(client, report_db):
    report_db['transactions'].append({
        'id': 'history', 'status': 'approved', 'contract_date': '2026-12-01',
        'amount': 5000, 'commission_amount': 100, 'collected_amount': 80, 'agent_id': 'a',
        'collection_history': [{'date': '2026-12-30', 'amount': '50.00'},
                               {'date': '2027-01-01', 'amount': '30.00'}],
    })
    report_db['revenues'].append({'id': 'duplicate', 'transaction_id': 'history',
                                  'entry_date': '2027-01-01', 'status': 'paid', 'amount': '5000'})
    revenue = get(client, 'reports/master?days=1').json['data']['financial']
    assert revenue['deals'] == 2 and revenue['commission_total'] == 100.25
    assert revenue['revenue_total'] == get(client, 'kpi').json['data']['kpis']['monthly_revenue'] == 150.11
    assert get(client, 'reports/master?days=3').json['data']['financial']['revenue_total'] == 200.11
    assert get(client, 'reports/section/revenues?days=1').json['data']['totals']['amount'] == 150.11


def test_cancellation_removes_credit_even_with_legacy_close_actions(client, report_db):
    report_db['transactions'][0]['status'] = 'cancelled'
    report_db['transactions'][1]['status'] = 'cancelled'
    report_db['actions_log'][0]['action'] = 'deal_closed'
    staff = get(client, 'staff/targets').json['data']['staff']
    owner = next(r for r in staff if r['id'] == 'a')
    assert owner['achieved']['deals'] == owner['achieved']['commission'] == 0
    assert get(client, 'admin/dashboard/stats').json['data']['sales']['deals'] == 0
    assert get(client, 'kpi').json['data']['kpis']['monthly_revenue'] == 100.01


def test_invalid_history_fails_closed_without_customer_data(client, report_db):
    report_db['transactions'][0]['collection_history'] = [{'date': '2027-01-01', 'amount': 1}]
    for path in ('reports/master', 'reports/section/transactions', 'reports/section/revenues', 'kpi'):
        response = get(client, path)
        assert response.status_code == 503
        assert 'customer-secret' not in response.text and 'Collection history' not in response.text


def test_backend_failure_cannot_be_reported_as_zero_sales(client, report_db, monkeypatch):
    import modules.reports as reports

    def unavailable():
        raise RuntimeError('customer-secret')

    monkeypatch.setattr(reports, '_transactions', unavailable)
    for path in ('reports/master', 'reports/weekly-performance', 'reports/section/transactions', 'kpi'):
        response = get(client, path)
        assert response.status_code == 503 and 'customer-secret' not in response.text


def test_attendance_uses_local_dates_and_formats_utc_times_in_dubai(client, report_db):
    report_db['employees'][0]['role'] = 'owner'
    report_db['attendance'] = [
        {'id': '1', 'date': '2027-01-01', 'check_in': '2026-12-31T20:01:00Z',
         'check_out': '2027-01-01T19:59:00+00:00', 'employee_id': 'a'},
        {'id': '2', 'date': '2027-01-02', 'employee_id': 'b'},
    ]
    section = get(client, 'reports/section/attendance?days=1').json['data']
    assert section['count'] == 1
    assert section['rows'][0][1:5] == ['2027-01-01', 'A', '00:01', '23:59']


def test_large_summary_counts_do_not_fetch_message_contents(client, report_db):
    report_db['bot_messages'] = [
        {'id': str(i), 'content': 'private', 'created_at': '2027-01-01T03:00:00+00:00'}
        for i in range(15)
    ]
    page = get(client, 'reports/section/bot?days=1').json['data']
    assert page['count'] == 15 and page['rows'] == []
    assert 'private' not in str(page)
