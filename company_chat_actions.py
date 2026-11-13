"""Account forms and single-use execution receipts, scoped to the authenticated actor.

Passwords only cross the HTTPS action endpoint into Auth. They are not model input,
chat history, defaults, receipts or retry payloads. No arbitrary tool/URL execution.
"""
import logging
import re
from flask import current_app
from psycopg2.extras import Json, RealDictCursor
import core
from company_workflow_store import connection, actor_role
from company_workflows import WorkflowError

logger = logging.getLogger(__name__)
SECRET_LABEL = re.compile(r'باس\s*و[رو]د|باسورد|باسوورد|كلم[ةه]\s*(?:ال)?(?:سر|مرور)|pass(?:word|wd|code)|\bpwd\b', re.I)
FIELD_LIMITS = {'full_name': 150, 'email': 254, 'phone': 40, 'title': 150, 'role': 30}


def clean_question(text):
    # Drop the whole tail: passwords can contain spaces, quotes and newlines.
    match = SECRET_LABEL.search(text)
    return (text[:match.start()] + '[بيانات الدخول مخفية؛ تُكتب في الخانة المخصصة]') if match else text


def account_intent(text):
    text = re.sub('[\u064b-\u065f\u0670]', '', text or '')
    # Quoted examples and explicit prohibitions are not an instruction to open a form.
    text = re.sub(r'''«[^»]*»|“[^”]*”|"[^"\n]*"|'[^'\n]*' '''.strip(), '', text)
    if re.search(r'اشرح\s+معن[ىي]|ما\s+معن[ىي]|explain\s+(?:the\s+)?phrase|what\s+does.*mean', text, re.I):
        return False
    negative = r"(?:بدون|بلا|دون|لا|ممنوع|ما\s+تعملش|متعملش|ماتعملش|ما\s+تفتحش|متفتحش|ماتفتحش|مش\s+عايز|without|do\s+not|don['’]?t|never)"
    if re.search(r'(?<!\w)'+negative+r'\b[^\n،,;.!?؟]{0,80}(?:حساب|موظف|account|user|employee)',text,re.I):
        return False
    if re.search(r'حساب\s*(?:بنكي|بنكى|بنك|عمولة|العمولة|مصروف|الأرباح|الارباح)|bank\s+account', text, re.I):
        return False
    return bool(re.search(r'(?:اعمل|اعملي|يعمل|تعمل|إنش|انش|أضف|اضف|ضيف|افتح|create|add|open).{0,55}(?:حساب|موظف|account|user|employee)', text, re.I))


def defaults_from_text(text):
    text = clean_question(text)
    defaults = {'role': 'sales_agent'}
    email = re.search(r'[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}', text, re.I)
    if email: defaults['email'] = email.group().lower()
    name = re.search(r'(?:باسم|اسمه|اسمها|named|name\s*[:=])\s*[«"\']?([^\n،,;«»"\[\]@]+)', text, re.I)
    if name:
        value = re.split(r'\s+(?:و?الإيميل|و?الايميل|و?إيميل|و?ايميل|email|و?الباس)', name.group(1), flags=re.I)[0].strip()
        if value: defaults['full_name'] = value[:150]
    # Never infer or promote privileges from free text. The owner picks the role.
    return defaults


def _roles(role):
    values = sorted(core.ROLE_GRANTS.get(role, set()))
    if not values: raise WorkflowError('صلاحيتك لا تسمح بإنشاء حسابات موظفين', 403)
    return values


def _public(row, role):
    import company_contracts
    if row.get('kind') == company_contracts.KIND:
        return company_contracts.public(row, role)
    return {key: row.get(key) for key in ('id', 'persona', 'kind', 'defaults', 'status', 'result')} | {'roles': _roles(role)}


def prepare(org, actor, persona, action_id, defaults=None):
    defaults = {k: str(v).strip()[:FIELD_LIMITS[k]] for k, v in (defaults or {}).items() if k in FIELD_LIMITS and isinstance(v, str)}
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        role = actor_role(q, org, actor)
        roles = _roles(role)
        if defaults.get('role') not in roles: defaults['role'] = 'sales_agent'
        q.execute("""INSERT INTO company_chat_actions(organization_id,actor_id,id,persona,kind,defaults)
          VALUES(%s,%s,%s,%s,'employee_create',%s) ON CONFLICT DO NOTHING""", (org, actor, action_id, persona, Json(defaults)))
        q.execute('SELECT * FROM company_chat_actions WHERE organization_id=%s AND actor_id=%s AND id=%s', (org, actor, action_id))
        row = q.fetchone()
        if not row or row['persona'] != persona: raise WorkflowError('معرف الإجراء مستخدم في محادثة مختلفة', 409)
        action = _public(dict(row), role)
        action['id'] = str(action['id'])
    return {'reply': 'جهزت إنشاء حساب الموظف هنا. كمّل البيانات وحدد الصلاحية والباسورد واضغط إنشاء الحساب؛ النتيجة هتظهر في نفس المحادثة.', 'action': action, 'cost_usd': 0}


def get(org, actor, action_id):
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        role = actor_role(q, org, actor)
        q.execute('SELECT * FROM company_chat_actions WHERE organization_id=%s AND actor_id=%s AND id=%s', (org, actor, action_id))
        row = q.fetchone()
        if not row: raise WorkflowError('الإجراء غير موجود', 404)
        value = _public(dict(row), role)
        value['id'] = str(value['id'])
        return value


def validated_payload(payload, role):
    if not isinstance(payload, dict) or set(payload) - set(FIELD_LIMITS) - {'password'}:
        raise WorkflowError('بيانات الحساب غير صالحة')
    if any(not isinstance(v, str) for v in payload.values()): raise WorkflowError('اكتب بيانات الحساب كنص')
    result = {k: v.strip() for k, v in payload.items() if k != 'password'}
    if any(len(v) > FIELD_LIMITS[k] for k, v in result.items()): raise WorkflowError('أحد حقول الحساب أطول من المسموح')
    if not result.get('full_name'): raise WorkflowError('اسم الموظف مطلوب')
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', result.get('email', '')): raise WorkflowError('إيميل صحيح مطلوب')
    result['email'] = result['email'].lower()
    if result.get('role') not in _roles(role): raise WorkflowError('صلاحيتك لا تسمح بمنح الدور المطلوب', 403)
    password = payload.get('password', '')
    if not 8 <= len(password) <= 128: raise WorkflowError('الباسورد من 8 إلى 128 حرف')
    result['password'] = password
    return result


def execute(org, actor, action_id, payload):
    import company_contracts
    if get(org, actor, action_id)['kind'] == company_contracts.KIND:
        return company_contracts.execute(org, actor, action_id, payload)
    # Commit the one-shot marker BEFORE Auth. Unknown outcomes never auto-retry.
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        role = actor_role(q, org, actor)
        _roles(role)
        q.execute('SELECT * FROM company_chat_actions WHERE organization_id=%s AND actor_id=%s AND id=%s FOR UPDATE', (org, actor, action_id))
        row = q.fetchone()
        if not row: raise WorkflowError('الإجراء غير موجود', 404)
        if row['status'] != 'draft':
            return {**_public(dict(row), role), 'id': str(row['id']), 'replayed': True}
        data = validated_payload(payload, role)
        q.execute("UPDATE company_chat_actions SET status='running',updated_at=now() WHERE organization_id=%s AND actor_id=%s AND id=%s", (org, actor, action_id))
    try:
        # Explicit shared service. It re-checks current role grants, seats and Auth duplicates.
        import app
        response = current_app.make_response(app.create_employee_record(data))
        body = response.get_json() or {}
        if 200 <= response.status_code < 300:
            employee = body.get('data') or {}
            if not employee.get('id'): raise RuntimeError('Missing account receipt')
            status = 'succeeded'
            result = {'message': 'تم إنشاء حساب الموظف وحفظه في الشركة', 'employee': {k: employee.get(k) for k in ('id','full_name','email','role','phone')}, 'url': '/app/team'}
        else:
            status = 'needs_review' if response.status_code >= 500 else 'failed'
            result = {'message': str(body.get('message') or 'لم يكتمل إنشاء الحساب'), 'http_status': response.status_code}
    except Exception as exc:
        logger.warning('Account action result uncertain (%s); no retry', type(exc).__name__)
        status = 'needs_review'
        result = {'message': 'نتيجة إنشاء الحساب غير مؤكدة؛ راجع إدارة الموظفين قبل طلب حساب جديد', 'http_status': 503}
    finally:
        data.pop('password', None)
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        q.execute("UPDATE company_chat_actions SET status=%s,result=%s,updated_at=now() WHERE organization_id=%s AND actor_id=%s AND id=%s AND status='running' RETURNING *", (status, Json(result), org, actor, action_id))
        saved = q.fetchone()
        if not saved: raise WorkflowError('لم يتأكد حفظ نتيجة الإجراء؛ راجع إدارة الموظفين', 503)
        # Append the actual server result, not a model's claim. No password is stored.
        message = {'role': 'assistant', 'content': result['message'], 'action_result': {'id': str(action_id), 'kind': 'employee_create', 'status': status, 'result': result}}
        q.execute('INSERT INTO company_chat_messages(organization_id,actor_id,persona,request_id,message) VALUES(%s,%s,%s,%s,%s)', (org, actor, row['persona'], action_id, Json(message)))
        return {**_public(dict(saved), role), 'id': str(action_id)}


def tool():
    return {'type': 'function', 'name': 'prepare_employee_account', 'strict': True,
      'description': 'Open an account-creation form in this same chat when the owner asks for a new employee login. This prepares a form, not an account. Use only supplied facts; empty strings for missing values. NEVER ask for or include a password. The user enters it in the private form. No changing existing passwords or accounts.',
      'parameters': {'type': 'object', 'additionalProperties': False, 'properties': {k: {'type':'string'} for k in ('full_name','email','phone','title')}, 'required': ['full_name','email','phone','title']}}


def from_tool(session, args):
    from modules.company_chat import _identity
    org, actor, _ = _identity(session['chat_persona'])
    return prepare(org, actor, session['chat_persona'], session['chat_request_id'], args)
