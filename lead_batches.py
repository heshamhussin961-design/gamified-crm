"""Fifty recorded outcomes open the next queue; ownership and follow-ups survive.

The org lock serializes ingestion, cron and manual outcome requests. No AI or
outbound message is needed. Existing installations stay on their legacy policy.
"""
import os
from psycopg2.extras import RealDictCursor
from company_workflow_store import connection
from company_workflows import WorkflowError

SIZE = 50
OUTCOMES = ('contacted', 'no_answer', 'interested', 'meeting_set', 'negotiation',
            'hot', 'closed_won', 'closed_lost', 'rejected')


def enabled(org):
    return bool(org and os.getenv('LEAD_BATCHES_ENABLED') == '1'
                and str(org) == os.getenv('DEFAULT_ORG_ID'))


def complete(total, recorded):
    return total == SIZE and recorded == SIZE


def valid_outcome(value, at, joined):
    return value in OUTCOMES and at >= joined


def _lock(q, org):
    q.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', ('lead-batches:' + str(org),))


def _advance(q, org, employee, fresh_enabled=False):
    q.execute("SELECT * FROM lead_work_batches WHERE organization_id=%s AND employee_id=%s AND status='active' FOR UPDATE", (org, employee))
    batch = q.fetchone()
    if batch:
        bid = batch['id']
        # Reassigned/deactivated items remain in the audit, but need a replacement.
        q.execute('''UPDATE lead_work_batch_items i SET withdrawn_at=now()
          FROM leads l WHERE i.organization_id=%s AND i.batch_id=%s AND i.lead_id=l.id
          AND l.organization_id=i.organization_id AND i.withdrawn_at IS NULL
          AND (l.assigned_to IS DISTINCT FROM %s OR NOT l.is_active)''', (org, bid, employee))
        # Merely sending a message, opening a lead or changing an old batch is not a result.
        q.execute('''UPDATE lead_work_batch_items i SET outcome=h.new_status::text,
          outcome_at=h.changed_at,outcome_by=h.employee_id
          FROM lead_status_history h WHERE i.organization_id=%s AND i.batch_id=%s
          AND h.organization_id=i.organization_id AND h.lead_id=i.lead_id
          AND h.changed_at>=i.joined_at AND h.new_status::text=ANY(%s)
          AND i.outcome IS NULL AND i.withdrawn_at IS NULL''', (org, bid, list(OUTCOMES)))
        q.execute('''UPDATE lead_work_batch_items i SET outcome=a.details->>'outcome',
          outcome_at=a.created_at,outcome_by=a.employee_id FROM actions_log a
          WHERE i.organization_id=%s AND i.batch_id=%s AND a.organization_id=i.organization_id
          AND a.lead_id=i.lead_id AND a.employee_id=%s AND a.action::text='call_made'
          AND a.created_at>=i.joined_at AND a.details->>'outcome'=ANY(%s)
          AND i.outcome IS NULL AND i.withdrawn_at IS NULL''', (org, bid, employee, list(OUTCOMES)))
        q.execute('''SELECT count(*) AS total,count(outcome) AS recorded FROM lead_work_batch_items
          WHERE organization_id=%s AND batch_id=%s AND withdrawn_at IS NULL''', (org, bid))
        counts = q.fetchone()
        if complete(counts['total'], counts['recorded']):
            q.execute("UPDATE lead_work_batches SET status='completed',completed_at=now() WHERE organization_id=%s AND id=%s", (org, bid))
            batch = None
    # Fresh-only routing parks the backlog. Keep auditing existing outcomes,
    # but never refill old batches or assign historical leads to a new rep.
    if fresh_enabled:
        return 0
    if not batch:
        q.execute('INSERT INTO lead_work_batches(organization_id,employee_id) VALUES(%s,%s) RETURNING *', (org, employee))
        batch = q.fetchone()
    bid = batch['id']
    q.execute('SELECT count(*) AS n FROM lead_work_batch_items WHERE organization_id=%s AND batch_id=%s AND withdrawn_at IS NULL', (org, bid))
    remaining = SIZE - q.fetchone()['n']
    if remaining <= 0:
        return 0
    # Advertising/campaign records first, newest first. Then own unworked backlog,
    # then other never-worked leads. Terminal/opt-out/follow-up leads are never recycled.
    q.execute('''SELECT l.id,l.assigned_to FROM leads l WHERE l.organization_id=%s AND l.is_active
      AND l.status::text='new' AND (l.assigned_to IS NULL OR l.assigned_to=%s)
      AND NOT EXISTS(SELECT 1 FROM lead_work_batch_items i WHERE i.organization_id=l.organization_id
        AND i.lead_id=l.id AND i.withdrawn_at IS NULL)
      ORDER BY CASE WHEN l.ad_campaign_id IS NOT NULL OR l.campaign_id IS NOT NULL
        OR l.facebook_form_id IS NOT NULL OR lower(coalesce(l.source,'')) ~ '(facebook|meta|instagram|instegram|snapchat|tiktok|google.*ad|campaign)'
        OR lower(coalesce(l.utm_medium,'')) IN ('cpc','ppc','paid','paid_social') THEN 0 ELSE 1 END,
        l.created_at DESC,l.id
      LIMIT %s FOR UPDATE OF l SKIP LOCKED''', (org, employee, remaining))
    leads = q.fetchall()
    for lead in leads:
        # Both claim and item become visible in the same transaction.
        q.execute('UPDATE leads SET work_batch_id=%s,assigned_to=%s,assigned_at=CASE WHEN assigned_to IS NULL THEN now() ELSE assigned_at END,updated_at=now() WHERE organization_id=%s AND id=%s', (bid, employee, org, lead['id']))
        q.execute('INSERT INTO lead_work_batch_items(organization_id,batch_id,lead_id) VALUES(%s,%s,%s)', (org, bid, lead['id']))
    if leads:
        q.execute('UPDATE employees SET last_lead_assigned_at=now() WHERE organization_id=%s AND id=%s', (org, employee))
        q.execute('''INSERT INTO activity_feed(organization_id,employee_id,event_type,title,message,icon,is_public,metadata)
          VALUES(%s,%s,'lead_batch_assigned',%s,%s,'📋',false,jsonb_build_object('batch_id',%s::text,'count',%s))''',
          (org, employee, '📋 دفعة ليدز جديدة', str(len(leads)) + ' ليد جاهز للتواصل', str(bid), len(leads)))
    return len(leads)


def tick(org=None):
    org = org or os.getenv('DEFAULT_ORG_ID')
    if not enabled(org):
        return {'enabled': False, 'assigned': 0}
    import db_client
    import sales_targets
    # Explicit opt-in is for internal lead allocation only. Do not activate the
    # legacy agent_mode: that also controls unrelated external operations.
    if os.getenv('LEAD_BATCHES_PAUSED') == '1':
        return {'enabled': True, 'assigned': 0, 'paused': True}
    notifications = []
    fresh_notifications = []
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        _lock(q, org)
        import lead_intake
        fresh_policy = lead_intake.policy(q, org)
        q.execute("SELECT id FROM employees WHERE organization_id=%s AND is_active AND NOT coalesce(is_locked,false) AND role::text='sales_agent' ORDER BY last_lead_assigned_at NULLS FIRST,id", (org,))
        agents = q.fetchall()
        excluded = {str(e) for e in (fresh_policy or {}).get('excluded_employee_ids', [])}
        agents = [a for a in agents if str(a['id']) not in excluded]
        agents = [a for a in agents if not (sales_targets.ENFORCE and sales_targets.is_on_hold(db_client.db, str(a['id'])))]
        if fresh_policy:
            fresh_notifications = lead_intake.assign(q, org, agents)
        assigned = 0
        for agent in agents:
            count = _advance(q, org, agent['id'], fresh_enabled=bool(fresh_policy))
            assigned += count
            if count:
                notifications.append((str(agent['id']), count))
        q.execute('INSERT INTO lead_batch_runtime(organization_id) VALUES(%s) ON CONFLICT(organization_id) DO UPDATE SET last_success_at=now()', (org,))
    # Commit assignments and their inbox event before notifying the device.
    import core
    for employee, lead_id in fresh_notifications:
        try:
            core.send_push_to_employee(employee, '📋 ليد جديد', 'وصلك ليد جديد للتواصل', '/leads/' + lead_id)
        except Exception:
            core.logger.warning('New lead assigned; push scheduling failed', exc_info=True)
    for employee, count in notifications:
        try:
            core.send_push_to_employee(employee, '📋 دفعة ليدز جديدة', str(count) + ' ليد جاهز للتواصل', '/notifications')
        except Exception:
            core.logger.warning('Batch assigned; push scheduling failed', exc_info=True)
    return {'enabled': True, 'assigned': assigned + len(fresh_notifications), 'fresh_assigned': len(fresh_notifications)}


def _authorize(q, org, actor, employee=None):
    q.execute('SELECT role FROM employees WHERE organization_id=%s AND id=%s AND is_active', (org, actor))
    row = q.fetchone()
    if not row or (employee and str(employee) != str(actor) and row['role'] not in ('owner', 'admin', 'manager')):
        raise WorkflowError('لا تملك صلاحية الاطلاع على دفعة هذا المندوب', 403)
    import core
    if employee and str(employee) in core.hidden_lead_owner_ids(actor):
        raise WorkflowError('لا تملك صلاحية الاطلاع على دفعة هذا المندوب', 403)
    return row['role']


def overview(org, actor, employee=None):
    if not enabled(org):
        if os.getenv('LEAD_BATCHES_ENABLED') == '1':
            raise WorkflowError('سياسة الدفعات غير متاحة لهذه الشركة', 403)
        return {'enabled': False}
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        import lead_intake
        fresh_policy = lead_intake.policy(q, org)
        role = _authorize(q, org, actor, employee)
        selected = employee or (None if role in ('owner', 'admin', 'manager') else actor)
        import core
        hidden = list(core.hidden_lead_owner_ids(actor))
        q.execute('''SELECT b.id,b.employee_id,e.full_name,b.created_at,count(i.lead_id) AS total,
          count(i.outcome) AS recorded FROM lead_work_batches b JOIN employees e
          ON e.organization_id=b.organization_id AND e.id=b.employee_id
          LEFT JOIN lead_work_batch_items i ON i.organization_id=b.organization_id AND i.batch_id=b.id AND i.withdrawn_at IS NULL
          WHERE b.organization_id=%s AND b.status='active' AND (%s::uuid IS NULL OR b.employee_id=%s)
          AND NOT (b.employee_id=ANY(%s::uuid[]))
          GROUP BY b.id,e.full_name ORDER BY e.full_name''', (org, selected, selected, hidden))
        rows = [dict(r) for r in q.fetchall()]
        q.execute("SELECT last_success_at,last_success_at>now()-interval '2 minutes' AS healthy FROM lead_batch_runtime WHERE organization_id=%s", (org,))
        runtime = dict(q.fetchone() or {'last_success_at': None, 'healthy': False})
        return {'enabled': True, 'size': SIZE, 'batches': rows, 'priority': 'new_ads_first', 'runtime': runtime,
                'fresh_routing': bool(fresh_policy), 'fresh_since': str(fresh_policy['fresh_enabled_at']) if fresh_policy else None}


def queue_scope(org, actor, employee=None, followups=False):
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        role = _authorize(q, org, actor, employee)
        selected = employee or (None if role in ('owner', 'admin', 'manager') else actor)
        q.execute('''SELECT DISTINCT b.id FROM lead_work_batch_items i JOIN lead_work_batches b
          ON b.organization_id=i.organization_id AND b.id=i.batch_id JOIN leads l
          ON l.organization_id=i.organization_id AND l.id=i.lead_id AND l.assigned_to=b.employee_id
          WHERE b.organization_id=%s AND (%s::uuid IS NULL OR b.employee_id=%s)
          AND i.withdrawn_at IS NULL AND b.status=%s''', (org, selected, selected, 'completed' if followups else 'active'))
        ids = [str(r['id']) for r in q.fetchall()]
        import lead_intake
        include_fresh = not followups and bool(lead_intake.policy(q, org))
        return ids, include_fresh


def queue_ids(org, actor, employee=None, followups=False):
    return queue_scope(org, actor, employee, followups)[0]


if __name__ == '__main__':
    import json
    import core
    import db_client
    db_client.init_clients()
    core.set_tenant(os.environ.get('DEFAULT_ORG_ID'))
    print(json.dumps(tick()))

