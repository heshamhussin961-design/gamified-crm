"""Bounded read-only company data tools, authorized afresh for every tool call."""
from contextlib import contextmanager
import os
from urllib.parse import quote

from psycopg2 import sql
import core
import contact_privacy
from company_workflow_store import connection, actor_role, RealDictCursor
from company_workflows import AGENTS

# Explicit columns: never expose identity documents, credentials, raw upload URLs
# or an unrestricted SQL/PostgREST interface to a model.
RESOURCES = {
    'leads': ('id,name,phone,email,status,source,quality,assigned_to,budget,budget_currency,preferred_location,property_type,bedrooms,developer,project_id,offplan_project_id,last_contact_at,next_follow_up,followup_deadline,notes,is_active,created_at,updated_at', 'name,preferred_location,developer', 'status', '/app/leads'),
    'listings': ('id,title,description,property_type,listing_type,price,currency,area_sqft,bedrooms,bathrooms,location,city,building_name,lat,lng,status,owner_id,agent_id,project_id,reference_number,features,updated_at', 'title,location,building_name,reference_number', 'status', '/app/listings'),
    'owners': ('id,name,phone,email,type,company_name,agent_id,updated_at', 'name,company_name', '', '/app/owners'),
    'developers': ('id,name,name_ar,website,description,default_commission_rate,catalog_synced_at', 'name,name_ar', '', '/app/developers'),
    'external_sales': ('id,name,phone,email,company_name,alsaeb_pct,sales_pct,agent_id,updated_at', 'name,company_name', '', '/app/external-sales'),
    'documents': ('id,title,description,file_name,mime_type,entity_type,entity_id,category,uploaded_at', 'title,file_name', '', '/app/archive'),
    'transactions': ('id,listing_id,lead_id,owner_id,agent_id,type,amount,currency,commission_amount,status,contract_date,property_title,property_type,payment_status,collected_amount,due_date', 'property_title', 'status', '/app/deals'),
}


def tools():
    resource = {'type': 'string', 'enum': list(RESOURCES)}
    search = {'resource': resource, 'query': {'type': 'string'}, 'status': {'type': 'string'}, 'offset': {'type': 'integer'}}
    detail = {'resource': resource, 'record_id': {'type': 'string'}}
    result = []
    for name, description, fields in (
        ('search_company_crm', 'Read saved CRM leads, properties (including map coordinates), owners, developers, external sales, property archive metadata and deals. The server enforces the requesting employee permissions, private teams and contact masking. Query is a short name/location, empty means all; status is optional for leads/listings/transactions. Paginate by next_offset. These are scoped records, not whole-company totals or permission to export, change records or contact customers.', search),
        ('get_company_crm_record', 'Read one permitted CRM record by its exact ID. A lead includes bounded notes and status history, and project IDs to follow with get_offplan_project. Archive results are metadata and a UI link only; existing document download permissions still apply. Missing or inaccessible records stay unknown.', detail),
    ):
        result.append({'type': 'function', 'name': name, 'description': description, 'strict': True,
                       'parameters': {'type': 'object', 'properties': fields, 'required': list(fields), 'additionalProperties': False}})
    import offplan_agent_tools
    return result + offplan_agent_tools.tools()


@contextmanager
def access(session):
    org, actor = session.get('crm_org'), session.get('crm_actor')
    if session.get('enable_crm') is not True or not actor or not org or str(core.get_tenant()) != str(org):
        raise PermissionError('Company data identity missing or changed')
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute('SET TRANSACTION READ ONLY')
        role = actor_role(cur, str(org), str(actor))
        cur.execute('SELECT is_locked,email FROM employees WHERE organization_id=%s AND id=%s', (org, actor))
        employee = cur.fetchone()
        if not employee or employee['is_locked']:
            raise PermissionError('Employee is locked or unavailable')
        persona = session.get('crm_persona')
        if persona:
            from company_workflow_runner import allowed_agents
            if persona not in AGENTS or persona not in allowed_agents(role):
                raise PermissionError('Specialist no longer permitted')
        owner_email = (os.getenv('ACCOUNTS_OWNER_EMAIL') or '').strip().casefold()
        owner = role == 'owner' or bool(owner_email and str(employee.get('email') or '').casefold() == owner_email)
        yield cur, str(org), str(actor), role, owner


def _private_clause(alias, org, actor, owner):
    if owner:
        return '', []
    # Same active private-team rule as core.hidden_lead_owner_ids, without a
    # cross-request cache and with explicit company predicates on both joins.
    return (f''' AND NOT EXISTS (SELECT 1 FROM employees hidden JOIN teams team
        ON team.id=hidden.team_id AND team.organization_id=hidden.organization_id
        WHERE hidden.organization_id=%s AND team.is_private=true AND team.is_active=true
        AND hidden.id={alias}.assigned_to AND hidden.id<>%s)''', [org, actor])


def _read(cur, org, actor, role, owner, resource, args, detail):
    if resource not in RESOURCES or (role == 'accountant' and resource != 'transactions'):
        raise PermissionError('Resource not permitted')
    columns, search_columns, status_column, route = RESOURCES[resource]
    clause = 'r.organization_id=%s'; params = [org]
    if resource == 'leads':
        extra, values = _private_clause('r', org, actor, owner)
        clause += extra; params += values
    elif resource == 'documents':
        # General property archive, not personal employee/customer documents.
        clause += " AND r.deleted_at IS NULL AND (r.entity_type IS NULL OR r.entity_type NOT IN ('lead','employee'))"
    elif resource == 'transactions' and not owner:
        extra, values = _private_clause('customer', org, actor, owner)
        clause += ' AND (r.lead_id IS NULL OR EXISTS (SELECT 1 FROM leads customer WHERE customer.organization_id=%s AND customer.id=r.lead_id'+extra+'))'
        params += [org, *values]
    if detail:
        record_id = str(args.get('record_id') or '')
        if not record_id or len(record_id) > 80:
            raise ValueError('Record ID required')
        clause += ' AND r.id::text=%s'; params.append(record_id)
        offset, limit = 0, 1
    else:
        offset = int(args.get('offset', 0))
        if not 0 <= offset <= 100000:
            raise ValueError('Invalid offset')
        limit = 15
        term = str(args.get('query') or '').strip()
        if len(term) > 120:
            raise ValueError('Search too long')
        if term:
            pattern = '%'+term.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')+'%'
            clause += ' AND ('+' OR '.join('r.'+field+' ILIKE %s' for field in search_columns.split(','))+')'
            params += [pattern]*len(search_columns.split(','))
        status = str(args.get('status') or '')
        if status:
            if not status_column or len(status) > 60:
                raise ValueError('Status filter unavailable')
            clause += ' AND r.'+status_column+'=%s'; params.append(status)
    statement = sql.SQL('SELECT {fields} FROM {table} r WHERE '+clause+' ORDER BY r.id LIMIT %s OFFSET %s').format(
        fields=sql.SQL(',').join(sql.Identifier('r', f) for f in columns.split(',')), table=sql.Identifier(resource))
    cur.execute(statement, [*params, limit+1, offset])
    rows = [dict(row) for row in cur.fetchall()]
    more = len(rows) > limit; rows = rows[:limit]
    if not owner and contact_privacy.masking_enabled():
        contact_privacy.mask_rows(rows)
    for row in rows:
        row['crm_url'] = route + ('/'+quote(str(row['id']), safe='') if resource == 'leads' else '')
    result = {'resource': resource, 'rows': rows, 'offset': offset, 'has_more': more,
              'next_offset': offset+len(rows) if more else None,
              'coverage': 'Only records permitted to the requesting employee; read-only, no export or mutation.'}
    if detail:
        result['found'] = bool(rows)
        if rows and resource == 'leads':
            for table, fields, order in [('lead_notes', 'id,note_text,created_at,employee_id', 'created_at'), ('lead_status_history', 'old_status,new_status,reason,changed_at', 'changed_at')]:
                cur.execute(sql.SQL('SELECT '+fields+' FROM {} WHERE organization_id=%s AND lead_id=%s ORDER BY '+order+' DESC LIMIT 11').format(sql.Identifier(table)), (org, rows[0]['id']))
                related = [dict(r) for r in cur.fetchall()]
                result[table] = {'rows': related[:10], 'has_more': len(related)>10}
    return result


def execute(name, arguments, session):
    if not isinstance(arguments, dict):
        raise ValueError('Tool arguments must be an object')
    import salma_reelly
    if name == salma_reelly.TOOL:
        with access(session) as (_, org, _, role, _):
            if role not in ('owner','admin','manager') or not salma_reelly.enabled(session):
                raise PermissionError('Reelly is available only to the authorized internal Salma assistant')
        session['crm_read_performed'] = True
        return salma_reelly.read(org, arguments)
    with access(session) as (cur, org, actor, role, owner):
        session['crm_read_performed'] = True
        if name in ('search_company_crm', 'get_company_crm_record'):
            return _read(cur, org, actor, role, owner, arguments.get('resource'), arguments, name == 'get_company_crm_record')
        if role == 'accountant':
            raise PermissionError('Property catalogue is not permitted for this role')
        import offplan_agent_tools
        # The caller cannot supply enable_catalog, a company or employee ID.
        return offplan_agent_tools.execute(name, arguments, {'enable_catalog': True})


def forget_read_context(session):
    """A later chat must re-read data under its current permissions."""
    if session.pop('crm_read_performed', False):
        for key in ('response_id', 'sid', 'context_tokens', 'pending_tool_outputs', 'catalog_continue'):
            session.pop(key, None)
