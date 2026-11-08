"""Actual PostgreSQL transactions in disposable schemas; no live customers/payments."""
import os,uuid,logging
from pathlib import Path
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import pytest,psycopg2
from psycopg2 import sql
import rental_billing as rental
from tests.test_rental_billing import body

pytestmark=pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'),reason='Explicit isolated PostgreSQL DSN required')

@pytest.fixture
def store(monkeypatch):
 dsn=os.environ['COMPANY_WORKFLOW_TEST_DSN'];schema='rental_test_'+uuid.uuid4().hex
 org,other,actor=(str(uuid.uuid4()) for _ in range(3));admin=psycopg2.connect(dsn)
 with admin,admin.cursor() as q:
  q.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
  q.execute(sql.SQL('SET LOCAL search_path TO {},pg_catalog').format(sql.Identifier(schema)))
  q.execute('CREATE TABLE organizations(id uuid PRIMARY KEY)');q.execute('INSERT INTO organizations VALUES(%s),(%s)',(org,other))
  q.execute('CREATE TABLE employees(id uuid PRIMARY KEY,organization_id uuid NOT NULL REFERENCES organizations(id),is_active boolean DEFAULT true)')
  q.execute((Path(__file__).parents[1]/'migrations/2026_11_08_rental_billing.sql').read_text())
 @contextmanager
 def connect():
  conn=psycopg2.connect(dsn,options='-c search_path='+schema+',pg_catalog')
  try:
   with conn:yield conn
  finally:conn.close()
 monkeypatch.setattr(rental,'connection',connect);monkeypatch.setenv('CRM_RENTAL_OPERATOR_IDS',actor);monkeypatch.setenv('PUBLIC_URL','https://example.test')
 try:yield org,other,actor,connect
 finally:
  assert schema.startswith('rental_test_') and len(schema)==44
  with admin,admin.cursor() as q:q.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
  admin.close()


def plan(store,**changes):
 org,_,actor,_=store
 return rental.save_plan(org,actor,body(amount='80.75',active=True,**changes))


def receipt(order,**changes):
 return {'id':'chg_'+str(order['id']).replace('-',''),'status':'CAPTURED','amount':order['amount'],'currency':order['currency'],
  'metadata':{'purpose':'crm_rental','rental_order_id':str(order['id']),'organization_id':str(order['organization_id'])},**changes}


def test_editable_price_draft_version_and_tenant_fence(store):
 org,other,actor,_=store
 assert rental.plans(org,actor)==[]
 draft=rental.save_plan(org,actor,body());assert draft['amount'] is None and not draft['active']
 saved=rental.save_plan(org,actor,body(amount='9123.45',active=True,version=draft['version']),draft['id'])
 assert saved['amount']==Decimal('9123.45') and saved['version']==2
 with pytest.raises(rental.RentalError,match='اتغيرت'):rental.save_plan(org,actor,body(version=1),draft['id'])
 with pytest.raises(rental.RentalError,match='غير موجودة'):rental.save_plan(other,actor,body(version=2),draft['id'])
 assert rental.plans(other,actor)==[]
 with pytest.raises(rental.RentalError):rental.new_order(other,actor,draft['id'],uuid.uuid4())


def test_frozen_amount_duplicate_receipt_and_renewal(store):
 org,_,actor,_=store;p=plan(store)
 order,_=rental.new_order(org,actor,p['id'],uuid.uuid4())
 rental.save_plan(org,actor,body(amount='999',active=True,version=p['version']),p['id'])
 assert order['amount']==Decimal('80.75')
 with pytest.raises(rental.RentalError):rental.apply_receipt(receipt(order,amount='999'))
 assert rental.subscription(org) is None
 results=list(ThreadPoolExecutor(2).map(lambda _:rental.apply_receipt(receipt(order)),range(2)))
 assert sum(r['applied'] for r in results)==1
 first=rental.subscription(org)['ends_at']
 next_order,_=rental.new_order(org,actor,p['id'],uuid.uuid4());assert next_order['amount']==Decimal('999')
 rental.apply_receipt(receipt(next_order));assert rental.subscription(org)['ends_at']>first


def test_checkout_claim_once_and_uncertain_result_not_repeated(store):
 org,_,actor,_=store;p=plan(store);calls=[]
 class Provider:
  @staticmethod
  def enabled():return True
  @staticmethod
  def create_charge(**kwargs):calls.append(kwargs);return {'ok':False}
 request={'plan_id':str(p['id']),'request_id':str(uuid.uuid4())}
 with pytest.raises(rental.RentalError):rental.checkout(org,actor,request,{},Provider)
 with pytest.raises(rental.RentalError):rental.checkout(org,actor,request,{},Provider)
 assert len(calls)==1 and calls[0]['amount']=='80.75'


def test_valid_checkout_and_disabled_plan_do_not_change_existing_order(store):
 org,_,actor,_=store;p=plan(store);calls=[]
 class Provider:
  @staticmethod
  def enabled():return True
  @staticmethod
  def create_charge(**kwargs):calls.append(kwargs);return {'ok':True,'id':'chg_checkout','url':'https://checkout.example.test/pay'}
 request={'plan_id':str(p['id']),'request_id':str(uuid.uuid4())}
 first=rental.checkout(org,actor,request,{},Provider)
 rental.save_plan(org,actor,body(amount='80.75',version=p['version']),p['id'])
 replay=rental.checkout(org,actor,request,{},Provider)
 assert first['id']==replay['id'] and len(calls)==1
 with pytest.raises(rental.RentalError):rental.new_order(org,actor,p['id'],uuid.uuid4())


def test_atomic_seat_limit_and_existing_internal_company_unchanged(store):
 org,other,actor,connect=store;p=plan(store,seats=1)
 order,_=rental.new_order(org,actor,p['id'],uuid.uuid4());rental.apply_receipt(receipt(order))
 def add(company):
  try:
   with connect() as c,c.cursor() as q:q.execute('INSERT INTO employees VALUES(%s,%s,true)',(str(uuid.uuid4()),company))
   return True
  except psycopg2.errors.CheckViolation:
   logging.getLogger(__name__).debug('Expected concurrent seat refusal')
   return False
 with ThreadPoolExecutor(2) as pool:results=list(pool.map(add,[org,org]))
 assert results.count(True)==1 and add(other) and add(other)
 with connect() as c,c.cursor() as q:q.execute('UPDATE employees SET is_active=false WHERE organization_id=%s',(org,))
 assert add(org)
