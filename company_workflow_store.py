"""PostgreSQL ledger. Every lookup is organization-bound; claims use fenced leases."""
import json
import os
import uuid
from contextlib import contextmanager

import psycopg2
from psycopg2.extras import Json, RealDictCursor
from company_workflows import WorkflowError, fingerprint


@contextmanager
def connection():
    dsn = os.environ.get('LOCAL_PG_DSN')
    if not dsn:
        raise WorkflowError('قاعدة سجل مهام الفريق غير مهيأة',503)
    conn = psycopg2.connect(dsn, connect_timeout=8)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def event(cur, org, workflow, kind, details=None):
    cur.execute('INSERT INTO company_agent_events(organization_id,workflow_id,kind,details) VALUES(%s,%s,%s,%s)',
                (org,workflow,kind,Json(details or {})))


def actor_role(cur, org, actor):
    cur.execute('SELECT role,is_active FROM employees WHERE id=%s AND organization_id=%s',(actor,org))
    row=cur.fetchone()
    if not row or not row['is_active']:
        raise WorkflowError('الموظف غير نشط أو خارج الشركة',403)
    role=row['role']
    if role not in ('owner','admin','manager','accountant'):
        raise WorkflowError('الدور غير مصرح له بتكليف فريق الشركة',403)
    return role


def create(org, actor, request_id, instruction, budget, inputs=None):
    fp=fingerprint(instruction+'\n'+json.dumps(inputs or {},sort_keys=True),budget)
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        actor_role(cur,org,actor)
        # Serializes retries of the same request, without serializing unrelated work.
        cur.execute('SELECT pg_advisory_xact_lock(hashtext(%s))',(str(org)+str(actor)+str(request_id),))
        cur.execute('SELECT * FROM company_agent_workflows WHERE organization_id=%s AND created_by=%s AND request_id=%s',
                    (org,actor,request_id))
        old=cur.fetchone()
        if old:
            if old['fingerprint']!=fp:raise WorkflowError('معرف التكليف مستخدم لمحتوى مختلف',409)
            return dict(old),False
        cur.execute('''INSERT INTO company_agent_workflows
          (organization_id,created_by,request_id,fingerprint,instruction,budget_usd,inputs)
          VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING *''',
          (org,actor,request_id,fp,instruction,budget,Json(inputs or {})))
        row=dict(cur.fetchone());event(cur,org,row['id'],'created',{'actor':str(actor)})
        return row,True


def get(org, actor, workflow):
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        role=actor_role(cur,org,actor)
        cur.execute('SELECT * FROM company_agent_workflows WHERE organization_id=%s AND id=%s',(org,workflow))
        row=cur.fetchone()
        if not row or (str(row['created_by'])!=str(actor) and role not in ('owner','admin')):
            raise WorkflowError('التكليف غير موجود',404)
        row=dict(row)
        inputs=row.pop('inputs',None) or {}
        if inputs.get('dataset_report'):row['dataset_report']=inputs['dataset_report']
        if inputs.get('whatsapp_file_receipts'):row['whatsapp_file_receipts']=inputs['whatsapp_file_receipts']
        row.pop('fingerprint',None);row.pop('lease_token',None)
        cur.execute('''SELECT id,step_key,agent,title,depends_on,deliverable,status,output,cost_usd,error,
          started_at,completed_at FROM company_agent_steps WHERE organization_id=%s AND workflow_id=%s
          ORDER BY started_at NULLS LAST,id''',(org,workflow))
        row['steps']=[dict(r) for r in cur.fetchall()]
        cur.execute('SELECT kind,details,created_at FROM company_agent_events WHERE organization_id=%s AND workflow_id=%s ORDER BY id',(org,workflow))
        row['events']=[dict(r) for r in cur.fetchall()]
        return row


def listing(org, actor, *, history=False, offset=0):
    """The review drawer prioritizes unresolved work. Other callers keep the recent feed."""
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        role = actor_role(cur, org, actor)
        condition = '' if role in ('owner', 'admin') else ' AND w.created_by=%s'
        args = (org,) if not condition else (org, actor)
        priority = "CASE WHEN w.status IN ('blocked','needs_review') THEN 0 ELSE 1 END," if history else ''
        cur.execute('''SELECT w.id, w.created_by, w.instruction, w.status, w.cost_usd,
                  w.budget_usd, w.error, w.created_at, w.updated_at,
                  (SELECT count(*) FROM company_agent_steps s
                   WHERE s.organization_id=w.organization_id AND s.workflow_id=w.id
                     AND s.status='waiting') AS waiting_steps
          FROM company_agent_workflows w WHERE w.organization_id=%s''' + condition +
                    ' ORDER BY ' + priority + ' w.created_at DESC, w.id DESC LIMIT 50 OFFSET %s',
                    args + (offset,))
        return [dict(r) for r in cur.fetchall()]


def office(org, actor):
    """One current or most recent assignment per authorized desk."""
    from company_workflow_runner import allowed_agents
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        role = actor_role(cur, org, actor)
        cur.execute("""
            WITH visible AS (
                SELECT id, organization_id, instruction, status, updated_at,
                       inputs->'chat_origin'->'targets' AS targets
                FROM company_agent_workflows
                WHERE organization_id=%s AND (%s OR created_by=%s)
            ), tasks AS (
                SELECT s.agent, w.id, s.title,
                       CASE WHEN s.status IN ('running','waiting')
                                 AND w.status NOT IN ('running','planning','queued')
                            THEN w.status ELSE s.status END AS status,
                       COALESCE(s.completed_at,s.started_at,w.updated_at) AS changed
                FROM visible w JOIN company_agent_steps s
                  ON s.organization_id=w.organization_id AND s.workflow_id=w.id
                UNION ALL
                SELECT name, w.id, w.instruction, w.status, w.updated_at
                FROM visible w CROSS JOIN LATERAL jsonb_array_elements_text(
                    COALESCE(w.targets,'[]'::jsonb) ||
                    CASE WHEN w.status='planning' THEN '["barq"]'::jsonb ELSE '[]'::jsonb END
                ) AS target(name)
                WHERE NOT EXISTS (SELECT 1 FROM company_agent_steps s
                                  WHERE s.workflow_id=w.id AND s.agent=name)
            )
            SELECT DISTINCT ON (agent) agent,id,title,status FROM tasks
            WHERE agent=ANY(%s)
            ORDER BY agent, (status IN ('running','planning','queued','waiting')) DESC,
                     changed DESC, id DESC
        """, (org, role in ('owner','admin'), actor, sorted(allowed_agents(role))))
        return [dict(row) for row in cur.fetchall()]


def cancel(org, actor, workflow):
    get(org,actor,workflow)
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute('''UPDATE company_agent_workflows SET status='cancelled',updated_at=now()
          WHERE organization_id=%s AND id=%s AND status IN ('queued','planning','running','blocked','needs_review') RETURNING id''',
          (org,workflow))
        changed=bool(cur.fetchone())
        if changed:
            cur.execute("UPDATE company_agent_steps SET status='cancelled' WHERE organization_id=%s AND workflow_id=%s AND status IN ('waiting','running')",(org,workflow))
            event(cur,org,workflow,'cancelled',{'actor':str(actor),'running_call_may_still_be_charged':True})
            if os.environ.get('COMPANY_OPERATIONS_ENABLED')=='1':
                cur.execute("UPDATE company_agent_operations SET status='rejected',error='التكليف ألغي قبل التنفيذ',updated_at=now() WHERE organization_id=%s AND workflow_id=%s AND status IN ('pending_approval','approved')",(org,workflow))
        return changed


def claim():
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        # An expired paid/provider run is uncertain. Never silently resend it.
        cur.execute("""UPDATE company_agent_workflows SET status='needs_review',
          error='انقطع العامل أثناء التنفيذ؛ يلزم مراجعة النتيجة قبل إعادة التكليف',updated_at=now()
          WHERE status IN ('planning','running') AND lease_until<now() RETURNING organization_id,id""")
        for row in cur.fetchall():event(cur,row['organization_id'],row['id'],'lease_expired')
        cur.execute("SELECT * FROM company_agent_workflows WHERE status='queued' ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1")
        row=cur.fetchone()
        if not row:return None
        token=str(uuid.uuid4())
        cur.execute("""UPDATE company_agent_workflows SET status='planning',lease_token=%s,
          lease_until=now()+interval '10 minutes',updated_at=now() WHERE organization_id=%s AND id=%s RETURNING *""",
          (token,row['organization_id'],row['id']))
        result=dict(cur.fetchone());event(cur,row['organization_id'],row['id'],'claimed')
        return result


def worker_tick():
    with connection() as conn,conn.cursor() as cur:
        cur.execute("INSERT INTO company_agent_worker_state(worker_key) VALUES('internal-team') ON CONFLICT(worker_key) DO UPDATE SET last_seen=now()")


def operations(org, actor):
    """One tenant's task counts, with no task text or automatic execution."""
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        if actor_role(cur, org, actor) not in ("admin", "owner"):
            raise WorkflowError("متابعة التشغيل متاحة للإدارة فقط", 403)
        cur.execute("""
            WITH jobs AS (
                SELECT id, organization_id, status, updated_at
                FROM company_agent_workflows WHERE organization_id = %s
            )
            SELECT COUNT(*) FILTER (WHERE status='blocked') AS blocked,
                   COUNT(*) FILTER (WHERE status='needs_review') AS needs_review,
                   COUNT(*) FILTER (WHERE status IN ('queued','running','planning')) AS in_progress,
                   MAX(updated_at) FILTER (WHERE status='succeeded') AS last_success,
                   (SELECT COUNT(*) FROM company_agent_steps s JOIN jobs j
                     ON j.id=s.workflow_id AND j.organization_id=s.organization_id
                    WHERE s.status='waiting' AND j.status IN ('blocked','needs_review')) AS waiting,
                   (SELECT last_seen FROM company_agent_worker_state
                     WHERE worker_key='internal-team') AS last_seen,
                   EXISTS (SELECT 1 FROM company_agent_worker_state
                     WHERE worker_key='internal-team' AND last_seen > now()-interval '2 minutes') AS available
            FROM jobs
        """, (org,))
        result = dict(cur.fetchone())
        for field in ("last_success", "last_seen"):
            if result[field] is not None:
                result[field] = result[field].isoformat()
        return result


def worker_status():
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT last_seen,last_seen>now()-interval '2 minutes' AS available FROM company_agent_worker_state WHERE worker_key='internal-team'")
        return dict(cur.fetchone() or {'last_seen':None,'available':False})


def heartbeat(job):
    with connection() as conn,conn.cursor() as cur:
        cur.execute("""UPDATE company_agent_workflows SET lease_until=now()+interval '10 minutes'
          WHERE organization_id=%s AND id=%s AND lease_token=%s AND status IN ('planning','running')""",
          (job['organization_id'],job['id'],job['lease_token']))
        return cur.rowcount==1


def ensure_active(cur,job):
    cur.execute("""SELECT status FROM company_agent_workflows WHERE organization_id=%s AND id=%s
      AND lease_token=%s FOR UPDATE""",(job['organization_id'],job['id'],job['lease_token']))
    row=cur.fetchone()
    if not row or row['status'] not in ('planning','running'):
        raise WorkflowError('التكليف ألغي أو انتهت صلاحية العامل',409)


def save_plan(job, plan, cost):
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        ensure_active(cur,job)
        for row in plan['steps']:
            cur.execute('''INSERT INTO company_agent_steps(organization_id,workflow_id,step_key,agent,title,instruction,depends_on,deliverable)
              VALUES(%s,%s,%s,%s,%s,%s,%s,%s)''',(job['organization_id'],job['id'],row['id'],row['agent'],row['title'],row['instruction'],Json(row['depends_on']),row['deliverable']))
        cur.execute("UPDATE company_agent_workflows SET status='running',plan=%s,updated_at=now() WHERE organization_id=%s AND id=%s",
                    (Json(plan),job['organization_id'],job['id']))
        event(cur,job['organization_id'],job['id'],'plan_validated',{'steps':len(plan['steps'])})


def start_step(job,key):
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        ensure_active(cur,job)
        actor_role(cur,job['organization_id'],job['created_by'])
        cur.execute("""UPDATE company_agent_steps SET status='running',started_at=now()
          WHERE organization_id=%s AND workflow_id=%s AND step_key=%s AND status='waiting' RETURNING id""",
          (job['organization_id'],job['id'],key))
        if not cur.fetchone():raise WorkflowError('المهمة بدأت من قبل؛ لا تكرر التنفيذ',409)
        event(cur,job['organization_id'],job['id'],'step_started',{'step':key})


def finish_step(job,key,output,cost,session):
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        ensure_active(cur,job)
        cur.execute("""UPDATE company_agent_steps SET status='succeeded',output=%s,cost_usd=%s,session=%s,completed_at=now()
          WHERE organization_id=%s AND workflow_id=%s AND step_key=%s AND status='running' RETURNING id""",
          (Json(output),cost,Json(session),job['organization_id'],job['id'],key))
        if not cur.fetchone():raise WorkflowError('حالة المهمة تغيرت',409)
        event(cur,job['organization_id'],job['id'],'step_succeeded',{'step':key})


def record_partial(job,key,reply,meta,cost,session):
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        ensure_active(cur,job)
        cur.execute("""UPDATE company_agent_steps SET output=%s,cost_usd=%s,session=%s
          WHERE organization_id=%s AND workflow_id=%s AND step_key=%s AND status='running'""",
          (Json({'reply':reply,'provider_state':meta.get('state'),'partial':True}),cost,Json(session),
           job['organization_id'],job['id'],key))


def charge(job,phase,cost):
    """Account for known usage even if the owner cancelled during the provider call."""
    if cost<0:raise ValueError('negative usage')
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute('SELECT id FROM company_agent_workflows WHERE organization_id=%s AND id=%s AND lease_token=%s FOR UPDATE',
                    (job['organization_id'],job['id'],job['lease_token']))
        if not cur.fetchone():raise WorkflowError('صلاحية العامل انتهت',409)
        cur.execute("SELECT 1 FROM company_agent_events WHERE organization_id=%s AND workflow_id=%s AND kind='usage' AND details->>'phase'=%s",
                    (job['organization_id'],job['id'],phase))
        if cur.fetchone():return
        cur.execute('UPDATE company_agent_workflows SET cost_usd=cost_usd+%s,updated_at=now() WHERE organization_id=%s AND id=%s',
                    (cost,job['organization_id'],job['id']))
        event(cur,job['organization_id'],job['id'],'usage',{'phase':phase,'usd':float(cost)})


def finish(job,status,result=None,error=None,step=None):
    if status not in ('succeeded','failed','blocked','needs_review'):raise ValueError('invalid terminal status')
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        ensure_active(cur,job)
        if step and status!='succeeded':
            cur.execute("UPDATE company_agent_steps SET status=%s,error=%s,completed_at=now() WHERE organization_id=%s AND workflow_id=%s AND step_key=%s",
                        (status,error,job['organization_id'],job['id'],step))
        cur.execute('''UPDATE company_agent_workflows SET status=%s,result=%s,error=%s,lease_until=NULL,
          updated_at=now() WHERE organization_id=%s AND id=%s AND lease_token=%s''',
          (status,Json(result) if result else None,error,job['organization_id'],job['id'],job['lease_token']))
        event(cur,job['organization_id'],job['id'],status,{'error':error} if error else {})


def uncertain_usage(job,phase,amount):
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        ensure_active(cur,job)
        cur.execute('UPDATE company_agent_workflows SET uncertain_reserved_usd=uncertain_reserved_usd+%s WHERE organization_id=%s AND id=%s',
                    (amount,job['organization_id'],job['id']))
        event(cur,job['organization_id'],job['id'],'usage_uncertain',{'phase':phase,'reserved_usd':float(amount)})


def open_ticket(job,key,title,description):
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        ensure_active(cur,job)
        cur.execute('''INSERT INTO company_support_tickets(organization_id,workflow_id,step_key,created_by,title,description)
          VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(workflow_id,step_key) DO UPDATE SET step_key=EXCLUDED.step_key
          RETURNING id,status,title''',(job['organization_id'],job['id'],key,job['created_by'],title,description))
        ticket=dict(cur.fetchone())
        ticket['id']=str(ticket['id'])
        event(cur,job['organization_id'],job['id'],'support_ticket_opened',{'ticket_id':str(ticket['id'])})
        return ticket
