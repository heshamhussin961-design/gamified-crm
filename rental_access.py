"""Server-controlled installation entitlement. Expiry preserves read/export access."""
from datetime import datetime, timezone
import os
import logging

from psycopg2.extras import RealDictCursor
from company_workflow_store import connection
from rental_billing import RentalError, event, operator
logger=logging.getLogger(__name__)


def enforced():
    return os.getenv('CRM_LICENSE_REQUIRED', '') == '1'


def evaluate(row, subscription_end=None, now=None):
    now=now or datetime.now(timezone.utc)
    if not row:
        return {'mode':'unconfigured','active':False,'read_only':True,'reason':'ترخيص الشركة لم يُجهز بعد','version':None}
    end=row.get('evaluation_until') if row['mode']=='evaluation' else subscription_end if row['mode']=='rental' else None
    active=not row['suspended'] and (row['mode']=='owned' or bool(end and end>now))
    reason=(row.get('reason') or 'التشغيل موقوف بواسطة مسؤول النظام') if row['suspended'] else '' if active else 'انتهت مدة التشغيل؛ العرض وتنزيل الملفات متاحان'
    return {'mode':row['mode'],'active':active,'read_only':not active,'suspended':row['suspended'],
            'ends_at':end.isoformat() if end else None,'reason':reason,'version':row['version'],
            'evaluation_until':row['evaluation_until'].isoformat() if row.get('evaluation_until') else None}


def status(org):
    if not enforced():
        return {'mode':'owned','active':True,'read_only':False,'suspended':False,'reason':'','version':None,'managed':False}
    if not org:
        return {**evaluate(None),'managed':True}
    with connection() as c,c.cursor(cursor_factory=RealDictCursor) as q:
        q.execute('SELECT * FROM crm_installation_access WHERE organization_id=%s',(org,));row=q.fetchone()
        q.execute('SELECT ends_at FROM crm_rental_subscriptions WHERE organization_id=%s',(org,));subscription=q.fetchone()
    return {**evaluate(row,subscription['ends_at'] if subscription else None),'managed':True}


def values(body):
    if not isinstance(body,dict) or body.get('mode') not in ('owned','rental','evaluation'):
        raise RentalError('اختار بيع نسخة أو تأجير أو تجربة')
    if type(body.get('suspended')) is not bool:
        raise RentalError('حالة الإيقاف غير صالحة')
    reason=str(body.get('reason') or '').strip()
    if len(reason)>300:raise RentalError('سبب الإيقاف حتى 300 حرف')
    until=None
    if body['mode']=='evaluation':
        try:
            until=datetime.fromisoformat(str(body.get('evaluation_until')).replace('Z','+00:00'))
            if until.tzinfo is None:raise ValueError()
        except (ValueError,TypeError):raise RentalError('حدد نهاية التجربة بتاريخ ومنطقة زمنية واضحين') from None
    return {'mode':body['mode'],'suspended':body['suspended'],'reason':reason,'evaluation_until':until}


def save(org,actor,body):
    if not operator(actor):raise RentalError('إدارة الترخيص متاحة لمسؤول تأجير النظام فقط',403)
    if not enforced():raise RentalError('إدارة الترخيص غير مفعلة لهذا التثبيت',409)
    value=values(body)
    with connection() as c,c.cursor(cursor_factory=RealDictCursor) as q:
        q.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,716))',(str(org),))
        q.execute('SELECT version FROM crm_installation_access WHERE organization_id=%s FOR UPDATE',(org,));old=q.fetchone()
        if (old['version'] if old else None)!=body.get('version'):
            raise RentalError('حالة الترخيص اتغيرت؛ حدّث الصفحة قبل الحفظ',409)
        q.execute('''INSERT INTO crm_installation_access(organization_id,mode,evaluation_until,suspended,reason,updated_by)
          VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(organization_id) DO UPDATE SET
          mode=excluded.mode,evaluation_until=excluded.evaluation_until,suspended=excluded.suspended,
          reason=excluded.reason,updated_by=excluded.updated_by,updated_at=now(),version=crm_installation_access.version+1''',
          (org,value['mode'],value['evaluation_until'],value['suspended'],value['reason'],actor))
        event(q,org,actor,'installation_access_changed',{**value,'evaluation_until':value['evaluation_until'].isoformat() if value['evaluation_until'] else None})
    return status(org)


def write_block(org,path,method):
    if not enforced() or method in ('GET','HEAD','OPTIONS') or path.startswith('/api/billing/'):
        return None
    try:access=status(org)
    except Exception as exc:
        logger.error('Rental access lookup unavailable (%s)',type(exc).__name__)
        return {'status':503,'code':'rental_status_unavailable','message':'تعذر تأكيد حالة الاشتراك؛ لم تنفذ أي تعديلات'}
    if access['active']:return None
    return {'status':402,'code':'rental_read_only','message':access['reason']}
