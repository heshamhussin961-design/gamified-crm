"""Opt-in real PostgreSQL expiry/renewal and operator-only license transitions."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
import os
import pytest

import rental_access as access
from rental_billing import RentalError
from tests.test_rental_postgres import store  # noqa: F401 -- shared disposable-schema fixture

pytestmark=pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'),reason='Explicit isolated PostgreSQL DSN required')


@pytest.fixture
def entitlement(store,monkeypatch):
    org,other,actor,connect=store
    with connect() as c,c.cursor() as q:
        q.execute((Path(__file__).parents[1]/'migrations/2026_11_08_rental_access.sql').read_text())
    monkeypatch.setenv('CRM_LICENSE_REQUIRED','1')
    monkeypatch.setattr(access,'connection',connect)
    return store


def test_operator_changes_and_customer_cannot_self_renew(entitlement):
    org,other,actor,connect=entitlement
    assert access.status(org)['read_only']
    with pytest.raises(RentalError):access.save(org,'customer',{'mode':'owned','suspended':False})
    saved=access.save(org,actor,{'mode':'evaluation','suspended':False,'evaluation_until':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat(),'version':None})
    assert saved['active'] and saved['version']==1
    assert access.status(other)['read_only']
    with pytest.raises(RentalError,match='اتغيرت'):
        access.save(org,actor,{'mode':'owned','suspended':False,'version':0})
    suspended=access.save(org,actor,{'mode':'owned','suspended':True,'version':1,'reason':'Synthetic hold'})
    assert suspended['read_only'] and suspended['reason']=='Synthetic hold'
    restored=access.save(org,actor,{'mode':'owned','suspended':False,'version':2})
    assert restored['active']
    with connect() as c,c.cursor() as q:
        q.execute("SELECT count(*) FROM crm_rental_events WHERE kind='installation_access_changed'")
        assert q.fetchone()[0]==3


def test_rental_expiry_and_verified_renewal_change_access_without_restart(entitlement):
    from rental_billing import new_order,apply_receipt,save_plan
    from tests.test_rental_billing import body
    from tests.test_rental_postgres import receipt
    import uuid
    org,_,actor,connect=entitlement
    access.save(org,actor,{'mode':'rental','suspended':False,'version':None})
    assert access.status(org)['read_only']
    plan=save_plan(org,actor,body(amount='12.34',active=True))
    order,_=new_order(org,actor,plan['id'],str(uuid.uuid4()))
    assert apply_receipt(receipt(order))['applied']
    assert access.status(org)['active']
    with connect() as c,c.cursor() as q:
        q.execute("UPDATE crm_rental_subscriptions SET ends_at=now()-interval '1 second' WHERE organization_id=%s",(org,))
    assert access.status(org)['read_only']
    renewal,_=new_order(org,actor,plan['id'],str(uuid.uuid4()))
    assert apply_receipt(receipt(renewal))['applied']
    assert access.status(org)['active']
