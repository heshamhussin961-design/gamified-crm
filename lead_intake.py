"""Opt-in new-enquiry queue, independent of historical fifty-lead batches."""
from collections import deque


def policy(q, org):
    # Allows old installations to keep working until their migration is applied.
    q.execute("SELECT to_regclass('lead_routing_policy') AS routing_table")
    if not q.fetchone()['routing_table']:
        return None
    q.execute('SELECT fresh_enabled_at,excluded_employee_ids::text[] AS excluded_employee_ids FROM lead_routing_policy WHERE organization_id=%s', (org,))
    return q.fetchone()


def assign(q, org, agents):
    """Caller holds the organization's batch advisory lock. Commit before push."""
    if not agents:
        return []
    ids = [str(a['id']) for a in agents]
    q.execute('''SELECT e.id,max(a.assigned_at) AS last_fresh FROM employees e
      LEFT JOIN lead_intake_assignments a ON a.organization_id=e.organization_id AND a.employee_id=e.id
      WHERE e.organization_id=%s AND e.id=ANY(%s::uuid[]) GROUP BY e.id
      ORDER BY max(a.assigned_at) NULLS FIRST,e.id''', (org, ids))
    rotation = deque(row['id'] for row in q.fetchall())
    q.execute('''SELECT l.id FROM leads l WHERE l.organization_id=%s AND l.is_active
      AND l.status::text='new' AND l.assigned_to IS NULL AND l.new_lead_received_at IS NOT NULL
      AND NOT EXISTS(SELECT 1 FROM lead_intake_assignments a WHERE a.organization_id=l.organization_id AND a.lead_id=l.id)
      ORDER BY CASE WHEN l.ad_campaign_id IS NOT NULL OR l.campaign_id IS NOT NULL
        OR l.facebook_form_id IS NOT NULL OR lower(coalesce(l.utm_medium,'')) IN ('cpc','ppc','paid','paid_social')
        OR lower(coalesce(l.source,'')) ~ '(facebook|meta|instagram|campaign)' THEN 0 ELSE 1 END,
        l.new_lead_received_at DESC,l.id LIMIT 200 FOR UPDATE OF l SKIP LOCKED''', (org,))
    assigned = []
    for lead in q.fetchall():
        employee = rotation.popleft()
        q.execute('''UPDATE leads SET assigned_to=%s,assigned_at=now(),updated_at=now()
          WHERE organization_id=%s AND id=%s AND assigned_to IS NULL''', (employee, org, lead['id']))
        q.execute('INSERT INTO lead_intake_assignments(organization_id,lead_id,employee_id) VALUES(%s,%s,%s)',
                  (org, lead['id'], employee))
        q.execute('''INSERT INTO activity_feed(organization_id,employee_id,event_type,title,message,icon,is_public,metadata)
          VALUES(%s,%s,'lead_assigned','📋 ليد جديد','وصلك ليد جديد للتواصل','📥',false,
            jsonb_build_object('lead_id',%s::text,'routing','fresh_round_robin'))''', (org, employee, str(lead['id'])))
        assigned.append((str(employee), str(lead['id'])))
        rotation.append(employee)
    return assigned
