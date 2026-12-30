"""Private company chats; the existing customer/management API remains separate."""
import base64,hashlib,hmac,logging,os,re,time,uuid
from flask import Blueprint,request
import core
from core import check_role,rate_limit,success_response,error_response
bp=Blueprint('company_chat',__name__)
logger=logging.getLogger(__name__)
_IMG_RE=None
_IMG_NEG_RE=None
_IMG_DAILY_MAX=10
_AGENT_FILES=os.path.join(os.environ.get('FILE_STORAGE_PATH','/app/uploads'),'agent_files')
_FILE_LINK_DAYS=7
_INTERNAL_PATH_RE=re.compile(r'(?:sandbox:)?(?:file://)?(?<![\w/])/mnt/(?:session|user-data|data|outputs)/[^\s`\'")\]<>،]+|https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?::\d+)?(?:/[^\s`\'")\]<>،]*)?',re.I)
_LOCAL_IMG_RE=re.compile(r'بنك|محلي|مخزن|مخزنة|saved|bank|local',re.I)
_GEN_NEG_RE=re.compile(r'من غير توليد|بدون توليد|مش عايز توليد|no generation',re.I)
def _file_key():
    # Existing dedicated file signing secret, purpose-separated by _file_sig.
    return (os.getenv('PERSONA_FILE_SECRET') or os.getenv('FILE_SIGN_KEY') or '').strip()
def _public_base():
    from company_identity import public_origin
    return public_origin()

def _identity(persona):
    from modules.company_agents import identity
    from company_workflow_runner import allowed_agents
    from company_workflows import WorkflowError
    from company_workflow_store import connection,actor_role,RealDictCursor
    org,actor=identity()
    with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as q:
        role=actor_role(q,org,actor)
    if persona not in allowed_agents(role):raise WorkflowError('التخصص غير متاح لصلاحيات حسابك',403)
    core.set_tenant(org)
    return org,actor,role

@bp.teardown_request
def clear_company_context(error=None):
    core.clear_tenant()

@bp.route('/api/agent/persona-history',methods=['GET'])
@check_role(['owner','admin','manager','accountant'])
def persona_history():
    from modules.company_agents import safe_action
    def read():
        from company_chat_store import history
        p=str(request.args.get('persona') or '')
        org,actor,_=_identity(p)
        return success_response({'messages':history(org,actor,p)})
    return safe_action(read)

@bp.route('/api/agent/chat-requests/<uuid:rid>',methods=['GET'])
@check_role(['owner','admin','manager','accountant'])
def chat_receipt(rid):
    from modules.company_agents import safe_action,identity
    from company_chat_store import receipt
    return safe_action(lambda:success_response(receipt(*identity(),str(rid))))

def _queue_break_text(body, persona, message, waiting=True):
    """Queue an internal text job only. The dispatcher preserves role and request checks."""
    import company_agent_runtime as runtime
    from company_chat_handoff import dispatch, explicit_targets
    from company_workflows import WorkflowError

    # dispatch reads the original request too. Never forward redacted credentials or
    # reinterpret an attachment, image confirmation or account action as a text job.
    if (body.get('file') or body.get('image_choice') or _wants_image(message)
            or _local_image_request(message)):
        if 'direct_target' in body:
            raise WorkflowError('المحادثة المباشرة نصية فقط. استخدم المحادثة العادية للصور والمرفقات.', 422)
        raise WorkflowError('الإيجنت في استراحة. المرفقات وطلبات الصور لم تُسجّل، أعد إرسالها بعد رجوعه.', 422)
    if re.search(r'بيانات الدخول مخفية|باس\s*و[رو]د|باسوورد|كلم[ةه]\s*(?:ال)?(?:سر|مرور)|'
                 r'\b(?:pass(?:word|wd|code)|pwd|api[_ -]?key|secret|token)\b', message, re.I):
        raise WorkflowError('لم يُسجّل الطلب. استخدم الخانة المخصصة لبيانات الدخول.', 422)
    if not runtime.budget_ok():
        raise WorkflowError('وصلنا لسقف صرف المساعد اليوم؛ النتائج السابقة محفوظة', 429)
    targets = [body['direct_target']] if 'direct_target' in body else explicit_targets(message) or [persona]
    result = dispatch(persona, {'targets': targets,
                                'instruction': message, 'new_image': False}, body.get('request_id'))
    if waiting and result.get('workflow_id') and result.get('created', True):
        result['reply'] = 'الإيجنت في استراحة. اتسجّل طلبك في قائمة الانتظار، وهتظهر النتيجة هنا بعد رجوعه وتنفيذ الطلب.'
    return result


def _answer(body,p,org,actor,role):
    import company_breaks
    from company_chat_handoff import existing
    import company_chat_actions as actions
    text=str(body.get('message') or '').strip()
    if 'direct_target' in body and (actions.account_intent(text) or body.get('_credentials_removed')):
        from company_workflows import WorkflowError
        raise WorkflowError('استخدم شاشة الحسابات لطلبات الإدارة وبيانات الدخول',422)
    import company_contracts
    if 'direct_target' not in body and company_contracts.enabled(org) and company_contracts.intent(text):
        return company_contracts.prepare(org,actor,p,body['request_id'],body.get('language','ar'))
    if actions.account_intent(text):
        return actions.prepare(org,actor,p,body['request_id'],actions.defaults_from_text(text))
    if body.get('_credentials_removed'):
        return {'reply':'بيانات الدخول اتشالت من الرسالة. لإنشاء حساب جديد، اطلب إنشاء حساب موظف واكتب الباسورد في الخانة المخصصة داخل المحادثة.','cost_usd':0}
    prior=existing(p,body['request_id'])
    if prior:return prior
    with company_breaks.chat_slot(org,p) as waiting:
        if 'direct_target' in body:
            return _queue_break_text(body,p,text,waiting=waiting)
        if waiting:
            return _queue_break_text(body,p,text)
        return _answer_now(body,p,org,actor,role,text)


def _answer_now(body,p,org,actor,role,text):
    import company_agent_runtime as runtime
    from company_workflows import WorkflowError,MANAGED_NAMES
    from company_chat_handoff import explicit_targets,dispatch
    from company_context import context_block
    from company_workflow_runner import allowed_agents
    key='company_chat_session_'+org+'_'+actor+'_'+p
    session=core.get_setting(key,{},fresh=True) or {}
    target=[p] if body.get('assign_to_persona') is True else explicit_targets(text)
    if target:
        return dispatch(p,{'targets':target,'instruction':text,'new_image':_wants_image(text)},body['request_id'])
    draft=session.get('pending_team_draft')
    if draft and draft.get('q')==text and body.get('image_choice')=='new':
        return dispatch(p,draft['value'],body['request_id'])
    editing=bool(body.get('file') and str(body.get('mime_type','')).startswith('image/') and re.search(r'عدّل|عدل|غيّر|غير|حط|شيل|ضيف|edit|change|remove|replace',text,re.I))
    image_mode=p in ('dareen','mirna') and (_wants_image(text) or editing)
    if image_mode and body.get('image_choice') not in ('new','bank'):
        return {'reply':'اختار بدء تعديل الصورة المرفقة' if editing else 'اختار صورة محفوظة من محادثاتك أو توليد صورة جديدة','choices':['new'] if editing else ['bank','new'],'cost_usd':0}
    if image_mode and body.get('image_choice')=='bank':
        from company_chat_store import history
        saved=[m for m in history(org,actor,p) if m.get('image_url')]
        if saved:return {'reply':'آخر صورة محفوظة في محادثتك','image_url':saved[-1]['image_url'],'image':saved[-1]['image_url'],'cost_usd':0}
        return {'reply':'مفيش صورة محفوظة في محادثتك لسه؛ تقدر تختار توليد صورة جديدة','choices':['new'],'cost_usd':0}
    if p == 'salma' and not body.get('file'):
        import salma_reelly
        try:
            lookup = salma_reelly.direct_query(text)
        except ValueError as exc:
            raise WorkflowError('اكتب اسم المشروع أو رقمه فقط بعد «ريللي:»',400) from exc
        if lookup:
            return salma_reelly.direct_reply(org,actor,lookup,body.get('language','ar'))
    if not _file_key():raise WorkflowError('تسليم ملفات الفريق غير مهيأ؛ لم يبدأ طلب مدفوع',503)
    if not runtime.budget_ok():raise WorkflowError('وصلنا لسقف صرف المساعد اليوم؛ النتائج السابقة محفوظة',429)
    if image_mode:
        from company_images import generate
        source=body if body.get('file') and str(body.get('mime_type','')).startswith('image/') else None
        artifact,cost,note=generate(text,text,actor,None if runtime.unlimited_spend() else 1,'new',role,source=source)
        return {'reply':'اتعملت الصورة واتحفظت'+note,'image':artifact['url'],'image_url':artifact['url'],'artifacts':[artifact],'cost_usd':float(cost)}
    attachments=[]
    if body.get('file'):
        mime=body.get('mime_type','')
        if mime not in ('application/pdf','image/png','image/jpeg','image/webp'):raise WorkflowError('أرفق صورة أو PDF',400)
        try:
            if len(body['file'])>14000000:raise ValueError()
            raw=base64.b64decode(body['file'],validate=True)
            if not raw or len(raw)>10000000:raise ValueError()
        except (ValueError,TypeError):raise WorkflowError('المرفق غير صالح أو أكبر من 10 ميجابايت',400) from None
        attachments=[{'type':'document' if mime=='application/pdf' else 'image','source':{'type':'base64','media_type':mime,'data':body['file']}}]
    session.update(enable_team_handoff=True,team_allowed_agents=sorted(allowed_agents(role)),chat_persona=p,chat_request_id=body['request_id'],enable_account_form=bool(core.ROLE_GRANTS.get(role)),enable_catalog=p in ('salma','yusuf') and role!='accountant',ui_language='en' if body.get('language')=='en' else 'ar')
    session['prefer_reelly']=bool(p=='salma' and re.search(r'ريل[لّ]?ي|ريلي|reelly', text, re.I))
    session['prefer_catalog']=bool(p=='salma' and re.search(r'مشروع|مشاريع|عقار|وحدات|شقق|فيلا|مطو[رّ]|أوف.?بلان|اوف.?بلان|off.?plan|catalog|propert|project',text,re.I))
    session.update(enable_crm=True,crm_actor=actor,crm_org=org,crm_persona=p)
    if p=='salma' and re.search(r'ابحث|إبحث|بحثي|دور|دوّر|research|search|look\s+up',text,re.I):session['require_web']=True
    try:
        reply,cost=runtime.run(MANAGED_NAMES[p],text+context_block(p,role),session=session,attachments=attachments,train=False)
        action_receipt=session.pop('action_receipt',None)
        if action_receipt:return {**action_receipt,'cost_usd':cost}
        receipt=session.pop('team_receipt',None)
        if receipt:
            draft=receipt.pop('team_draft',None)
            if draft:session['pending_team_draft']={'q':text,'value':draft}
            return {**receipt,'cost_usd':cost}
        meta=runtime.last_run_meta()
        if meta.get('state')!='ok':raise WorkflowError('المساعد لم يكمل الرد؛ التكلفة الفعلية محفوظة',409)
        note,image,links=_agent_files(actor,session,no_images=p in ('dareen','mirna'))
        reply=_scrub_internal(reply,links)+note
        if not reply.strip():raise WorkflowError('المساعد رجع رد فارغ؛ لم ندعِ اكتمال المهمة',409)
        return {'reply':reply,'image':image,'cost_usd':cost,'provider':'openai'}
    finally:
        from company_crm_tools import forget_read_context
        forget_read_context(session)
        for field in ('enable_team_handoff','team_allowed_agents','chat_persona','chat_request_id','enable_account_form','require_web','enable_catalog','prefer_catalog','prefer_reelly','ui_language','enable_crm','crm_actor','crm_org','crm_persona'):session.pop(field,None)
        core.set_setting(key,session)

@bp.route('/api/agent/persona-chat',methods=['POST'])
@check_role(['owner','admin','manager','accountant'])
@rate_limit('company_persona_chat',max_per_min=15)
def persona_chat():
    from company_workflows import WorkflowError
    from company_chat_handoff import request_fingerprint
    import company_chat_store as store
    body=request.get_json(silent=True) or {}
    if not isinstance(body,dict):return error_response('محتوى الطلب غير صالح',400)
    from company_chat_actions import clean_question
    original=str(body.get('message') or '').strip()
    body={**body,'message':clean_question(original),'_credentials_removed':clean_question(original)!=original}
    p=str(body.get('persona') or '')
    try:
        org,actor,role=_identity(p)
        text=str(body.get('message') or '').strip()
        if not 1<=len(text)<=4000:raise WorkflowError('اكتب رسالة من حرف إلى 4000 حرف')
        try:rid=str(uuid.UUID(str(body.get('request_id'))))
        except (ValueError,TypeError):raise WorkflowError('حدّث الصفحة لتسجيل الطلب بدون تكرار') from None
        with store.claim(org,actor,p,rid,request_fingerprint(body)) as old:
            if old:
                if old.get('error'):return error_response(old['error'],old.get('error_status',409))
                from company_artifacts import resolve
                for artifact in old.get('artifacts') or []:resolve(actor,artifact)
                return success_response({**old,'replayed':True})
            try:
                result={'persona':p,**_answer(body,p,org,actor,role)}
                if result.get('choices') and body.get('assign_to_persona') is True:
                    result['assign_to_persona'] = True
                store.complete(org,actor,p,rid,text,result)
                return success_response(result)
            except WorkflowError as exc:
                store.fail(org,actor,rid,str(exc),exc.status)
                raise
            except Exception:
                logger.exception('Company chat request failed; automatic paid retry disabled')
                store.fail(org,actor,rid,'نتيجة الطلب غير مؤكدة؛ توقفت إعادة الإرسال لحين المراجعة',503,uncertain=True)
                raise
    except WorkflowError as exc:return error_response(str(exc),exc.status)
    except Exception:
        logger.exception('Company chat unavailable')
        return error_response('تعذر إكمال الطلب؛ راجع سجل المحادثة قبل تكراره',503)


@bp.route('/api/agent/chat-actions/<uuid:action_id>',methods=['GET'])
@check_role(['owner','admin','manager'])
def get_chat_action(action_id):
    from modules.company_agents import safe_action,identity
    from company_chat_actions import get
    return safe_action(lambda:success_response(get(*identity(),str(action_id))))


@bp.route('/api/agent/chat-actions/<uuid:action_id>',methods=['POST'])
@check_role(['owner','admin','manager'])
@rate_limit('company_chat_action',max_per_min=6)
@core.audit_log('assistant_employee_create',target_type='employee')
def execute_chat_action(action_id):
    from modules.company_agents import safe_action,identity
    from company_chat_actions import execute
    return safe_action(lambda:success_response(execute(*identity(),str(action_id),request.get_json(silent=True))))

def _wants_image(q):
    """طلب صورة صريح بس: فعل طلب + كلمة صورة، ومن غير نفي ولا «نصي فقط».

    ⚠️ كان أي ذكر لكلمة «صور/تصميم» بيقلب الرسالة لتوليد صورة — حتى «دون أدوات أو صور»
    (٢٤ أكتوبر). الشك = لأ: الغلط هنا بيصرف فلوس OpenAI ويضيّع الرد.
    """
    global _IMG_RE, _IMG_NEG_RE
    if _IMG_RE is None:
        _IMG_RE = re.compile(
            r'(?:اعمل|اعملي|اعمليلي|اعملّي|تعمل|تعملي|تصمم|ترسم|تولد|ولّد|ولد|ولّدي|ولدي|ارسم|ارسمي|صمم|صمّم|صممي|صمّمي|جهز|جهّز|جهزي|جهّزي|'
            r'عايزك|عاوزك|محتاجك|عايز|عايزة|عاوز|محتاج|هات|هاتي|generate|create|make|draw|design)\W+(?:\w+\W+){0,3}?'
            r'(?:صورة|صوره|صور|بوستر|بانر|لوجو|شعار|انفوجراف|image|photo|picture|poster|banner|logo|thumbnail|'
            r'png|jpe?g|webp|svg)', re.I)
        _IMG_NEG_RE = re.compile(
            r"(?:(?:^|\W)(?:لا|بلا|بدون|دون|مش|ما|متعمل|ماتعمل|متعمليش|من غير|no|not|without|don'?t)\W+(?:\w+\W+){0,3}?"
            r'(?:صور|صوره|صورة|أدوات|ادوات|توليد|image|images|tools)|نصي(?:ًا|ا)?\s+فقط|نص\s+فقط|نصيًا|نصيا|'
            r'text[ -]only|اختبار\s+نصي)', re.I)
    q = q or ''
    # Egyptian correction: "لا اعملي صورة" means "No, make me an image".
    # Keep actual prohibitions such as "لا تعملي صورة" and "ماتعمليش" negative.
    q = re.sub(r'^\s*لا\s*[،,]?\s+(?=(?:اعمليلي|اعملي|اعمل|ارسمي|ارسم|صممي|صمم|ولدي|ولد)\b)', '', q)
    return bool(_IMG_RE.search(q)) and not _IMG_NEG_RE.search(q)

def _local_image_request(q):
    """طلب صورة/PNG **بأدوات محلية ومن غير توليد** (٢٥ أكتوبر — D1، قرار المتحكم): حسين قرر إن الصور كلها من ChatGPT أو بنك الصور،
    فالإيجنت مايعملش صورة بالكود. لازم التلات مع بعض: طلب صورة + إشارة «ملف/أدوات محلية» + نفي صريح للتوليد — عشان
    «عايز بوست من غير توليد صور» (طلب نص) مايتفسّرش غلط."""
    _wants_image('')                 # بيجهّز _IMG_RE (بيتبني كسول جوه _wants_image)
    q = q or ''
    return bool(_IMG_RE.search(q) and _LOCAL_IMG_RE.search(q) and _GEN_NEG_RE.search(q))

def _file_sig(rel, exp):
    key = _file_key()
    if not key:
        raise RuntimeError('PERSONA_FILE_SECRET مش متظبط — لينكات الملفات مقفولة')
    k = hashlib.sha256(('persona-file:' + key).encode()).digest()
    return hmac.new(k, f'{rel}|{exp}'.encode(), 'sha256').hexdigest()[:32]

def _png_link(data_url, uid):
    """صورة ChatGPT (اللي بتظهر جوه الشات) → ملف PNG عندنا + لينك تنزيل موقّع (٢٥ أكتوبر — طلب حسين/روك).
    بيرجّع (سطر جاهز يتلزق في الرد، اللينك)، أو ('', '') لو حصل عطل — الصورة جوه الشات بتفضل موجودة في الحالتين."""
    if not data_url or not str(data_url).startswith('data:image/') or not _file_key():
        return '', ''
    try:
        import io

        from PIL import Image
        raw = base64.b64decode(str(data_url).split(',', 1)[1])
        d = os.path.join(_AGENT_FILES, str(uid))
        os.makedirs(d, exist_ok=True)
        name = f'image_{uuid.uuid4().hex}.png'
        with Image.open(io.BytesIO(raw)) as im:
            im.save(os.path.join(d, name), 'PNG', optimize=True)
        exp = str(int(time.time()) + _FILE_LINK_DAYS * 86400)
        rel = f'{uid}/{name}'
        url = f'{_public_base()}/api/agent/persona-file/{rel}?e={exp}&s={_file_sig(rel, exp)}'
        return f'\n\n🖼️ نسخة PNG للتنزيل (اللينك شغّال {_FILE_LINK_DAYS} أيام): {url}', url
    except Exception:
        logger.warning('png_link: تحويل الصورة لـPNG فشل', exc_info=True)
        return '', ''

def _agent_files(uid, ses, expect=False, no_images=False):
    """ملفات الإيجنت الجديدة من sandbox جلسته (Files API — مجاني) → تتحفظ عندنا + لينكات بتوقيع.

    ⚠️ قبل كده الإيجنت (دارين) كان بيعمل الملف في sandbox Anthropic ويقول «اتعمل» ومحدش يشوفه.
    expect: الرد بيذكر outputs — الملف بيظهر في Files API بعد ثواني من آخر الجلسة، فنستنى شوية.
    بيرجّع (سطر للرد، أول صورة كـdata-URL أو None).
    """
    import company_agent_runtime
    from werkzeug.utils import secure_filename
    sid = (ses or {}).get('sid')
    if not sid:
        return '', None, {}
    if not _file_key():
        return ('\n\n⚠️ لينكات الملفات مقفولة (PERSONA_FILE_SECRET مش متظبط على السيرفر) — الملفات اللي الإيجنت عملها مش هتتسلّم.'
                if expect else ''), None, {}
    seen = set(ses.get('files_seen') or [])
    new = company_agent_runtime.session_files(sid, seen)
    for _ in range(12 if expect and not new else 0):
        time.sleep(2.5)
        new = company_agent_runtime.session_files(sid, seen)
        if new:
            break
    if not new:
        if expect:
            return ('\n\n⚠️ الإيجنت قال إنه عمل ملف، بس السيرفر مالقاهوش في ملفات الجلسة — '
                    'اعتبره مش موجود لحد ما يظهر.'), None, {}
        return '', None, {}
    d = os.path.join(_AGENT_FILES, str(uid))
    os.makedirs(d, exist_ok=True)
    exp = str(int(time.time()) + _FILE_LINK_DAYS * 86400)
    base = _public_base()
    lines, first_img, dropped, links = [], None, 0, {}
    for fid, fname, mime, data in new:
        if no_images and (mime or '').startswith('image/'):
            # ⚠️ ٢٤ أكتوبر (حسين): صور ميرنا/دارين من ChatGPT بس — صورة اتعملت بالكود في الـsandbox ماتتسلّمش
            seen.add(fid)
            dropped += 1
            continue
        stem,ext=os.path.splitext(os.path.basename(fname or 'file'))
        safe_stem=secure_filename(stem) or 'file'
        safe_ext=secure_filename(ext.lstrip('.'))
        name = f'{fid[-10:]}_{safe_stem}'+('.'+safe_ext if safe_ext else '')
        with open(os.path.join(d, name), 'wb') as fh:
            fh.write(data)
        seen.add(fid)
        rel = f'{uid}/{name}'
        url = f'{base}/api/agent/persona-file/{rel}?e={exp}&s={_file_sig(rel, exp)}'
        links[os.path.basename(fname or name)] = url
        lines.append(f'- {fname} ({max(1, len(data) // 1024)} KB، {mime}): {url}')
        if first_img is None and (mime or '').startswith('image/') and len(data) < 3_000_000:
            first_img = f'data:{mime};base64,' + base64.b64encode(data).decode()
    ses['files_seen'] = sorted(seen)[-200:]
    note = (f'\n\n📎 الملفات (اللينك شغّال {_FILE_LINK_DAYS} أيام):\n' + '\n'.join(lines)) if lines else ''
    if dropped:
        note += ('\n\n⚠️ اتعملت صورة بالكود ومااتسلّمتش — الصور بتتعمل من ChatGPT بس. '
                 'اطلبها تاني بـ«اعملي صورة …».')
    return note, first_img, links

def _scrub_internal(text, links=None):
    """مسارات/لينكات داخلية في رد الإيجنت (/mnt/session/outputs/…، localhost) ماتوصلش للمستخدم كنص.
    لو الملف اتسلّم فعلًا → لينك التنزيل الموقّع بتاعه، وإلا جملة محايدة. (٢٥ أكتوبر — دارين كانت بتكتب المسار.)"""
    if not text:
        return text
    links = links or {}

    def _sub(m):
        name = os.path.basename(m.group(0).split('?', 1)[0].rstrip('/'))
        return links.get(name) or '(ملف داخلي في بيئة الإيجنت — اللينك الحقيقي في 📎 الملفات لو اتسلّم)'
    return _INTERNAL_PATH_RE.sub(_sub, text)

@bp.route('/api/agent/persona-file/<uid>/<name>', methods=['GET'])
def persona_file(uid, name):
    """تنزيل ملف عمله إيجنت — باللينك الموقّع بس (مفيش توكن في <a href>).

    ⚠️ مش @rate_limit: الديكوريتور ده بيلف require_auth، واللينك بيتفتح من المتصفح من غير توكن.
    """
    from flask import send_file
    from core import _ip_rate_ok
    if not _ip_rate_ok('persona_file', max_per_min=30):
        return error_response('طلبات كتير — استنى دقيقة', 429)
    exp, sig = request.args.get('e', ''), request.args.get('s', '')
    if not re.fullmatch(r'[0-9a-f-]{36}', uid) or not re.fullmatch(r'[\w.-]{1,200}', name) or '..' in name:
        return error_response('لينك غلط', 400)
    if (not _file_key() or not exp.isdigit() or int(exp) < time.time()
            or not hmac.compare_digest(sig, _file_sig(f'{uid}/{name}', exp))):
        return error_response('اللينك منتهي أو غلط', 403)
    path = os.path.join(_AGENT_FILES, uid, name)
    if not os.path.isfile(path):
        return error_response('الملف مش موجود', 404)
    response=send_file(path,download_name=name.split('_',1)[-1],as_attachment=True)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Content-Security-Policy']="sandbox; default-src 'none'; base-uri 'none'; form-action 'none'"
    response.headers['Cache-Control']='private, no-store'
    return response
