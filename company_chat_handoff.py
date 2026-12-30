"""Every specialist chat can request real, durable work from permitted colleagues."""
import json
import hashlib
import re
import uuid
from flask import request
from company_workflows import AGENTS,WorkflowError
from company_identity import public_identity, legacy_installation

ALIASES={
 'barq':['الصائب','صائب','برق','المساعد'],'yusuf':['يوسف'],'salma':['سلمى','سلمي','سلمة','سلمٰى'],
 'mirna':['ميرنا','مرنة'],'mustafa':['مصطفى','مصطفي'],'mahmoud':['الحاج محمود','محمود'],
 'layla':['ليلى','ليلي'],'dareen':['دارين'],'noor':['نور'],'hana':['هنا','هناء'],'farah':['فرح']}


def request_fingerprint(body):
    value={key:body.get(key) for key in ('persona','message','file','mime_type','image_choice','budget_usd')}
    # Keep historical request identities stable while binding new requests to their recipient.
    if 'direct_target' in body:
        value['direct_target']=body['direct_target']
    if body.get('assign_to_persona') is True:
        value['assign_to_persona'] = True
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def explicit_targets(text):
    """Fast path for explicit orders; other collaboration uses the typed model tool."""
    text=re.sub('[\u064b-\u065f\u0670]','',text or '')
    if re.search(r'^\s*(?:ليه|لماذا|هل|ازاي|كيف|ما\s*تخلي|متخلي|ماتخلي|مش\s+عايز|لا\s+ت)',text):return []
    verbs=r'(?:خلي|خلّي|خلى|قول(?:ي)?\s+ل|كلم(?:ي)?|اطلب(?:ي)?\s+من|استعين(?:ي)?\s+ب|تواصل(?:ي)?\s+مع)'
    found=[]
    for key,names in ALIASES.items():
        if key=='barq':
            names=[public_identity()['coordinator_name'],'منسق الفريق','المساعد']+(names if legacy_installation() else [])
        if re.search(verbs+r'\s*'+r'(?:'+ '|'.join(map(re.escape,names+[key]))+r')(?!\w)',text,re.I):found.append(key)
    return found


def tool(allowed):
    return {'type':'function','name':'delegate_to_team','strict':True,
      'description':'Assign real internal work to company colleagues and return a tracked workflow receipt. Use when the user requests a colleague, cross-specialty work, or help from another agent. Do not pretend to message colleagues in plain text. No external sending, publishing or payments.',
      'parameters':{'type':'object','additionalProperties':False,'properties':{
        'targets':{'type':'array','items':{'type':'string','enum':sorted(allowed)},'minItems':1,'maxItems':11},
        'instruction':{'type':'string','description':'Concrete internal assignment with relevant facts and deliverables.'},
        'new_image':{'type':'boolean','description':'True only if the task needs a newly generated image.'}},
        'required':['targets','instruction','new_image']}}


def allowed_for_request():
    from modules.company_agents import identity
    import company_workflow_store as store
    from company_workflow_runner import allowed_agents
    org,actor=identity()
    with store.connection() as c,c.cursor(cursor_factory=store.RealDictCursor) as q:role=store.actor_role(q,org,actor)
    return allowed_agents(role)


def dispatch(origin,value,request_id=None):
    from modules.company_agents import submit
    if origin not in AGENTS:raise WorkflowError('إيجنت البداية غير صالح',400)
    if not isinstance(value,dict) or set(value)!={'targets','instruction','new_image'}:
        raise WorkflowError('طلب الزميل غير صالح',400)
    targets=value['targets'];instruction=value['instruction']
    if not isinstance(targets,list) or not 1<=len(targets)<=11 or any(not isinstance(x,str) or x not in AGENTS for x in targets):
        raise WorkflowError('أسماء الزملاء غير صالحة',400)
    allowed=allowed_for_request()
    if not set(targets)<=allowed:raise WorkflowError('صلاحيات حسابك لا تسمح بالتخصص المطلوب',403)
    if not isinstance(instruction,str) or not 1<=len(instruction.strip())<=4000 or not isinstance(value['new_image'],bool):
        raise WorkflowError('تفاصيل التكليف غير صالحة',400)
    body=request.get_json(silent=True) or {}
    if 'direct_target' in body:
        target=body['direct_target']
        if not isinstance(target,str) or target not in AGENTS or target==origin or targets!=[target]:
            raise WorkflowError('اختار زميل واحد مختلف للمحادثة',422)
        if origin not in allowed:
            raise WorkflowError('صلاحيات حسابك لا تسمح بتخصص المرسل',403)
        named=explicit_targets(instruction)
        if named and named!=[target]:
            raise WorkflowError('اسم الزميل في الرسالة مختلف عن اختيارك. راجع المستلم.',422)
        if value['new_image'] or any(body.get(k) for k in ('file','mime_type','image_choice','eval','reset')):
            raise WorkflowError('المحادثة المباشرة نصية فقط، استخدم المحادثة العادية لهذا الطلب',422)
    original=str(body.get('message') or '').strip()
    if value['new_image'] and body.get('image_choice')!='new':
        return {'reply':'التكليف محتاج صورة جديدة. اختار توليدها عشان يبدأ التصميم داخل المكتب.',
          'choices':['new'],'team_draft':value,'records':[],'image':None,'cost_usd':0}
    try:rid=str(uuid.UUID(str(request_id or body.get('request_id'))))
    except (ValueError,TypeError):raise WorkflowError('حدّث الصفحة لتسجيل التكليف بمعرف يمنع تكراره',400) from None
    default_budget=min(4,1+len(set(targets))*.25+(.5 if value['new_image'] else 0))
    payload={'instruction':instruction.strip(),'request_id':rid,'budget_usd':body.get('budget_usd',default_budget),
      **{k:body[k] for k in ('file','mime_type') if k in body}}
    if value['new_image']:payload['image_choice']='new'
    context={'agent':origin,'targets':sorted(set(targets)),'owner_request':original,
             'request_fingerprint':request_fingerprint(body)}
    if 'direct_target' in body:
        context['direct']=True
    result=submit(payload,chat_origin=context)
    names='، '.join(AGENTS[k][0] for k in targets)
    result['reply']='اتسجل التكليف مع '+names+'؛ النتيجة هتظهر هنا بعد التنفيذ.'
    result['persona']=origin
    return result


def existing(origin,request_id):
    """A lost HTTP reply cannot enqueue a second job or repeat a paid routing call."""
    from modules.company_agents import identity
    import company_workflow_store as store
    try:rid=str(uuid.UUID(str(request_id)))
    except (ValueError,TypeError):raise WorkflowError('معرف الطلب غير صالح',400) from None
    org,actor=identity()
    with store.connection() as c,c.cursor(cursor_factory=store.RealDictCursor) as q:
        store.actor_role(q,org,actor)
        q.execute('SELECT id,status,inputs FROM company_agent_workflows WHERE organization_id=%s AND created_by=%s AND request_id=%s',(org,actor,rid))
        row=q.fetchone()
    if not row:return None
    context=(row['inputs'] or {}).get('chat_origin') or {}
    body=request.get_json(silent=True) or {}
    if context.get('agent')!=origin or context.get('request_fingerprint')!=request_fingerprint(body):
        raise WorkflowError('معرف الطلب مستخدم لتكليف مختلف',409)
    return {'persona':origin,'workflow_id':str(row['id']),'status':row['status'],
      'reply':'التكليف مسجل بالفعل؛ بنعرض حالته ونتيجته هنا من غير تكرار التنفيذ.','created':False,'cost_usd':0}
