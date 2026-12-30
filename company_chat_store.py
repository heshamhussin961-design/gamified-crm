"""Durable chat receipts: commit before paid work, never retry an unknown request."""
import hashlib
from contextlib import contextmanager
from psycopg2.extras import Json,RealDictCursor
from company_workflow_store import connection,actor_role
from company_workflows import WorkflowError

@contextmanager
def claim(org,actor,persona,rid,fingerprint):
    key=int.from_bytes(hashlib.sha256((org+actor+persona).encode()).digest()[:8],'big',signed=True)
    with connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as q:
            actor_role(q,org,actor)
            q.execute('SELECT pg_try_advisory_lock(%s) AS acquired',(key,))
            if not q.fetchone()['acquired']:raise WorkflowError('الطلب السابق لنفس المحادثة لسه شغال؛ استنى نتيجته',409)
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as q:
                q.execute('SELECT * FROM company_chat_requests WHERE organization_id=%s AND actor_id=%s AND request_id=%s',(org,actor,rid))
                old=q.fetchone()
                if old:
                    if old['persona']!=persona or old['fingerprint']!=fingerprint:raise WorkflowError('معرف الطلب مستخدم لمحتوى مختلف',409)
                    if old['response'] is None:raise WorkflowError('الطلب السابق لم تتأكد نتيجته؛ لم تتكرر أي دعوة مدفوعة',409)
                else:
                    q.execute("SELECT 1 FROM company_chat_requests WHERE organization_id=%s AND actor_id=%s AND persona=%s AND status IN ('running','needs_review') LIMIT 1",(org,actor,persona))
                    if q.fetchone():raise WorkflowError('يوجد طلب سابق غير مؤكد يحتاج مراجعة قبل طلب جديد',409)
                    q.execute("INSERT INTO company_chat_requests(organization_id,actor_id,request_id,persona,fingerprint,status) VALUES(%s,%s,%s,%s,%s,'running')",(org,actor,rid,persona,fingerprint))
            conn.commit()
            yield dict(old['response']) if old else None
        finally:
            conn.rollback()
            with conn.cursor() as q:q.execute('SELECT pg_advisory_unlock(%s)',(key,))

def complete(org,actor,persona,rid,question,response):
    with connection() as conn,conn.cursor() as q:
        q.execute("UPDATE company_chat_requests SET status='completed',response=%s,updated_at=now() WHERE organization_id=%s AND actor_id=%s AND request_id=%s AND status='running' RETURNING request_id",(Json(response),org,actor,rid))
        if not q.fetchone():raise WorkflowError('لم يتأكد حفظ نتيجة الطلب',409)
        for message in ({'role':'user','content':question},{'role':'assistant','content':response.get('reply',''),**{k:response[k] for k in ('workflow_id','choices','assign_to_persona','image','image_url','artifacts','cost_usd','action') if response.get(k) is not None},'q':question}):
            q.execute('INSERT INTO company_chat_messages(organization_id,actor_id,persona,request_id,message) VALUES(%s,%s,%s,%s,%s)',(org,actor,persona,rid,Json(message)))

def fail(org,actor,rid,message,status,uncertain=False):
    with connection() as conn,conn.cursor() as q:
        response={'error':message,'error_status':status}
        q.execute('UPDATE company_chat_requests SET status=%s,response=%s,updated_at=now() WHERE organization_id=%s AND actor_id=%s AND request_id=%s AND status=\'running\'',('needs_review' if uncertain else 'failed',Json(response),org,actor,rid))

def history(org,actor,persona):
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as q:
        actor_role(q,org,actor)
        q.execute('SELECT message FROM company_chat_messages WHERE organization_id=%s AND actor_id=%s AND persona=%s ORDER BY id DESC LIMIT 120',(org,actor,persona))
        return [r['message'] for r in reversed(q.fetchall())]

def receipt(org,actor,rid):
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as q:
        actor_role(q,org,actor)
        q.execute('SELECT persona,status,response FROM company_chat_requests WHERE organization_id=%s AND actor_id=%s AND request_id=%s',(org,actor,rid))
        row=q.fetchone()
        if not row:raise WorkflowError('الطلب غير موجود',404)
        return dict(row)
