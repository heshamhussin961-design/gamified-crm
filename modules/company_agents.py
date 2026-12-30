"""Authenticated Saeb team workflow entry points, preserving existing CRM APIs."""
import base64,logging,os,uuid
from decimal import Decimal,InvalidOperation
from flask import Blueprint,request
import core
from core import check_role,rate_limit,audit_log
import company_workflow_store as store
from company_workflows import WorkflowError,AGENTS
bp=Blueprint('company_agents',__name__)
logger=logging.getLogger(__name__)

def identity():
    org=core.get_tenant() or core._org_for_user(request.user_id)
    if not org:raise WorkflowError('الشركة غير مرتبطة بحسابك',403)
    return str(org),str(request.user_id)

def safe_action(fn):
    try:return fn()
    except WorkflowError as exc:return core.error_response(str(exc),exc.status)
    except Exception:
        logger.exception('Company workflow unavailable')
        return core.error_response('تعذر الوصول إلى سجل الفريق؛ لم يؤكد التنفيذ',503)

def submit(body,chat_origin=None):
    org,actor=identity()
    if not store.worker_status()['available']:raise WorkflowError('عامل الفريق غير متصل؛ لم يسجل تكليف جديد',503)
    instruction=str(body.get('instruction') or '').strip()
    if not 1<=len(instruction)<=6000:raise WorkflowError('اكتب التكليف حتى 6000 حرف')
    try:
        rid=str(uuid.UUID(str(body.get('request_id'))));budget=Decimal(str(body.get('budget_usd','1')))
        if not budget.is_finite() or not Decimal('.05')<=budget<=4:raise ValueError()
    except (ValueError,TypeError,InvalidOperation):raise WorkflowError('معرف الطلب أو حد التكلفة غير صالح') from None
    import company_agent_runtime as runtime
    if runtime.unlimited_spend():
        budget = None
    inputs={}
    if chat_origin is not None:
        from company_chat_handoff import allowed_for_request
        if chat_origin.get('agent') not in AGENTS or not set(chat_origin.get('targets') or [])<=allowed_for_request():
            raise WorkflowError('تخصص التكليف غير مسموح',403)
        inputs['chat_origin']=chat_origin
    if body.get('image_choice'):
        if body['image_choice']!='new':raise WorkflowError('اختيار الصور غير صالح')
        inputs['image_choice']='new'
    if body.get('file'):
        mime=body.get('mime_type')
        if mime not in ('application/pdf','image/png','image/jpeg','image/webp'):raise WorkflowError('المرفق لازم يكون PDF أو صورة')
        try:
            data=str(body['file'])
            if len(data)>14000000:raise ValueError()
            raw=base64.b64decode(data,validate=True)
            if not raw or len(raw)>10000000:raise ValueError()
        except (ValueError,TypeError):raise WorkflowError('المرفق غير صالح أو أكبر من 10 ميجابايت') from None
        inputs['attachment']={'mime':mime,'data':data}
    row,created=store.create(org,actor,rid,instruction,budget,inputs)
    return {'workflow_id':str(row['id']),'status':row['status'],'created':created,
      'reply':'التكليف اتسجل؛ تابع النتيجة هنا','cost_usd':float(row.get('cost_usd') or 0),'provider':'openai','completed':row['status']=='succeeded'}

@bp.route('/api/agent/workflows',methods=['POST'])
@check_role(['owner','admin','manager','accountant'])
@rate_limit('company_workflow_create',max_per_min=6)
def create_workflow():
    return safe_action(lambda:core.success_response(submit(request.get_json(silent=True) or {})))

@bp.route('/api/agent/workflows',methods=['GET'])
@check_role(['owner','admin','manager','accountant'])
def list_workflows():
    if request.args.get('view') == 'office':
        return safe_action(lambda:core.success_response({'desks':store.office(*identity())}))
    if request.args.get('view') == 'history':
        offset = request.args.get('offset', 0, type=int)
        if offset < 0 or offset > 2147483647:
            return core.error_response('قيم البحث غير صالحة',400)
        return safe_action(lambda: core.success_response({
            'workflows': store.listing(*identity(), history=True, offset=offset),
        }))
    def read():
        org, actor = identity()
        if 'prior_request' not in request.args:
            return core.success_response({'workflows': store.listing(org, actor)})
        try:
            rid = str(uuid.UUID(request.args['prior_request']))
        except ValueError:
            raise WorkflowError('معرف الطلب غير صالح', 400) from None
        return core.success_response({'receipt': store.prior_chat_receipt(org, actor, rid)})
    return safe_action(read)

@bp.route('/api/agent/workflows/<uuid:workflow>',methods=['GET'])
@check_role(['owner','admin','manager','accountant'])
def get_workflow(workflow):
    return safe_action(lambda:core.success_response(store.get(*identity(),str(workflow))))

@bp.route('/api/agent/workflows/<uuid:workflow>/queue',methods=['POST'])
@check_role(['owner','admin'])
@rate_limit('company_workflow_queue',max_per_min=30)
def update_workflow_queue(workflow):
    def change():
        body = request.get_json(silent=True)
        if not isinstance(body,dict) or set(body) != {'action'}:
            raise WorkflowError('إجراء واحد مطلوب',400)
        updated = store.set_queue(*identity(),str(workflow),body['action'])
        return core.success_response(updated)
    return safe_action(change)


@bp.route('/api/agent/workflows/<uuid:workflow>/cancel',methods=['POST'])
@check_role(['owner','admin','manager','accountant'])
def cancel_workflow(workflow):
    return safe_action(lambda:core.success_response({'cancelled':store.cancel(*identity(),str(workflow))}))

@bp.route('/api/agent/workflows/readiness',methods=['GET'])
@check_role(['owner','admin','manager','accountant'])
def readiness():
    from openai_company_agents import key_configured
    import company_agent_runtime as runtime
    from modules.company_chat import _file_key
    return safe_action(lambda:core.success_response({'provider':'openai','unlimited_spend':runtime.unlimited_spend(),'roles':list(AGENTS),'worker':store.worker_status(),
      'openai_configured':key_configured(),'ledger_configured':bool(os.environ.get('LOCAL_PG_DSN')),
      'artifact_signing_configured':bool(_file_key()),'operations_enabled':False,'configuration_is_not_connectivity_proof':True}))

@bp.route('/api/agent/usage',methods=['GET'])
@check_role(['owner','admin'])
def usage():
    import company_agent_runtime as runtime
    return core.success_response({'spent':runtime.spent_today(),'cap':runtime.daily_cap(),'day':runtime.dubai_day(),'estimated':True})

@bp.route('/api/agent/usage/cap',methods=['PUT'])
@check_role(['owner'])
@audit_log('company_agent_cap')
def usage_cap():
    def save():
        import company_agent_runtime as runtime
        org, actor = identity()
        if (request.get_json(silent=True) or {}).get('mode') == 'unlimited':
            core.set_setting(runtime.spend_policy_key(org), 'unlimited', actor)
            return core.success_response({'cap': None, 'unlimited': True})
        try:value=Decimal(str((request.get_json(silent=True) or {}).get('cap')))
        except InvalidOperation:raise WorkflowError('حد الصرف غير صالح') from None
        if not value.is_finite() or not 0<=value<=50:raise WorkflowError('اختار سقف من صفر إلى 50 دولار')
        core.set_setting('company_agents_daily_usd',float(value),request.user_id)
        core.set_setting(runtime.spend_policy_key(org), 'limited', actor)
        return core.success_response({'cap':float(value)})
    return safe_action(save)


@bp.route('/api/virtual-office', methods=['GET'])
@check_role(['owner', 'admin', 'manager'])
def virtual_office():
    from modules.virtual_office import snapshot

    def load():
        response, status = core.success_response(snapshot(*identity()))
        response.headers['Cache-Control'] = 'private, no-store'
        return response, status

    return safe_action(load)


@bp.route('/api/virtual-office/break', methods=['POST'])
@check_role(['owner', 'admin'])
@audit_log('office_agent_break', 'agent')
@rate_limit('office_agent_break', max_per_min=20)
def virtual_office_break():
    import company_breaks

    def perform():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or set(payload) != {'agent', 'minutes'}:
            raise WorkflowError('حدّد الإيجنت ومدة الراحة فقط')
        return core.success_response(company_breaks.change(*identity(), payload['agent'], payload['minutes']))

    return safe_action(perform)
