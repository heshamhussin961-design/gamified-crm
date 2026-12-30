"""Read-only virtual office. Never expose contact data, prompts or workflow outputs."""
import logging
from datetime import datetime, timedelta, timezone

from psycopg2.extras import RealDictCursor

import company_workflow_store as store
import core
from company_workflows import AGENTS, WorkflowError

logger = logging.getLogger(__name__)
FRESH = timedelta(minutes=2)
MAX_PEOPLE = 500
ROOMS = {
    'barq': ('management', 'منسق الفريق'), 'yusuf': ('sales', 'المبيعات'),
    'salma': ('sales', 'الأبحاث'), 'mirna': ('marketing', 'التسويق'),
    'mustafa': ('support', 'أمن المعلومات'), 'mahmoud': ('finance', 'الحسابات'),
    'layla': ('management', 'الشؤون القانونية'), 'dareen': ('marketing', 'التصميم'),
    'noor': ('support', 'دعم العملاء'), 'hana': ('finance', 'تحليل البيانات'),
    'farah': ('management', 'إدارة المشاريع'),
}
DEPARTMENTS = {
    'owner': 'management', 'admin': 'management', 'manager': 'management',
    'accountant': 'finance', 'finance': 'finance', 'developer': 'support',
    'customer_service': 'support', 'support': 'support', 'marketing': 'marketing',
    'designer': 'marketing', 'marketer': 'marketing',
}
ACTIVITY = {
    'call_made': 'تسجيل مكالمة', 'call_received': 'استقبال مكالمة',
    'meeting_booked': 'حجز اجتماع', 'deal_closed': 'إتمام صفقة',
    'whatsapp_sent': 'إرسال رسالة واتساب', 'note_added': 'إضافة ملاحظة',
    'lead_updated': 'تحديث عميل محتمل', 'lead_upgraded': 'تحديث عميل محتمل',
    'status_changed': 'تحديث حالة عميل محتمل',
}


def _stamp(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, OverflowError):
        logger.debug('Ignoring invalid office activity timestamp')
        return None


def _human(row, activity, now):
    ref = str(row['id'])
    role = row.get('role') or ''
    card = {'id': 'e:' + ref, 'ref': ref, 'kind': 'human', 'name': row.get('full_name') or '—',
            'role': role, 'room': DEPARTMENTS.get(role, 'sales'), 'state': 'unknown',
            'metrics': {k: row['total_' + k] for k in ('calls', 'leads', 'deals')
                        if isinstance(row.get('total_' + k), int)}}
    seen = _stamp(row.get('last_seen_at'))
    if not seen or seen > now + timedelta(seconds=30):
        return card
    card['updatedAt'] = seen.isoformat()
    if now - seen > FRESH:
        card['state'] = 'offline'
        return card
    # Some schemas default to "offline" even when requests have just been authenticated.
    status = row.get('status')
    changed = _stamp(row.get('updated_at'))
    if changed and now - changed > timedelta(hours=2):
        status = None
    card['state'] = {'on_break': 'break', 'in_meeting': 'meeting', 'working': 'working',
                     'in_call': 'call'}.get(status, 'available')
    if card['state'] in ('break', 'meeting'):
        card['room'] = card['state']
    elif activity:
        card['task'] = activity
        if card['state'] == 'available':
            card['state'] = 'working'
    return card


def _steps(org, actor):
    # The same ledger and creator visibility as /api/agent/workflows. LIMIT applies to
    # workflows before joining their (max 12) steps, so each progress value is complete.
    with store.connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("SET LOCAL statement_timeout = '2500ms'")
        role = store.actor_role(cur, org, actor)
        if role not in ('owner', 'admin', 'manager'):
            raise WorkflowError('غير مصرّح لك', 403)
        cur.execute("""
            WITH recent AS (
                SELECT id, organization_id, status, updated_at, lease_until FROM company_agent_workflows
                WHERE organization_id=%s AND (%s OR created_by=%s)
                ORDER BY updated_at DESC, id LIMIT 50
            )
            SELECT w.id AS workflow_id, coalesce(s.agent, 'barq') AS agent,
                   coalesce(left(s.title, 120), 'تنسيق مهام الفريق') AS title,
                   coalesce(s.status, w.status) AS status,
                   w.status AS workflow_status, w.lease_until > now() AS leased,
                   COALESCE(s.completed_at, s.started_at, w.updated_at) AS updated_at,
                   count(s.id) OVER (PARTITION BY w.id) AS total,
                   count(*) FILTER (WHERE s.status='succeeded') OVER (PARTITION BY w.id) AS done
            FROM recent w LEFT JOIN company_agent_steps s
                ON s.workflow_id=w.id AND s.organization_id=w.organization_id
            WHERE w.organization_id=%s
            ORDER BY updated_at DESC, s.id
        """, (org, role in ('owner', 'admin'), actor, org))
        return cur.fetchall()


def _step_state(row):
    if row['workflow_status'] == 'cancelled' or row['status'] in ('cancelled', 'succeeded'):
        return 'unknown'
    if row['status'] in ('failed', 'blocked', 'needs_review'):
        return 'blocked'
    if row['status'] in ('planning', 'running') and row['workflow_status'] in ('planning', 'running') and row['leased']:
        return 'working'
    if row['status'] in ('queued', 'waiting', 'planning', 'running') and row['workflow_status'] in ('queued', 'planning', 'running'):
        return 'pending'
    return 'unknown'


def _agents(steps):
    grouped = {ref: [] for ref in AGENTS}
    for row in steps or []:
        if row['agent'] in grouped:
            grouped[row['agent']].append(row)
    priority = {'working': 3, 'pending': 2, 'blocked': 1, 'unknown': 0}
    for ref, rows in grouped.items():
        room, role = ROOMS[ref]
        card = {'id': 'a:' + ref, 'ref': ref, 'kind': 'agent', 'name': AGENTS[ref][0],
                'room': room, 'role': role, 'state': 'unknown'}
        if steps is not None:
            # A workflow with no steps still produces one LEFT JOIN row.
            steps_only = [r for r in rows if r['total'] > 0]
            card['metrics'] = {'done': sum(r['status'] == 'succeeded' for r in steps_only),
                               'pending': sum(_step_state(r) in ('working', 'pending') for r in steps_only)}
        if rows:
            # SQL returns most recent first. Prefer live steps; closed failures must
            # not shadow a newer completion.
            selected = max(rows, key=lambda r: priority[_step_state(r)])
            if _step_state(selected) == 'blocked':
                selected = rows[0]
            state = _step_state(selected)
            card.update(state=state,
                        workflowId=str(selected['workflow_id']), workflowStatus=selected['workflow_status'],
                        task=selected['title'])
            if selected['total']:
                card['progress'] = round(100 * selected['done'] / selected['total'])
            stamp = _stamp(selected['updated_at'])
            if stamp:
                card['updatedAt'] = stamp.isoformat()
        yield card


def _available(row, org):
    return (str(row.get('organization_id')) == org and row.get('is_active') is True
            and row.get('is_locked') is False and not row.get('archived_at'))


def _employees(org, actor):
    fields = 'id,organization_id,is_active,is_locked,archived_at,role'
    me = core.db.table('employees').select(fields).eq('id', actor).eq(
        'organization_id', org).limit(1).execute().data or []
    if (len(me) != 1 or str(me[0]['id']) != actor or not _available(me[0], org)
            or me[0].get('role') not in ('owner', 'admin', 'manager')):
        raise WorkflowError('حساب غير مصرح له بالمكتب', 403)

    def query(columns):
        return core.db.table('employees').select(columns).eq('organization_id', org).eq(
            'is_active', True).eq('is_locked', False).is_('archived_at', 'null').order(
            'full_name').order('id').limit(MAX_PEOPLE + 1).execute().data or []

    fields += ',full_name,team_id,total_leads,total_calls,total_deals,last_seen_at,updated_at'
    try:
        rows = query(fields + ',status')
    except Exception as exc:
        if getattr(exc, 'code', None) not in ('42703', 'PGRST204') or 'status' not in str(exc):
            raise
        rows = query(fields)  # Estate schemas predating the optional presence column.
    visible = [r for r in rows[:MAX_PEOPLE] if _available(r, org)]
    if me[0]['role'] != 'owner':
        teams = core.db.table('teams').select('id,organization_id').eq('organization_id', org).eq(
            'is_active', True).eq('is_private', True).limit(MAX_PEOPLE + 1).execute().data or []
        if len(teams) > MAX_PEOPLE:
            raise WorkflowError('تعذر تأكيد صلاحيات الفرق', 503)
        hidden = {str(t['id']) for t in teams}
        visible = [r for r in visible if str(r['id']) == actor or str(r.get('team_id')) not in hidden]
    return visible, len(rows) > MAX_PEOPLE


def _actions(org, now):
    rows = core.db.table('actions_log').select('organization_id,employee_id,action,created_at').eq(
        'organization_id', org).gte('created_at', (now - FRESH).isoformat()).order(
        'created_at', desc=True).limit(250).execute().data or []
    latest = {}
    for row in rows:
        action = ACTIVITY.get(row.get('action'))
        stamp = _stamp(row.get('created_at'))
        if (str(row.get('organization_id')) == org and action and stamp and now - FRESH <= stamp <= now):
            latest.setdefault(str(row['employee_id']), action)
    return latest


def snapshot(org, actor):
    now = datetime.now(timezone.utc)
    staff, partial = _employees(org, actor)
    try:
        actions = _actions(org, now)
    except Exception:
        logger.warning('Virtual office activity unavailable', exc_info=True)
        actions, partial = {}, True
    try:
        steps = _steps(org, actor)
    except WorkflowError as exc:
        if exc.status != 503:
            raise
        logger.warning('Virtual office ledger not configured')
        steps, partial = None, True
    except Exception:
        logger.warning('Virtual office ledger unavailable', exc_info=True)
        steps, partial = None, True
    members = [_human(row, actions.get(str(row['id'])), now) for row in staff]
    import company_breaks
    try:
        breaks = company_breaks.states(org, actor)
    except WorkflowError as exc:
        if exc.status != 503:
            raise
        breaks, partial = {}, True
    except Exception:
        logger.warning('Office break status unavailable', exc_info=True)
        breaks, partial = {}, True
    for agent in _agents(steps):
        info = breaks.get(agent['ref'])
        if info:
            agent['breakInfo'] = info
            if info['phase'] == 'active':
                agent.update(state='break', room='break')
        members.append(agent)
    return {'members': members, 'generatedAt': now.isoformat(), 'partial': partial}
