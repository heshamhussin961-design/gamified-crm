"""Shared sales and ledger calculations. All reads use the caller's scoped DB."""
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from report_dates import dubai_date, dubai_today


def money(value):
    """Two-decimal AED precision. Reject invalid input instead of posting zero."""
    try:
        number = Decimal(str(0 if value is None else value))
        if not number.is_finite() or abs(number) >= Decimal('10000000000000'):
            raise ValueError('Invalid monetary amount')
        return number.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError('Invalid monetary amount') from exc


def iter_rows(query_factory):
    """Fetch all rows from a fresh, deterministically ordered count=exact query per page."""
    start = 0
    expected = None
    while True:
        result = query_factory().range(start, start + 499).execute()
        rows = result.data or []
        count = getattr(result, 'count', None)
        if count is None:
            if not rows and start == 0:
                return
            raise RuntimeError('Missing accounting result count')
        if expected is not None and count != expected:
            raise RuntimeError('Accounting results changed while reading')
        expected = count
        if (not rows and start < count) or start + len(rows) > count:
            raise RuntimeError('Incomplete accounting results')
        yield from rows
        start += len(rows)
        if start == count:
            return


def recognized(row):
    return row.get('status') in ('approved', 'completed')


def recorded(row):
    """Original collection balance, retained even after cancellation for the audit trail."""
    value = money(row.get('collected_amount'))
    if not value and row.get('payment_status') == 'collected':
        value = money(row.get('commission_amount'))
    return value


def collected(row):
    if not recognized(row):
        return Decimal(0)
    return max(Decimal(0), min(recorded(row), money(row.get('commission_amount'))))


def paid_revenue(row):
    if row.get('status') == 'cancelled':
        return Decimal(0)
    amount = money(row.get('amount'))
    if row.get('paid_amount') is not None:
        return min(amount, money(row['paid_amount']))
    return Decimal(0) if row.get('status') == 'pending' else amount


def contract_day(row):
    return dubai_date(row.get('contract_date')) or dubai_date(row.get('created_at'))


def payments(row):
    """Yield receipt dates and values, including an unsplit legacy balance at its known date."""
    if 'commission_amount' in row:
        total = collected(row)
        fallback = dubai_date(row.get('collected_date')) or contract_day(row)
    else:
        total = paid_revenue(row)
        fallback = dubai_date(row.get('paid_date')) or dubai_date(row.get('entry_date'))
    if not total:
        return
    parts = [(dubai_date(p.get('date')), money(p['amount'])) for p in row.get('collection_history') or []]
    if parts and (any(not day or value <= 0 for day, value in parts)
                  or sum(value for _, value in parts) != total):
        raise ValueError('Collection history does not match balance')
    if parts:
        yield from parts
    elif fallback:
        yield fallback, total


def revenue_rows(db, transactions=None, *, creators=False, ledger=None):
    """Project one ledger entry per earned deal, without rewriting legacy rows on reads.

    Manual entries remain independent. Linked entries are never added a second time,
    even if a historical sync was missing or had the wrong amount or status.
    """
    columns = '*, creators:employees!revenues_created_by_fkey(full_name)' if creators else '*'
    if ledger is None:
        ledger = iter_rows(lambda: db.table('revenues').select(columns, count='exact').order('id'))
    linked = {}
    rows = []
    for r in ledger:
        if r.get('transaction_id'):
            linked[r['transaction_id']] = r
        else:
            rows.append(r)
    if transactions is None:
        transactions = iter_rows(lambda: db.table('transactions').select(
            'id,status,type,agent_id,lead_id,commission_amount,contract_date,created_at,'
            'collected_amount,collected_date,payment_status,payment_method,collection_history,property_title',
            count='exact',
        ).order('id'))
    for tx in transactions:
        key = tx['id']
        old = linked.pop(key, {})
        if not recognized(tx):
            if old:
                rows.append({**old, 'status': 'cancelled'})
            continue
        earned = money(tx.get('commission_amount'))
        paid = collected(tx)
        day = contract_day(tx)
        rows.append({
            **old, 'id': old.get('id') or 'txn-' + str(key), 'transaction_id': key,
            'category': 'rent_commission' if tx.get('type') == 'rent' else 'sale_commission',
            'label': tx.get('property_title') or old.get('label') or 'عمولة صفقة',
            'amount': float(earned), 'paid_amount': float(paid),
            'entry_date': day.isoformat() if day else old.get('entry_date'),
            'paid_date': tx.get('collected_date'), 'payment_method': tx.get('payment_method'),
            'status': 'paid' if paid == earned else 'pending',
            'collection_history': tx.get('collection_history') or [],
        })
    # A dangling link or a transaction outside the current scope cannot create income.
    return rows


def expense_rows(db, *, creators=False):
    columns = '*, creators:employees!expenses_created_by_fkey(full_name)' if creators else '*'
    return list(iter_rows(lambda: db.table('expenses').select(columns, count='exact').order('id')))


def ledger_totals(rows, *, expenses=False, start=None, end=None):
    """Book amounts by entry date. Cash belongs to the individual receipt dates."""
    total = paid = pending = cash = Decimal(0)
    categories, monthly, receipts, labels = (defaultdict(Decimal) for _ in range(4))
    date_field = 'expense_date' if expenses else 'entry_date'

    def included(day):
        return start is None or (day is not None and start <= day <= end)

    for entry in rows:
        if entry.get('status') == 'cancelled':
            continue
        if not expenses:
            for day, value in payments(entry):
                if included(day):
                    receipts[day.strftime('%Y-%m')] += value
                    cash += value
        day = dubai_date(entry.get(date_field))
        if not included(day):
            continue
        amount = money(entry.get('amount'))
        received = paid_revenue(entry)
        category = entry.get('category') or 'other'
        total += amount
        paid += received
        pending += amount - received
        categories[category] += amount
        labels[entry.get('label') or category] += amount
        if day:
            monthly[day.strftime('%Y-%m')] += amount
    return {
        'total': float(total), 'paid': float(paid), 'pending': float(pending),
        'cash': float(paid if start is None else cash),
        'by_category': {k: float(v) for k, v in categories.items()},
        'by_month': {k: float(v) for k, v in monthly.items()},
        'receipts': {k: float(v) for k, v in receipts.items()},
        'by_label': [{'label': k, 'amount': float(v)}
                     for k, v in sorted(labels.items(), key=lambda pair: -pair[1])[:8]],
    }


def ledger_months(rev, exp, limit):
    months = sorted(set(rev['by_month']) | set(exp['by_month']) | set(rev['receipts']))[-limit:]
    return [{'month': m, 'revenue': rev['by_month'].get(m, 0), 'expenses': exp['by_month'].get(m, 0),
             'paid_revenue': rev['receipts'].get(m, 0)} for m in months]


def receipt_change(tx, body, actor, key):
    """Validate and append one receipt. A repeated matching key returns no update."""
    if not recognized(tx):
        raise ValueError('Only approved transactions can receive payments')
    commission, previous = money(tx.get('commission_amount')), recorded(tx)
    additive = body.get('add_to_previous', False)
    if not isinstance(additive, bool) or (additive and not key and 'expected_collected' not in body):
        raise ValueError('Additive receipt needs a request key or previous balance')
    if additive and body.get('amount') is None:
        raise ValueError('Receipt amount missing')
    amount = money(body.get('amount') if body.get('amount') is not None else commission)
    day = date.fromisoformat(body['collected_date']) if body.get('collected_date') else dubai_today()
    history = list(tx.get('collection_history') or [])
    if key:
        for p in history:
            if p.get('request_key') == key:
                if (p.get('actor') != str(actor) or money(p.get('requested')) != amount
                        or p.get('additive') != additive or body.get('payment_method') != p.get('method')
                        or body.get('collected_date') != p.get('requested_date')):
                    raise ValueError('Receipt key already used')
                return None
    if 'expected_collected' in body and money(body['expected_collected']) != previous:
        raise ValueError('Stale receipt')
    new_total = previous + amount if additive else amount
    if amount <= 0 or new_total > commission or new_total < previous:
        raise ValueError('Invalid receipt amount')
    if new_total == previous:
        return None
    if previous and not history:
        old_day = dubai_date(tx.get('collected_date')) or contract_day(tx)
        if not old_day:
            raise ValueError('Missing date for earlier payment')
        history.append({'date': old_day.isoformat(), 'amount': str(previous)})
    history.append({'date': day.isoformat(), 'amount': str(new_total - previous),
                    'actor': str(actor), 'request_key': key, 'requested': str(amount),
                    'additive': additive, 'method': body.get('payment_method'),
                    'requested_date': body.get('collected_date')})
    change = {
        'collected_amount': float(new_total), 'collected_date': day.isoformat(),
        'payment_status': 'collected' if new_total == commission else 'partial',
        'collection_history': history,
    }
    if body.get('payment_method'):
        change['payment_method'] = body['payment_method']
    # Refuse a write if the previously posted history cannot be reconciled.
    list(payments({**tx, **change}))
    return change
