"""Short PostgREST pages must not truncate financial or team reports."""
from types import SimpleNamespace

import pytest


class _Page:
    def __init__(self, rows):
        self.rows = rows
        self.start = 0
        self.keys = []
        self.not_ = self

    def select(self, fields, count=None):
        self.exact = count == 'exact'
        return self

    def order(self, field, **kwargs):
        self.keys.append(field)
        return self

    def eq(self, field, value):
        self.rows = [row for row in self.rows if row[field] == value]
        return self

    def is_(self, field, value):
        assert value == 'null'
        self.rows = [row for row in self.rows if row[field] is not None]
        return self

    def lt(self, key, value):
        self.rows = [r for r in self.rows if r[key] < value]
        return self

    def lte(self, key, value):
        self.rows = [r for r in self.rows if r[key] <= value]
        return self

    def gte(self, key, value):
        self.rows = [r for r in self.rows if r[key] >= value]
        return self

    def range(self, start, end):
        self.start = start
        return self

    def execute(self):
        assert 'id' in self.keys
        return SimpleNamespace(data=self.rows[self.start:self.start + 3],
                               count=len(self.rows) if self.exact else None)


@pytest.fixture
def request_report(admin_supabase, client, monkeypatch):
    from report_dates import dubai_today
    day = dubai_today().isoformat()
    now = day + 'T12:00:00+00:00'
    scores = [84, 78, 72, 66, 60, 54, 48, 42]
    demo = {
        'leads': [dict(id=i, lead_score=value, is_active=i != 9, created_at=now)
                  for i, value in enumerate(scores + [None, 100])],
        'transactions': [dict(id=i, amount=125.5, commission_amount=3,
                              contract_date=day, status='completed', agent_id='test-user-id') for i in range(8)],
        'expenses': [dict(id=i, expense_date=day, amount=5, status='paid', category='other') for i in range(8)],
        'revenues': [dict(id=i, entry_date=day, amount=20, status='paid') for i in range(8)],
        'actions_log': [dict(id=i, employee_id='test-user-id', created_at=now, xp_earned=2) for i in range(8)],
    }
    admin_supabase.set_table_default('employees', [
        {'id': 'test-user-id', 'role': 'admin', 'full_name': 'Synthetic'}])
    table = admin_supabase.table
    monkeypatch.setattr(admin_supabase, 'table',
                        lambda name: _Page(demo[name]) if name in demo else table(name))

    def get(path):
        result = client.get('/api/' + path, headers={'Authorization': 'Bearer fake-token'})
        assert result.status_code == 200, result.get_json()
        return result.get_json()['data']

    return get


def test_preview_scores(request_report):
    result = request_report('analytics/lead-scores')
    assert result['total_scored'] == 8
    assert result['distribution'] == {'0-20': 0, '21-40': 0, '41-60': 4, '61-80': 3, '81-100': 1}


@pytest.mark.parametrize('name', ['transactions', 'revenues', 'expenses'])
def test_section_all_pages(request_report, name):
    assert request_report('reports/section/' + name)['count'] == 8


def test_master_and_weekly_all_pages(request_report):
    result = request_report('reports/master')
    assert result['leads']['total'] == 9
    assert result['financial'] == {
        'deals': 8, 'sales_total': 1004, 'commission_total': 24,
        'revenue_total': 160, 'expense_total': 40, 'net_profit': 120,
        'expense_by_category': {'other': 40},
    }
    weekly = request_report('reports/weekly-performance')
    for team in (result['employees'], weekly['agents']):
        assert team[0]['deals'] == team[0]['actions'] == 8
        assert team[0]['xp'] == 16
        assert team[0]['commission'] == 24


def test_kpi_same_cohort_and_actual_close_dates(admin_supabase, client, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from report_dates import dubai_today
    today = dubai_today()
    first = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    prior = first - timedelta(days=5)
    demo = {
        'leads': [
            dict(id=1, is_active=True, status='closed_won', created_at=prior.isoformat(),
                 last_status_change=first.isoformat()),
            dict(id=2, is_active=True, status='closed_won', created_at=first.isoformat(),
                 last_status_change=first.isoformat()),
            *[dict(id=i+3, is_active=True, status='new', created_at=first.isoformat()) for i in range(3)],
        ],
        'transactions': [dict(id=i, lead_id=i, status='completed' if i <= 2 else 'pending',
                              amount=125.5, commission_amount=1, created_at=first.isoformat())
                         for i in range(1, 9)],
        'revenues': [dict(id=i, amount=125.5, status='paid', entry_date=first.date().isoformat())
                     for i in range(8)],
    }

    admin_supabase.set_table_default('employees', [
        {'id': 'test-user-id', 'role': 'admin', 'full_name': 'Synthetic'}])

    class Dated(_Page):
        def gte(self, column, value):
            self.rows = [r for r in self.rows if r.get(column, '') >= value]
            return self

    table = admin_supabase.table
    monkeypatch.setattr(admin_supabase, 'table',
                        lambda name: Dated(demo[name]) if name in demo else table(name))
    response = client.get('/api/kpi', headers={'Authorization': 'Bearer fake-token'})
    assert response.status_code == 200
    kpi = response.get_json()['data']['kpis']
    assert kpi == dict(monthly_deals=2, conversion_rate=25.0, avg_close_days=2.5, monthly_revenue=1004)
