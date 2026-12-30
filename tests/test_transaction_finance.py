"""Transaction, commission, cash and ledger must describe the same deal."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

AUTH = {'Authorization': 'Bearer test.e30.test'}
KEY = '11a7ef39-3636-4c6a-9349-1dff625b5d01'
DEAL = {
    'id': 'deal', 'status': 'approved', 'type': 'sale', 'amount': '1000.50',
    'commission_rate': '10', 'commission_amount': '100.05', 'contract_date': '2026-02-01',
    'payment_status': 'partial', 'collected_amount': '20.03', 'collected_date': '2026-03-02',
    'finance_revision': 1, 'agent_id': 'test-user-id',
}


@pytest.fixture
def books(admin_supabase):
    admin_supabase.set_table_default('transactions', [
        DEAL, dict(DEAL, id='cancel', status='cancelled'), dict(DEAL, id='wait', status='pending'),
    ])
    admin_supabase.set_table_default('revenues', [
        {'id': 'linked', 'transaction_id': 'deal', 'status': 'pending', 'amount': '90.00'},
        {'id': 'orphan', 'transaction_id': 'cancel', 'status': 'paid', 'amount': '35.00'},
        {'id': 'manual', 'entry_date': '2026-04-01', 'amount': '10.01', 'status': 'paid'},
    ])
    admin_supabase.set_table_default('expenses', [
        {'id': 'rent', 'expense_date': '2026-02-01', 'amount': '5.04', 'status': 'pending'},
        {'id': 'void', 'expense_date': '2026-02-01', 'amount': '99', 'status': 'cancelled'},
    ])
    return admin_supabase


def test_books_reconcile_partial_receipts_pending_manual_and_cancellation(client, books):
    def read(path):
        response = client.get('/api/' + path, headers=AUTH)
        assert response.status_code == 200, response.get_json()
        return response.get_json()['data']

    tx = read('transactions')['summary']
    assert (tx['total_amount'], tx['total_commission'], tx['total_collected']) == (1000.5, 100.05, 20.03)
    assert (tx['total_count'], tx['pending_count']) == (1, 1)
    revenue = read('revenues')
    assert (revenue['total'], revenue['paid'], revenue['pending']) == (110.06, 30.04, 80.02)
    assert [r['transaction_id'] for r in revenue['revenues'] if r.get('status') != 'cancelled'
            and r.get('transaction_id')] == ['deal']
    account = read('accounts/overview')
    k = account['kpis']
    assert (k['deal_volume'], k['revenue'], k['collected'], k['outstanding']) == (1000.5, 100.05, 20.03, 80.02)
    assert (k['revenue_total'], k['revenue_paid'], k['expenses'], k['net_profit']) == (110.06, 30.04, 5.04, 25)
    assert {m['month']: m['paid_revenue'] for m in account['monthly']} == {
        '2026-02': 0, '2026-03': 20.03, '2026-04': 10.01,
    }
    ledger = read('accounts/ledger-overview')['kpis']
    assert (ledger['revenue_paid'], ledger['revenue_pending'], ledger['net_profit']) == (30.04, 80.02, 25)
    assert read('accounting/summary')['net'] == 25


def test_payments_preserve_prior_collections_and_dates():
    from transaction_finance import collected, payments
    tx = dict(DEAL, collected_amount='100.05', payment_status='collected', collection_history=[
        {'date': '2026-03-02', 'amount': '20.03'}, {'date': '2026-04-18', 'amount': '80.02'},
    ])
    assert list(payments(tx)) == [(date(2026, 3, 2), Decimal('20.03')), (date(2026, 4, 18), Decimal('80.02'))]
    assert list(payments(dict(tx, status='cancelled'))) == []
    assert collected(dict(DEAL, payment_status='collected', collected_amount=0)) == Decimal('100.05')


def test_exact_paging_uses_actual_page_size_even_if_the_server_caps_rows():
    from transaction_finance import iter_rows
    queries = []

    class Query:
        def range(self, start, end):
            queries.append(start)
            return self

        def execute(self):
            start = queries[-1]
            return SimpleNamespace(data=list(range(5))[start:start+2], count=5)

    assert list(iter_rows(Query)) == list(range(5))
    assert queries == [0, 2, 4]


def changes(db):
    return [q for q in db.calls() if q['op'] == 'update' and q['filters'].get('id') == 'deal']


@pytest.mark.parametrize('counts', [(None,), (2, 3)])
def test_incomplete_or_changing_pages_are_not_reported_as_totals(counts):
    from transaction_finance import iter_rows

    class Query:
        def range(self, start, end):
            return SimpleNamespace(execute=lambda: SimpleNamespace(data=[start], count=counts[start]))

    with pytest.raises(RuntimeError):
        list(iter_rows(Query))


def test_create_uses_contract_day_and_half_up_commission(client, admin_supabase):
    body = {'amount': '1.25', 'commission_rate': '10', 'request_key': KEY, 'contract_date': '2026-03-04'}
    response = client.post('/api/transactions', headers=AUTH, json=body)
    assert response.status_code == 201
    tx = response.get_json()['data']['transaction']
    assert tx['commission_amount'] == .13 and tx['contract_date'] == '2026-03-04'
    assert 'request_signature' not in tx
    row = next(c['data'] for c in admin_supabase.calls() if c['op'] == 'insert'
               and c['data'].get('request_key') == KEY)
    admin_supabase.set_table_default('transactions', [dict(row, id='deal', status='approved')])
    replay = client.post('/api/transactions', headers=AUTH, json=body)
    assert replay.status_code == 200 and replay.get_json()['data']['transaction']['id'] == 'deal'
    conflict = client.post('/api/transactions', headers=AUTH, json={**body, 'amount': 8})
    assert conflict.status_code == 409


def test_collection_preserves_history_replay_is_free_and_old_balance_is_compared(client, admin_supabase):
    admin_supabase.set_table_default('transactions', [DEAL])
    # A legacy request key cannot replace the confirmed balance and printed reference.
    legacy = {'amount': '80.02', 'add_to_previous': True, 'request_key': KEY, 'collected_date': '2026-04-03'}
    assert client.post('/api/transactions/deal/collect', headers=AUTH, json=legacy).status_code == 409
    assert not changes(admin_supabase)
    body = {'amount': '100.05', 'request_key': KEY, 'collected_date': '2026-04-03'}
    response = client.post('/api/transactions/deal/collect', headers=AUTH, json=body)
    assert response.status_code == 200
    write, = changes(admin_supabase)
    assert write['filters'].get('finance_revision') == 1
    change = write['data']
    assert (change['payment_status'], change['collected_amount']) == ('collected', 100.05)
    assert [(p['date'], p['amount']) for p in change['collection_history']] == [
        ('2026-03-02', '20.03'), ('2026-04-03', '80.02')]
    admin_supabase.set_table_default('transactions', [{**DEAL, **change, 'finance_revision': 2}])
    replay = client.post('/api/transactions/deal/collect', headers=AUTH, json=body)
    assert replay.status_code == 200
    assert KEY not in replay.get_data(as_text=True)
    assert len(changes(admin_supabase)) == 1


@pytest.mark.parametrize('body', [
    {'amount': -10}, {'amount': 'NaN'}, {'amount': 10}, {'amount': 120},
    {'amount': 3, 'add_to_previous': True},
    {'amount': 3, 'add_to_previous': True, 'expected_collected': 0},
])
def test_invalid_collection_never_writes(client, admin_supabase, body):
    admin_supabase.set_table_default('transactions', [DEAL])
    res = client.post('/api/transactions/deal/collect', json=body, headers=AUTH)
    assert res.status_code in (400, 409)
    assert not changes(admin_supabase)


def test_cancellation_is_terminal_and_leaves_prior_payments(client, admin_supabase):
    admin_supabase.set_table_default('transactions', [DEAL])
    path = '/api/transactions/deal'
    assert client.delete(path, headers=AUTH).status_code == 409
    cancel = {'status': 'cancelled'}
    assert client.patch(path, headers=AUTH, json=cancel).status_code == 200
    update, = changes(admin_supabase)
    assert 'collected_amount' not in update['data']
    admin_supabase.set_table_default('transactions', [{**DEAL, **cancel}])
    assert client.patch(path, headers=AUTH, json=cancel).status_code == 200
    assert client.post(path + '/approve', headers=AUTH).status_code == 409
    assert client.post(path + '/collect', headers=AUTH, json={}).status_code == 409
    assert len(changes(admin_supabase)) == 1


@pytest.mark.parametrize('fields', [
    {'status': 'approved'}, {'status': 'completed'}, {'collected_amount': 50},
    {'payment_status': 'collected'}, {'agent_id': 'other'},
])
def test_sales_cannot_use_edit_to_approve_collect_or_transfer(client, fake_supabase, fields):
    fake_supabase.set_table_default('employees', {'id': 'test-user-id', 'role': 'sales_agent'})
    fake_supabase.set_table_default('transactions', [{**DEAL, 'status': 'pending'}])
    assert client.patch('/api/transactions/deal', headers=AUTH, json=fields).status_code == 403
    assert not changes(fake_supabase)


def test_revenue_link_is_automatic_only(client, admin_supabase):
    admin_supabase.set_table_default('revenues', [{'id': 'rev', 'transaction_id': 'deal'}])
    assert client.post('/api/revenues', headers=AUTH, json={'transaction_id': 'deal', 'amount': 23}).status_code == 409
    assert client.patch('/api/revenues/rev', headers=AUTH, json={'amount': 1}).status_code == 409
    assert client.delete('/api/revenues/rev', headers=AUTH).status_code == 409


def test_detached_reversal_cannot_be_reactivated_as_manual_income(client, admin_supabase):
    admin_supabase.set_table_default('revenues', [
        {'id': 'rev', 'status': 'cancelled', 'transaction_id': None, 'reversed_transaction_id': 'deal'},
    ])
    assert client.patch('/api/revenues/rev', headers=AUTH, json={'status': 'paid'}).status_code == 409
    assert client.delete('/api/revenues/rev', headers=AUTH).status_code == 409


def test_blank_dates_use_defaults_and_invalid_dates_fail_before_write(client, admin_supabase):
    body = {'amount': 1250, 'contract_date': '', 'due_date': ''}
    response = client.post('/api/transactions', headers=AUTH, json=body)
    assert response.status_code == 201
    created = response.get_json()['data']['transaction']
    assert created.get('contract_date') is None and created.get('due_date') is None
    assert client.post('/api/transactions', headers=AUTH, json={**body, 'type': 'misc'}).status_code == 400
    for path, key in [('transactions', 'contract_date'), ('revenues', 'entry_date'), ('expenses', 'expense_date')]:
        assert client.post('/api/' + path, headers=AUTH,
                           json={'amount': 10, key: '2026-02-29'}).status_code == 400


def test_partner_split_correction_preserves_balances_and_manual_price(client, admin_supabase):
    admin_supabase.set_table_default('transactions', [
        {**DEAL, 'partnership_id': 'p', 'partner_id': 'partner', 'commission_amount': '90.01'},
    ])
    admin_supabase.set_table_default('partnerships', [
        {'id': 'p', 'requester_id': 'partner', 'partner_id': 'test-user-id',
         'requester_share': 40, 'partner_share': 60},
    ])
    path = '/api/transactions/deal'
    # Legacy edit forms resend the existing property price and rate with the note.
    first = {'amount': 1000.50, 'commission_rate': 10, 'notes': 'revised'}
    assert client.patch(path, headers=AUTH, json=first).status_code == 200
    assert changes(admin_supabase)[0]['data'].get('commission_amount', 90.01) == 90.01
    assert client.patch(path, headers=AUTH, json={'amount': 10}).status_code == 400
    assert client.patch(path, headers=AUTH, json={'amount': 1100.50}).status_code == 200
    _, change = changes(admin_supabase)
    data = change['data']
    assert data['agent_commission'] == 66.03 and data['partner_commission'] == 44.02
    assert data['payment_status'] == 'partial' and data['collected_amount'] == 20.03


def test_repeated_approval_and_legacy_absolute_payment_do_not_double_charge(client, admin_supabase):
    admin_supabase.set_table_default('transactions', [DEAL])
    path = '/api/transactions/deal'
    assert client.post(path + '/approve', headers=AUTH).status_code == 200
    assert client.post(path + '/collect', headers=AUTH, json={'amount': 20.03}).status_code == 200
    assert not changes(admin_supabase)
    assert client.post(path + '/collect', headers=AUTH, json={}).status_code == 200
    update, = changes(admin_supabase)
    assert update['data']['collection_history'][-1]['amount'] == '80.02'


@pytest.mark.parametrize('field', ['broker_commission_split', 'agent_commission_pct', 'company_commission_pct'])
def test_percent_only_edits_validate_ranges_without_repricing(client, admin_supabase, field):
    admin_supabase.set_table_default('transactions', [DEAL])
    path = '/api/transactions/deal'
    for invalid in (-5, 101, 'NaN'):
        assert client.patch(path, headers=AUTH, json={field: invalid}).status_code == 400
    assert client.patch(path, headers=AUTH, json={field: '45.50'}).status_code == 200
    update, = changes(admin_supabase)
    assert update['data'][field] == 45.5
    assert 'commission_amount' not in update['data'] and 'collected_amount' not in update['data']


def test_partial_payment_in_different_month_uses_cash_date_for_profit(client, books, monkeypatch):
    from modules import accounting
    monkeypatch.setattr(accounting, 'dubai_today', lambda: date(2026, 3, 5))
    kpis = client.get('/api/accounts/ledger-overview?period=month', headers=AUTH).json['data']['kpis']
    assert kpis['revenue_total'] == 0 and kpis['net_profit'] == kpis['paid_revenue'] == 20.03


def test_stale_legacy_edit_cannot_replace_newer_financial_terms(client, admin_supabase):
    admin_supabase.set_table_default('transactions', [DEAL])
    response = client.patch('/api/transactions/deal', headers=AUTH,
                            json={'finance_revision': 0, 'amount': 1500})
    assert response.status_code == 409
    assert not changes(admin_supabase)


@pytest.mark.parametrize('kind, field', [('expenses', 'expense'), ('revenues', 'revenue')])
def test_manual_ledger_retries_are_scoped_by_actor_and_request_key(client, admin_supabase, kind, field):
    request = {'request_key': KEY, 'amount': 10.01, 'label': 'manual'}
    result = client.post('/api/' + kind, headers=AUTH, json=request)
    assert result.status_code == 201
    row = next(c['data'] for c in admin_supabase.calls() if c['op'] == 'insert'
               and c['data'].get('request_key') == KEY)
    assert row['created_by'] == 'test-user-id'
    admin_supabase.set_table_default(kind, [{**row, 'id': 'same'}])
    replay = client.post('/api/' + kind, headers=AUTH, json=request)
    assert replay.status_code == 200 and replay.json['data'][field]['id'] == 'same'
    assert client.post('/api/' + kind, headers=AUTH, json={**request, 'amount': 20}).status_code == 409


def test_paged_and_unpaged_ledgers_reconcile_and_detect_new_collections(client, books):
    # Old linked row says 90. Only the approved deal's current commission is valid.
    def ledger(**query):
        return client.get('/api/revenues', query_string=query, headers=AUTH)

    expected = ledger().get_json()['data']
    first = ledger(per_page=1).get_json()['data']
    assert first['count'] == expected['count'] == 3
    assert tuple(first[key] for key in ('total', 'paid', 'pending')) == (110.06, 30.04, 80.02)
    combined = first['revenues'][:]
    for page in (2, 3):
        reply = ledger(per_page=1, page=page, expected_revision=first['revision']).get_json()['data']
        assert first['revision'] == reply['revision']
        combined.extend(reply['revenues'])
    assert combined == expected['revenues']
    books.set_table_default('transactions', [dict(DEAL, collected_amount='80.00')])
    stale = ledger(per_page=1, page=2, expected_revision=first['revision'])
    assert stale.status_code == 409 and not stale.get_json().get('data')


def test_receipt_reference_requires_an_expected_balance_even_with_legacy_idempotency_key(client, books):
    body = {'amount': '80.02', 'receipt_reference': 'BANK-0304', 'add_to_previous': True,
            'request_key': KEY, 'collected_date': '2026-04-03'}
    response = client.post('/api/transactions/deal/collect', headers=AUTH, json=body)
    assert response.status_code == 409
    assert not changes(books)
    assert not [q for q in books.rpc_calls() if q['name'] == 'collect_commission_receipt']
