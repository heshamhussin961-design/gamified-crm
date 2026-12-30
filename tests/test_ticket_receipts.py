"""Synthetic PostgreSQL receipts. Reuse the workflow suite's rollback-only fixture."""
import uuid
from decimal import Decimal

import company_workflow_store as store
from tests.test_company_workflow_postgres import ledger, pytestmark  # noqa: F401


def test_retry_preserves_updated_ticket_and_single_open_event(ledger):
    org, actor, _, _, conn = ledger
    store.create(org, actor, str(uuid.uuid4()), 'Synthetic request', Decimal('.8'))
    job = store.claim()
    first = store.open_ticket(job, 'support', 'Original', 'Initial details')
    with conn.cursor() as cur:
        cur.execute("UPDATE company_support_tickets SET status='in_progress' WHERE id=%s",
                    (first['id'],))
    retry = store.open_ticket(job, 'support', 'Retried', 'Later details')
    assert retry == {**first, 'status': 'in_progress'}
    with conn.cursor() as cur:
        cur.execute('SELECT description FROM company_support_tickets WHERE workflow_id=%s',
                    (job['id'],))
        assert cur.fetchall() == [('Initial details',)]
    state = store.get(org, actor, job['id'])
    assert [e['details'] for e in state['events'] if e['kind'] == 'support_ticket_opened'] == [
        {'ticket_id': first['id']}
    ]


def test_distinct_steps_each_get_their_own_receipt(ledger):
    org, actor, _, _, _ = ledger
    store.create(org, actor, str(uuid.uuid4()), 'Two steps', Decimal('.8'))
    job = store.claim()
    first = store.open_ticket(job, 'support', 'First', 'Details')
    second = store.open_ticket(job, 'review', 'Second', 'Details')
    assert second['id'] != first['id']
    state = store.get(org, actor, job['id'])
    assert [e['details']['ticket_id'] for e in state['events'] if e['kind'] == 'support_ticket_opened'] == [
        first['id'], second['id']
    ]
