"""Operator-priced, tenant-scoped rentals; provider receipts are applied atomically."""
from decimal import Decimal,InvalidOperation
import os
import re
import uuid
from urllib.parse import urlparse
from psycopg2.extras import RealDictCursor,Json
from company_workflow_store import connection


class RentalError(Exception):
 def __init__(self,message,status=400):super().__init__(message);self.status=status


def operator(actor):
 return str(actor) in {x.strip() for x in os.getenv('CRM_RENTAL_OPERATOR_IDS','').split(',') if x.strip()}


def plan_values(body):
 if not isinstance(body,dict):raise RentalError('بيانات الخطة غير صالحة')
 name=str(body.get('name') or '').strip()
 if not 1<=len(name)<=100:raise RentalError('اكتب اسم الخطة حتى 100 حرف')
 try:
  months=int(body.get('months'));seats=int(body.get('seats'))
  if str(months)!=str(body.get('months')) or str(seats)!=str(body.get('seats')):raise ValueError()
  if not 1<=months<=36 or not 1<=seats<=10000:raise ValueError()
 except (ValueError,TypeError):raise RentalError('حدد مدة صحيحة من 1 إلى 36 شهر وعدد موظفين من 1 إلى 10000') from None
 amount=None
 if body.get('amount') not in (None,''):
  try:
   amount=Decimal(str(body['amount']))
   if not amount.is_finite() or not 0<amount<=1000000 or amount!=amount.quantize(Decimal('.01')):raise InvalidOperation()
  except (ValueError,InvalidOperation):raise RentalError('السعر لازم يكون موجبًا وحتى منزلتين عشريتين') from None
 currency=str(body.get('currency') or 'AED').upper()
 if currency not in ('AED','USD','EUR','SAR','GBP'):raise RentalError('العملة غير مدعومة')
 if type(body.get('active',False)) is not bool:raise RentalError('حالة الخطة غير صالحة')
 active=body.get('active',False)
 if active and amount is None:raise RentalError('حدد السعر قبل تفعيل الخطة')
 return dict(name=name,amount=amount,currency=currency,months=months,seats=seats,active=active)


def event(q,org,actor,kind,details):
 q.execute('INSERT INTO crm_rental_events(organization_id,actor_id,kind,details) VALUES(%s,%s,%s,%s)',(org,actor,kind,Json(details)))


def plans(org,actor):
 with connection() as c,c.cursor(cursor_factory=RealDictCursor) as q:
  q.execute('SELECT * FROM crm_rental_plans WHERE organization_id=%s'+('' if operator(actor) else ' AND active=true')+' ORDER BY updated_at DESC',(org,))
  return [dict(x) for x in q.fetchall()]


def save_plan(org,actor,body,pid=None):
 if not operator(actor):raise RentalError('تعديل الأسعار متاح لمسؤول تأجير النظام فقط',403)
 values=plan_values(body);editing=pid is not None
 try:pid=str(uuid.UUID(str(pid))) if editing else str(uuid.uuid4())
 except ValueError:raise RentalError('الخطة غير موجودة',404) from None
 with connection() as c,c.cursor(cursor_factory=RealDictCursor) as q:
  q.execute('SELECT organization_id FROM crm_rental_plans WHERE id=%s FOR UPDATE',(pid,));old=q.fetchone()
  if editing and (not old or str(old['organization_id'])!=str(org)):raise RentalError('الخطة غير موجودة',404)
  if editing:
   q.execute('SELECT version FROM crm_rental_plans WHERE id=%s',(pid,))
   if q.fetchone()['version']!=body.get('version'):raise RentalError('الخطة اتغيرت؛ حدّث الصفحة قبل الحفظ',409)
  q.execute('''INSERT INTO crm_rental_plans(id,organization_id,created_by,name,amount,currency,months,seats,active)
   VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET
   name=excluded.name,amount=excluded.amount,currency=excluded.currency,months=excluded.months,
   seats=excluded.seats,active=excluded.active,version=crm_rental_plans.version+1,updated_at=now()
   WHERE crm_rental_plans.organization_id=excluded.organization_id RETURNING *''',
   (pid,org,actor,values['name'],values['amount'],values['currency'],values['months'],values['seats'],values['active']))
  saved=q.fetchone()
  if not saved:raise RentalError('الخطة غير موجودة',404)
  row=dict(saved);event(q,org,actor,'plan_saved',{'plan_id':pid,'version':row['version'],'values':{**values,'amount':str(values['amount']) if values['amount'] is not None else None}})
 return row


def new_order(org,actor,pid,rid):
 try:pid=str(uuid.UUID(str(pid)));rid=str(uuid.UUID(str(rid)))
 except (ValueError,TypeError):raise RentalError('الخطة أو معرف الطلب غير صالح') from None
 with connection() as c,c.cursor(cursor_factory=RealDictCursor) as q:
  q.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,715))',(str(org)+str(actor)+rid,))
  q.execute('SELECT * FROM crm_rental_orders WHERE organization_id=%s AND actor_id=%s AND request_id=%s',(org,actor,rid));old=q.fetchone()
  if old:
   if str(old['plan_id'])!=pid:raise RentalError('معرف الطلب مستخدم لخطة مختلفة',409)
   return dict(old),False
  q.execute('SELECT * FROM crm_rental_plans WHERE organization_id=%s AND id=%s AND active=true FOR SHARE',(org,pid));plan=q.fetchone()
  if not plan or plan['amount'] is None:raise RentalError('الخطة غير مفعلة أو سعرها لم يُحدد',409)
  q.execute('SELECT count(*) count FROM employees WHERE organization_id=%s AND coalesce(is_active,true)=true',(org,))
  if q.fetchone()['count']>plan['seats']:raise RentalError('عدد الموظفين الحالي أكبر من حد الخطة؛ اختر خطة تستوعبهم',409)
  oid=str(uuid.uuid4())
  q.execute('''INSERT INTO crm_rental_orders(id,organization_id,actor_id,request_id,plan_id,plan_name,amount,currency,months,seats)
   VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *''',(oid,org,actor,rid,pid,plan['name'],plan['amount'],plan['currency'],plan['months'],plan['seats']))
  row=dict(q.fetchone());event(q,org,actor,'checkout_created',{'order_id':oid,'plan_id':pid})
 return row,True


def checkout(org,actor,body,customer,provider):
 if not isinstance(body,dict):raise RentalError('طلب الدفع غير صالح')
 if any(k in body for k in ('amount','currency','months','seats')):raise RentalError('السعر والمدة وعدد الموظفين يحددهم مسؤول التأجير من الخطة')
 base=os.getenv('PUBLIC_URL','').rstrip('/')
 url=urlparse(base)
 if url.scheme!='https' or not url.hostname or url.username or url.password or url.query or url.fragment or url.path not in ('','/'):
  raise RentalError('عنوان بوابة الدفع غير مهيأ',503)
 if not provider.enabled():raise RentalError('بوابة الدفع غير موصولة؛ لم تبدأ أي عملية دفع',503)
 row,created=new_order(org,actor,body.get('plan_id'),body.get('request_id'))
 if not created:
  if row['state'] in ('creating','uncertain'):raise RentalError('نتيجة طلب الدفع السابق قيد المراجعة؛ لم نكرر العملية',409)
  return row
 try:
  result=provider.create_charge(amount=str(row['amount']),currency=row['currency'],customer=customer,
   redirect_url=base+'/billing/return',post_url=base+'/api/billing/webhooks/tap',description=row['plan_name'],
   metadata={'purpose':'crm_rental','rental_order_id':str(row['id']),'organization_id':str(org)})
 except Exception as exc:
  # Preserve the claim: a timeout is not evidence that the provider created nothing.
  with connection() as c,c.cursor() as q:q.execute("UPDATE crm_rental_orders SET state='uncertain' WHERE id=%s AND state='creating'",(row['id'],))
  raise RentalError('نتيجة طلب الدفع غير مؤكدة؛ لم نكرر العملية',502) from exc
 target=urlparse(str(result.get('url') or ''))
 valid=(result.get('ok') and re.fullmatch(r'chg_[A-Za-z0-9_]{1,64}',str(result.get('id') or '')) and
        target.scheme=='https' and target.hostname and not target.username and not target.password)
 with connection() as c,c.cursor(cursor_factory=RealDictCursor) as q:
  if not valid:
   q.execute("UPDATE crm_rental_orders SET state='uncertain' WHERE id=%s AND organization_id=%s AND state='creating'",(row['id'],org))
  else:
   q.execute("UPDATE crm_rental_orders SET provider_charge=%s,checkout_url=%s,state=CASE WHEN state='paid' THEN state ELSE 'pending' END WHERE id=%s AND organization_id=%s AND (provider_charge IS NULL OR provider_charge=%s) RETURNING *",(result['id'],result['url'],row['id'],org,result['id']))
   saved=q.fetchone()
   if not saved:raise RentalError('مرجع الدفع يحتاج مراجعة؛ لم نكرر العملية',409)
   row=dict(saved)
 if not valid:raise RentalError('نتيجة طلب الدفع غير مؤكدة؛ راجع سجل الطلب قبل التكرار',502)
 return row


def apply_receipt(charge):
 """Only call with a charge retrieved from the configured provider, not webhook input."""
 meta=charge.get('metadata') or {}
 if not isinstance(meta,dict) or meta.get('purpose')!='crm_rental' or not re.fullmatch(r'chg_[A-Za-z0-9_]{1,64}',str(charge.get('id') or '')):
  raise RentalError('مرجع الدفع غير صالح')
 try:oid=str(uuid.UUID(str(meta.get('rental_order_id'))))
 except (ValueError,TypeError):raise RentalError('مرجع الطلب غير صالح') from None
 with connection() as c,c.cursor(cursor_factory=RealDictCursor) as q:
  q.execute('SELECT * FROM crm_rental_orders WHERE id=%s FOR UPDATE',(oid,));row=q.fetchone()
  if not row:raise RentalError('طلب الدفع غير موجود',404)
  try:amount=Decimal(str(charge.get('amount')))
  except InvalidOperation:raise RentalError('مبلغ البوابة غير صالح') from None
  if (not amount.is_finite() or amount!=row['amount'] or charge.get('currency')!=row['currency'] or
      str(meta.get('organization_id'))!=str(row['organization_id']) or not charge.get('id') or
      row['provider_charge'] not in (None,charge['id'])):raise RentalError('بيانات الدفع لا تطابق الطلب؛ لم يُفعّل الاشتراك',409)
  if row['state']=='paid':return {'applied':False,'order_id':oid}
  if charge.get('status')!='CAPTURED':return {'applied':False,'order_id':oid,'provider_status':charge.get('status')}
  org=str(row['organization_id'])
  # Share the lock with employee activation so seats cannot be oversubscribed.
  q.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,714))',(org,))
  q.execute('SELECT count(*) count FROM employees WHERE organization_id=%s AND coalesce(is_active,true)=true',(org,))
  if q.fetchone()['count']>row['seats']:raise RentalError('تم الدفع لكن تفعيل الحد يحتاج مراجعة عدد الموظفين',409)
  q.execute('''INSERT INTO crm_rental_subscriptions(organization_id,plan_id,seats,ends_at,last_order)
   VALUES(%s,%s,%s,now()+make_interval(months=>%s),%s)
   ON CONFLICT(organization_id) DO UPDATE SET plan_id=excluded.plan_id,seats=excluded.seats,
   ends_at=greatest(crm_rental_subscriptions.ends_at,now())+make_interval(months=>%s),
   last_order=excluded.last_order,updated_at=now() RETURNING ends_at''',
   (org,row['plan_id'],row['seats'],row['months'],oid,row['months']))
  end=q.fetchone()['ends_at']
  q.execute("UPDATE crm_rental_orders SET state='paid',provider_charge=%s,paid_at=now() WHERE id=%s",(charge['id'],oid))
  event(q,org,None,'payment_applied',{'order_id':oid,'charge_id':charge['id'],'ends_at':end.isoformat()})
 return {'applied':True,'order_id':oid,'ends_at':end.isoformat()}


def subscription(org):
 with connection() as c,c.cursor(cursor_factory=RealDictCursor) as q:
  q.execute('SELECT *,ends_at>now() active FROM crm_rental_subscriptions WHERE organization_id=%s',(org,));row=q.fetchone()
  return dict(row) if row else None


def assert_new_seat(org):
 """Early user-friendly check; the database trigger remains the race-safe guard."""
 if not org:raise RentalError('الشركة غير محددة',403)
 with connection() as c,c.cursor() as q:
  q.execute('SELECT seats FROM crm_rental_subscriptions WHERE organization_id=%s',(org,));row=q.fetchone()
  if not row:return
  q.execute('SELECT count(*) FROM employees WHERE organization_id=%s AND coalesce(is_active,true)=true',(org,))
  if q.fetchone()[0]>=row[0]:raise RentalError('وصلت لعدد الحسابات المتاح في الاشتراك؛ لم يتم إنشاء حساب دخول جديد',409)
