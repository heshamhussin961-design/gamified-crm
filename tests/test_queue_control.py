"""Queue controls use the workflow fixture's rollback-only PostgreSQL schema."""
from decimal import Decimal
import uuid

import pytest
import company_workflow_store as store
from company_workflows import WorkflowError
from tests.test_company_workflow_postgres import ledger, pytestmark  # noqa: F401


def queued(org, actor):
    return store.create(org,actor,str(uuid.uuid4()),'Sample draft',Decimal('.8'),
                        {'chat_origin':{'agent':'salma'}})[0]['id']


def test_hold_resume_no_duplicate_event_and_no_interrupted_claim(ledger):
    org,actor,_,_,_=ledger
    job=queued(org,actor)
    assert store.get(org,actor,job)['queue']==dict(held=False,urgent=False,can_manage=True)
    for _ in range(2):
        assert store.set_queue(org,actor,job,'hold')['queue']['held']
    assert store.claim() is None
    assert not store.set_queue(org,actor,job,'resume')['queue']['held']
    claimed=store.claim()
    assert claimed['id']==job and claimed['inputs']['chat_origin']=={'agent':'salma'}
    with pytest.raises(WorkflowError) as exc:
        store.set_queue(org,actor,job,'hold')
    assert exc.value.status==409
    row=store.get(org,actor,job)
    assert row['status']=='planning' and row['queue']['can_manage'] is False
    assert [e['details']['action'] for e in row['events'] if e['kind']=='queue_changed']==['hold','resume']


def test_priority_preserves_other_settings_and_ages(ledger):
    org,actor,_,_,conn=ledger
    first=queued(org,actor)
    second=queued(org,actor)
    with conn.cursor() as c:
        c.execute("UPDATE company_agent_workflows SET created_at=now()-interval '1 min' WHERE id=%s",(first,))
    store.set_queue(org,actor,second,'urgent')
    store.set_queue(org,actor,second,'hold')
    store.set_queue(org,actor,second,'resume')
    assert store.get(org,actor,second)['queue']['urgent']
    assert store.claim()['id']==second
    last=queued(org,actor)
    store.set_queue(org,actor,last,'urgent')
    with conn.cursor() as c:
        c.execute("UPDATE company_agent_workflows SET created_at=now()-interval '10 min' WHERE id=%s",(first,))
    assert store.claim()['id']==first
    assert not store.set_queue(org,actor,last,'normal')['queue']['urgent']


def test_queue_management_scoped_to_tenant_and_owner_or_admin(ledger):
    org,actor,other,foreign,conn=ledger
    job=queued(org,actor)
    with pytest.raises(WorkflowError) as missing:
        store.set_queue(other,foreign,job,'hold')
    assert missing.value.status==404
    with pytest.raises(WorkflowError) as bad:
        store.set_queue(org,actor,job,'unknown')
    assert bad.value.status==400
    with conn.cursor() as c:
        c.execute("UPDATE employees SET role='manager' WHERE id=%s",(actor,))
    assert not store.get(org,actor,job)['queue']['can_manage']
    with pytest.raises(WorkflowError) as forbidden:
        store.set_queue(org,actor,job,'urgent')
    assert forbidden.value.status==403
    with conn.cursor() as c:
        c.execute("UPDATE employees SET role='admin' WHERE id=%s",(actor,))
    assert store.set_queue(org,actor,job,'urgent')['queue']['urgent']
