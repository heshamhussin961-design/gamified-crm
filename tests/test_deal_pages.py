"""Transaction pages and totals on synthetic records only."""
from types import SimpleNamespace

import pytest

AUTH = {'Authorization': 'Bearer test-token'}


class Deals:
    def __init__(self, rows):
        self.rows = rows
        self.sorts = []
        self.start = self.end = 0

    def select(self, fields, **kwargs):
        return self

    def eq(self, field, value):
        self.rows = [r for r in self.rows if r[field] == value]
        return self

    def order(self, column, desc):
        self.sorts.append((column, desc))
        return self

    def range(self, start, end):
        self.start, self.end = start, end
        return self

    def limit(self, count):
        return self.range(0, count - 1)

    def execute(self):
        if self.start and self.start >= len(self.rows):
            error = ValueError('Out of range')
            error.code = 'PGRST103'
            raise error
        rows = self.rows[:]
        for field, reverse in reversed(self.sorts):
            rows.sort(key=lambda r: r[field], reverse=reverse)
        return SimpleNamespace(data=rows[self.start:self.end+1], count=len(rows))


def row(i, **edit):
    return dict(dict(id=i, contract_date='2026-02-14', created_at='2026-03-12', agent_id='test-user-id',
                     type='sale', status='pending', amount='100.20', commission_amount='10.10'), **edit)


def seed(monkeypatch, rows):
    import modules.accounting as acc
    monkeypatch.setattr(acc, 'db', SimpleNamespace(table=lambda name: Deals(rows)))
    monkeypatch.setattr(acc, '_can_see_all_transactions', lambda: False)


def get(client, **params):
    r = client.get('/api/transactions', headers=AUTH, query_string=params)
    assert r.status_code == 200
    return r.get_json()['data']


def test_paging_beyond_2000_and_last_page_after_record_count_changes(client, monkeypatch):
    seed(monkeypatch, [row(i, status='approved') for i in range(2003)])
    data = get(client, page=21, per_page=100)
    assert [r['id'] for r in data['transactions']] == [2, 1, 0]
    assert (data['total'], data['page'], data['per_page']) == (2003, 21, 100)
    assert data['summary']['total_amount'] == 300.60
    assert data['summary']['total_commission'] == 30.30
    assert get(client, page=22, per_page=100)['total'] == 2003
    assert len(get(client)['transactions']) == 2003


def test_filtered_deals_and_money_share_scope_and_exclude_cancelled_values(client, monkeypatch):
    seed(monkeypatch, [row(1, status='approved'), row(2, type='rent'), row(3, status='cancelled'),
                       row(4, agent_id='another'), row(5, amount=500, commission_amount=50)])
    data = get(client, page=1, per_page=24, type='sale')
    assert data['total'] == 3
    assert data['summary'] == {'total_count': 1, 'row_count': 3, 'total_amount': 100.20,
                               'total_commission': 10.10, 'total_collected': 0,
                               'outstanding': 10.10, 'pending_count': 1}
    assert get(client, page=1, per_page=24, type='sale', status='pending')['total'] == 1
    assert get(client, page=1, per_page=24, type='rent', status='approved')['transactions'] == []


@pytest.mark.parametrize('query', ['page=0', 'page=invalid', 'per_page=-1'])
def test_invalid_page(client, monkeypatch, query):
    seed(monkeypatch, [])
    assert client.get('/api/transactions?' + query, headers=AUTH).status_code == 400


def test_failure_not_a_successful_empty_ledger(client, monkeypatch):
    def unavailable(self):
        raise RuntimeError('synthetic error')
    seed(monkeypatch, [])
    monkeypatch.setattr(Deals, 'execute', unavailable)
    r = client.get('/api/transactions?page=1', headers=AUTH)
    assert r.status_code == 503
    assert 'synthetic error' not in r.get_data(as_text=True)
