"""Tenant-scoped agent breaks. All clocks and cross-process gates live in PostgreSQL."""
import os
from contextlib import contextmanager

import psycopg2
from psycopg2.extras import RealDictCursor

import company_workflow_store as store
from company_workflows import AGENTS, WorkflowError

HELD = "(b.started_at IS NULL OR b.started_at + b.minutes * interval '1 minute' > clock_timestamp())"


def _scalar(cur):
    row = cur.fetchone()
    return next(iter(row.values())) if isinstance(row, dict) else row[0]


def installed(cur):
    cur.execute("SELECT to_regclass('company_agent_breaks') IS NOT NULL")
    return bool(_scalar(cur))


def held_sql(alias):
    # Only the worker's trusted SQL alias. No request values are interpolated.
    if alias != 'w':
        raise ValueError('Unknown workflow alias')
    return f"""EXISTS (SELECT 1 FROM company_agent_breaks b
        WHERE b.organization_id=w.organization_id AND {HELD} AND (
          (w.plan IS NULL AND (b.agent='barq' OR
          b.agent=w.inputs->'chat_origin'->>'agent' OR
          (w.inputs->'chat_origin'->'targets') ? b.agent)) OR
          EXISTS (SELECT 1 FROM company_agent_steps s
            WHERE s.organization_id=w.organization_id AND s.workflow_id=w.id
              AND s.agent=b.agent AND s.status='waiting')))"""


def _key(org, agent, kind='gate'):
    return f'office-{kind}:{org}:{agent}'


def _lock(cur, org, agent):
    cur.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', (_key(org,agent),))


def _held(cur, org, agents):
    cur.execute(f"""SELECT EXISTS (SELECT 1 FROM company_agent_breaks b
        WHERE b.organization_id=%s AND b.agent=ANY(%s) AND {HELD})""", (org, list(agents)))
    return bool(_scalar(cur))


def blocked(cur, org, agents):
    names=sorted(set(agents))
    for agent in names:
        _lock(cur, org, agent)
    return _held(cur, org, names)


def _busy(cur, org, agent):
    # An in-flight chat holds a shared session advisory lock. No open SQL
    # transaction or persisted chat payload is needed during model inference.
    cur.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0))", (_key(org,agent,'chat'),))
    if not _scalar(cur):
        return True
    cur.execute("""SELECT EXISTS (
        SELECT 1 FROM company_agent_workflows w WHERE w.organization_id=%s
        AND w.lease_until>clock_timestamp() AND (
          (w.status='planning' AND %s='barq') OR
          (w.status='running' AND EXISTS (SELECT 1 FROM company_agent_steps s
             WHERE s.organization_id=w.organization_id AND s.workflow_id=w.id
               AND s.agent=%s AND s.status='running'))))""", (org,agent,agent))
    return bool(_scalar(cur))


def advance(org=None):
    """Start pending breaks only after the last live step or direct reply."""
    with store.connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        if not installed(cur):
            return
        clause = ' AND organization_id=%s' if org else ''
        cur.execute('SELECT organization_id,agent FROM company_agent_breaks WHERE started_at IS NULL'
                    + clause + ' ORDER BY organization_id,agent', (org,) if org else ())
        for row in cur.fetchall():
            tenant, agent = row['organization_id'], row['agent']
            _lock(cur, tenant, agent)
            if not _busy(cur, tenant, agent):
                cur.execute("""UPDATE company_agent_breaks SET started_at=clock_timestamp()
                    WHERE organization_id=%s AND agent=%s AND started_at IS NULL""",(tenant,agent))


@contextmanager
def chat_slot(org, agent):
    dsn = os.environ.get('LOCAL_PG_DSN')
    if not dsn:
        yield False
        return
    if not org or agent not in AGENTS:
        raise WorkflowError('تعذّر تحديد شركة الإيجنت',403)
    conn = psycopg2.connect(dsn,connect_timeout=8)
    try:
        conn.autocommit=True
        with conn.cursor() as cur:
            enabled=installed(cur)
            if enabled:
                cur.execute('SELECT pg_advisory_lock_shared(hashtextextended(%s,0))',
                            (_key(org,agent,'chat'),))
            waiting=enabled and _held(cur,org,[agent])
        if waiting or not enabled:
            conn.close()
        yield waiting
    finally:
        conn.close()


def _read(cur,org,role):
    manage=role in ('owner','admin')
    states={key:{'phase':'ready','canManage':manage} for key in AGENTS}
    cur.execute(f"""SELECT agent,minutes,started_at+minutes*interval '1 minute' AS ends
      FROM company_agent_breaks b WHERE organization_id=%s AND {HELD}""",(org,))
    for item in cur.fetchall():
        ends=item['ends']
        info=states[item['agent']]
        info.update(phase='active' if ends else 'pending', minutes=item['minutes'])
        if ends:
            info['until']=ends.isoformat()
    return states


def states(org,actor):
    if not os.environ.get('LOCAL_PG_DSN'):
        return {}
    with store.connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("SET LOCAL statement_timeout='2500ms'")
        if not installed(cur):
            return {}
        role=store.actor_role(cur,org,actor)
        if role not in ('owner','admin','manager'):
            raise WorkflowError('غير مصرّح لك',403)
        return _read(cur,org,role)


def change(org, actor, agent, minutes):
    if not isinstance(agent,str) or agent not in AGENTS:
        raise WorkflowError('اختار إيجنت من فريق الشركة')
    if type(minutes) is not int or minutes not in (0,5,10,15,30):
        raise WorkflowError('مدة الراحة غير صالحة')
    with store.connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SET LOCAL lock_timeout='2500ms'")
        role=store.actor_role(cur,org,actor)
        if role not in ('owner','admin'):
            raise WorkflowError('إدارة الراحة للمالك والأدمن فقط',403)
        if not installed(cur):
            raise WorkflowError('جدول استراحات الفريق غير مهيأ',503)
        _lock(cur,org,agent)
        if not minutes:
            cur.execute("DELETE FROM company_agent_breaks WHERE organization_id=%s AND agent=%s",(org,agent))
        elif not _held(cur,org,[agent]):
            busy=_busy(cur,org,agent)
            cur.execute("""INSERT INTO company_agent_breaks
              (organization_id,agent,requested_by,minutes,started_at)
              VALUES(%s,%s,%s,%s,CASE WHEN %s THEN NULL ELSE clock_timestamp() END)
              ON CONFLICT(organization_id,agent) DO UPDATE SET
                requested_by=excluded.requested_by,minutes=excluded.minutes,
                requested_at=clock_timestamp(),started_at=excluded.started_at""",
              (org,agent,actor,minutes,busy))
        return _read(cur,org,role)[agent]
