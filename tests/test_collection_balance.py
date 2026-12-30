"""Receipt retries must never increase a balance twice or undo a later payment."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from modules import accounting


@pytest.fixture
def receipt(client, admin_supabase, monkeypatch):
    current = {'id': 'test', 'finance_revision': 4, 'status': 'approved',
               'collected_date': '2026-01-01', 'commission_amount': 50, 'collected_amount': 10.15, 'payment_status': 'partial'}
    chain = Mock()
    ledger = Mock()
    chain.table.side_effect = lambda name: ledger(name) if name != 'transactions' else chain
    for name in ('select', 'eq', 'is_', 'single', 'limit'):
        getattr(chain, name).return_value = chain
    chain.execute.return_value = SimpleNamespace(data=[current])
    write = chain.update.return_value
    write.eq.return_value = write.is_.return_value = write
    write.execute.return_value = SimpleNamespace(data=[{**current, 'collected_amount': 50}])
    monkeypatch.setattr(accounting, 'db', chain)

    def send(**fields):
        return client.post('/api/transactions/test/collect', json=fields,
                           headers={'Authorization': 'Bearer fake-token'})
    return send, current, chain, ledger


@pytest.mark.parametrize('amount', [0, -1, True, '10.011', 'abc', 'NaN', 'Infinity', None, '1e9999'])
def test_reject_invalid_installment(receipt, amount):
    send, _, db, ledger = receipt
    assert send(add_to_previous=True, amount=amount, expected_collected_amount='10.15').status_code == 422
    db.update.assert_not_called()
    ledger.assert_not_called()


@pytest.mark.parametrize('fields', [
    {'amount': 1, 'add_to_previous': True},
    {'amount': 1, 'add_to_previous': True, 'expected_collected_amount': 0},
    {'amount': 39.86, 'add_to_previous': True, 'expected_collected_amount': '10.15'},
    {'amount': 5}, {'amount': 50.01},
])
def test_reject_invalid_balance(receipt, fields):
    send, _, db, ledger = receipt
    if 'expected_collected_amount' in fields:
        fields = dict(fields, receipt_reference='TR-01')
        db.rpc.return_value.execute.return_value.data = {'outcome': 'conflict'}
    assert send(**fields).status_code == 409
    db.update.assert_not_called()
    ledger.assert_not_called()


@pytest.mark.parametrize('prior', [10.15, 0, None])
def test_conditional_collection(receipt, prior):
    send, current, db, ledger = receipt
    current['collected_amount'] = prior
    res = send(amount='50.00',
               expected_collected_amount=prior or '0.00')
    assert res.status_code == 200
    write = db.update.return_value
    write.eq.assert_any_call('commission_amount', 50)
    write.eq.assert_any_call('id', 'test')
    if prior is None:
        write.is_.assert_called_once_with('collected_amount', 'null')
    else:
        write.eq.assert_any_call('collected_amount', prior)
    row = db.update.call_args.args[0]
    assert row['collected_amount'] == 50 and row['payment_status'] == 'collected'
    db.update.return_value.eq.assert_any_call('finance_revision', 4)
    assert db.update.call_args.args[0]['collection_history']
    ledger.assert_not_called()  # The database trigger does this within the guarded update.


def test_concurrent_change_cannot_sync_stale_revenue(receipt):
    send, _, db, ledger = receipt
    db.update.return_value.execute.return_value.data = []
    res = send(amount=11.15, expected_collected_amount=10.15)
    assert res.status_code == 409
    ledger.assert_not_called()


def test_absolute_retry_is_a_noop(receipt):
    send, _, db, ledger = receipt
    assert send(amount='10.15').status_code == 200
    db.update.assert_not_called()
    ledger.assert_not_called()


def test_absolute_compatibility(receipt):
    send, _, db, ledger = receipt
    assert send().status_code == 200
    assert db.update.call_args.args[0]['collected_amount'] == 50
    db.update.return_value.eq.assert_any_call('finance_revision', 4)
    assert db.update.call_args.args[0]['collection_history']
    ledger.assert_not_called()  # The database trigger does this within the guarded update.


@pytest.mark.parametrize('changes', [
    {'payment_status': 'cancelled'}, {'collected_amount': 'bad'}, {'commission_amount': None},
])
def test_unavailable_balance(receipt, changes):
    send, current, db, ledger = receipt
    current.update(changes)
    assert send(amount=12).status_code == 409
    db.update.assert_not_called()
    ledger.assert_not_called()


def test_missing_transaction(receipt):
    send, _, db, ledger = receipt
    db.execute.return_value.data = []
    assert send(amount=12).status_code == 404
    db.update.assert_not_called()
    ledger.assert_not_called()


def test_invalid_additive_mode(receipt):
    send, _, db, ledger = receipt
    assert send(amount=12, add_to_previous='false').status_code == 422
    db.update.assert_not_called()
    ledger.assert_not_called()


def test_partial_collection_is_exact(receipt):
    send, _, db, ledger = receipt
    assert send(amount='10.18', expected_collected_amount='10.15').status_code == 200
    row = db.update.call_args.args[0]
    assert row['collected_amount'] == 10.18 and row['payment_status'] == 'partial'
    db.update.return_value.eq.assert_any_call('payment_status', 'partial')
    db.update.return_value.eq.assert_any_call('finance_revision', 4)
    assert db.update.call_args.args[0]['collection_history']
    ledger.assert_not_called()  # The database trigger does this within the guarded update.


@pytest.mark.parametrize('ref', [None, '', 'a', 'ab', '/012', 'A B', 'ر01', 'X' * 65, [], True])
def test_additive_requires_real_reference(receipt, ref):
    send, _, db, ledger = receipt
    assert send(amount='1', expected_collected_amount=10.15, add_to_previous=True,
                receipt_reference=ref).status_code == 422
    db.rpc.assert_not_called()
    db.update.assert_not_called()
    ledger.assert_not_called()


@pytest.mark.parametrize('duplicate,synced', [(False, True), (True, True), (False, False), (True, False)])
def test_reference_and_pending_result(receipt, duplicate, synced):
    send, _, db, ledger = receipt
    meta = {'reference': 'BANK-03.4/5', 'duplicate': duplicate, 'revenue_synced': synced}
    db.rpc.return_value.execute.return_value.data = {
        'outcome': 'ok', 'transaction': {'id': 'test', 'collected_amount': 10.18}, 'receipt': meta}
    res = send(amount='0.03', expected_collected_amount='10.15', add_to_previous=True,
               receipt_reference=' bank-03.4/5 ')
    assert res.status_code == 200
    assert res.get_json()['data']['receipt'] == meta
    db.rpc.assert_called_once_with('collect_commission_receipt', {
        'p_reference': 'BANK-03.4/5', 'p_transaction_id': 'test', 'p_amount': '0.03',
        'p_expected': '10.15', 'p_date': None, 'p_method': None})
    db.update.assert_not_called()
    ledger.assert_not_called()


@pytest.mark.parametrize('result,code', [
    (None, 503), ({'outcome': 'missing'}, 404), ({'outcome': 'invalid'}, 422),
    ({'outcome': 'ok'}, 503), ({'outcome': 'conflict'}, 409), ({'outcome': 'unknown'}, 503),
])
def test_unconfirmed_reference_never_falls_back_to_update(receipt, result, code):
    send, _, db, ledger = receipt
    db.rpc.return_value.execute.return_value.data = result
    res = send(amount='1', expected_collected_amount=10, add_to_previous=True,
               receipt_reference='BANK-0345')
    assert res.status_code == code
    db.update.assert_not_called()
    ledger.assert_not_called()


def test_reference_cannot_be_mistaken_for_an_absolute_adjustment(receipt):
    send, _, db, ledger = receipt
    assert send(amount=20, receipt_reference='BANK-0345').status_code == 422
    db.update.assert_not_called()


@pytest.mark.parametrize('extra', [
    {'amount': 12}, {'expected_collected_amount': 0}, {'add_to_previous': True},
    {'payment_method': 'cash'}, {'reconcile_only': 'true'},
])
def test_review_cannot_include_payment_instructions(receipt, extra):
    send, _, db, ledger = receipt
    assert send(**dict({'receipt_reference': 'RF-3', 'reconcile_only': True}, **extra)).status_code == 422
    db.rpc.assert_not_called()
    db.update.assert_not_called()


@pytest.mark.parametrize('duplicate,code', [(True, 200), (False, 503)])
def test_review_accepts_only_existing_receipt(receipt, duplicate, code):
    send, _, db, ledger = receipt
    db.rpc.return_value.execute.return_value.data = {
        'outcome': 'ok', 'transaction': {'id': 'test', 'collected_amount': 50},
        'receipt': {'reference': 'RF-3', 'duplicate': duplicate, 'revenue_synced': True}}
    assert send(receipt_reference='rf-3', reconcile_only=True).status_code == code
    db.rpc.assert_called_once_with('reconcile_commission_receipt',
                                   {'p_transaction_id': 'test', 'p_reference': 'RF-3'})
    db.update.assert_not_called()
