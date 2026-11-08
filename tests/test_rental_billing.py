"""Rental prices are operator authored, versioned and never customer supplied."""
import uuid
from decimal import Decimal
import pytest
import rental_billing as rental


def body(**changes):
 return {'name':'Owner plan','amount':None,'currency':'AED','months':1,'seats':12,'active':False,**changes}


def test_no_seeded_price_and_explicit_activation():
 assert rental.plan_values(body())['amount'] is None
 with pytest.raises(rental.RentalError):rental.plan_values(body(active=True))
 assert rental.plan_values(body(amount='80.75',active=True))['amount']==Decimal('80.75')


@pytest.mark.parametrize('field,value',[('amount','NaN'),('amount','Infinity'),('amount','0'),('amount','-1'),('amount','1.001'),('months',1.5),('months',True),('seats',0),('active','false'),('currency','XXX')])
def test_invalid_plan_values(field,value):
 with pytest.raises(rental.RentalError):rental.plan_values(body(**{field:value}))


def test_platform_operator_is_not_every_company_owner(monkeypatch):
 actor=str(uuid.uuid4());monkeypatch.delenv('CRM_RENTAL_OPERATOR_IDS',raising=False)
 assert not rental.operator(actor)
 with pytest.raises(rental.RentalError,match='مسؤول'):rental.save_plan(str(uuid.uuid4()),actor,body())
 monkeypatch.setenv('CRM_RENTAL_OPERATOR_IDS',actor)
 assert rental.operator(actor) and not rental.operator(str(uuid.uuid4()))


def test_customer_cannot_supply_amount_or_enable_unconfigured_gateway(monkeypatch):
 class Provider:
  @staticmethod
  def enabled():return False
 monkeypatch.setenv('PUBLIC_URL','https://example.test')
 for field in ('amount','currency','seats','months'):
  with pytest.raises(rental.RentalError,match='مسؤول'):rental.checkout('org','actor',{field:1},{},Provider)
 with pytest.raises(rental.RentalError,match='موصولة'):rental.checkout('org','actor',{}, {},Provider)


def test_checkout_route_requires_owner_and_webhook_retrieves_provider():
 from tools.route_snapshot import snapshot
 rows={r['rule']:r for r in snapshot()}
 assert 'owner' in str(rows['/api/billing/tap/checkout']['guards'])
 assert 'owner' in str(rows['/api/billing/rental']['guards'])


def test_webhook_does_not_trust_posted_payment(monkeypatch):
 from flask import Flask
 from modules import billing_tap as routes
 app=Flask(__name__);app.register_blueprint(routes.bp)
 calls=[]
 monkeypatch.setattr(routes.tap_client,'retrieve_charge',lambda cid:{'ok':True,'id':cid,'status':'FAILED','metadata':{'purpose':'crm_rental'}})
 monkeypatch.setattr(routes.rental,'apply_receipt',lambda chg:calls.append(chg) or {'applied':False})
 response=app.test_client().post('/api/billing/webhooks/tap',json={'id':'chg_test','status':'CAPTURED','amount':1})
 assert response.status_code==200 and calls[0]['status']=='FAILED' and 'amount' not in calls[0]
