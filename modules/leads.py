"""
الليدز: القايمة، الفتح، الحالة، الإضافة، الاستيراد، والتوزيع

اتنقل من `app.py` ضمن تقسيم الملف (شوف `docs/SPLITTING_APP.md`).
المسارات **زي ما هي بالحرف** — الـBlueprint مسجّل من غير `url_prefix`،
فأي نداء في الواجهة أو تكامل خارجي مابيتأثرش.
"""
import contextlib
import io
import os
import re
import threading
from datetime import datetime, timedelta

from flask import (
    Blueprint,  # noqa: F401
    jsonify,
    request,
    send_file,
)

import contact_privacy
import ml_scoring
from core import (
    LEAD_OPEN_CAP,
    _my_role,
    _open_leads_count,
    agent_is_observing,
    agent_paused_response,
    audit_log,
    check_role,
    db,
    deny_private_assign,
    error_response,
    hidden_lead_owner_ids,
    is_accounts_owner,
    logger,
    or_ilike,
    paginated,
    pgrst_lit,
    quiet,
    rate_limit,
    require_auth,
    send_push_to_employee,
    success_response,
    supabase,
)
from lead_upsert import upsert_lead


def _batch_overview():
    from modules.company_agents import identity
    import lead_batches
    org, actor = identity()
    return success_response(lead_batches.overview(org, actor, request.args.get('employee_id')))

bp = Blueprint('leads', __name__)


@bp.route('/api/lead-batches', methods=['GET'])
@require_auth
def lead_batch_overview():
    from modules.company_agents import safe_action
    return safe_action(_batch_overview)

_VIEW_DEDUPE_MIN = 30

@bp.route('/api/leads', methods=['GET'])
@rate_limit('leads_list', max_per_min=90)
@require_auth
@paginated()
def get_leads():
    """جيب الليدز — الموظف يشوف بتوعه، الأدمن والمانيجر يشوفوا الكل"""
    try:
        status = request.args.get('status')
        quality = request.args.get('quality')
        project_id = request.args.get('project_id')
        search = request.args.get('search')
        assigned_to = request.args.get('assigned_to')  # للأدمن: فلتر بموظف معين
        ad_campaign_id = request.args.get('ad_campaign_id')  # فلتر بإعلان معين
        source = request.args.get('source')
        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')
        # `@paginated()` بيقرا `page` و(`per_page` أو `limit`) ويحطهم
        # على الطلب. القراءة اليدوية اللي كانت هنا اتشالت عشان الحل
        # يبقى واحد في كل المسارات — والسقف (٢٠٠) بيتفرض من مكان واحد.
        #
        # ⚠️ شكل الرد هنا **مش** `paginated_response`: الواجهة بتقرا
        # `data.leads` و`data.total`، وتغييرها لـ`items` بيكسر جدول
        # الليدز. التوحيد هنا في **قراءة** المعاملات مش في الرد.
        page, per_page = request.page, request.per_page

        # تحقق من الدور — الأدمن والمانيجر يشوفوا كل الليدز
        emp = db.table('employees').select('role').eq('id', request.user_id).single().execute()
        is_admin = emp.data and emp.data.get('role') in ('admin', 'manager', 'owner')

        # ⚠️ كان `*` — ٥٧ عمود لكل ليد × ٢٠ صف = ٢٨ كيلوبايت للصفحة.
        #
        # ٢٣ عمود منهم **مالهمش أي ذِكر** في `templates/`، `static/js/`،
        # ولا تطبيق الموبايل (`apps/mobile/`): `utm` الداخلية،
        # `lock_expires`/`locked_at`/`locked_by` (آلية القفل شغّالة على
        # السيرفر)، `phone_clean` (البحث بيستخدمه في الاستعلام مش في
        # الرد)، `hot_score`، `snooze_until`، `followup_*`... إلخ.
        #
        # كانوا بيتنقلوا على الشبكة ويتحلّلوا في المتصفح من غير ما حد
        # يقراهم. القايمة تحت مشتقّة من بحث فعلي عن كل اسم عمود في كل
        # الملفات اللي بتستهلك المسار ده — مش من تخمين.
        #
        # ⚠️ لو ضفت عمود جديد والواجهة محتاجاه، لازم يتضاف هنا كمان،
        # وإلا هيوصل `undefined` من غير أي خطأ.
        query = db.table('leads').select(
            'id, name, phone, email, status, quality, source, source_detail, '
            'assigned_to, assigned_at, released_at, project_id, offplan_project_id, '
            'ad_campaign_id, facebook_form_id, budget, bedrooms, property_type, '
            'developer, preferred_location, nationality, language, notes, '
            # ⚠️ `pinned_note` **مش عمود** في الجدول — بيتحط على كل صف
            # بعد الاستعلام من `lead_notes` (شوف الحلقة تحت). حطّه هنا
            # بيرمي 42703 ويوقّع المسار كله.
            # ⚠️ `created_by` لازم يبقى هنا: الواجهة بتعرض «أضافه: فلان»
            # في صفحة الليد، ومن غيره بيوصلها `undefined` من غير أي خطأ.
            'ai_summary, lead_score, contact_count, is_active, created_by, '
            # ⚠️ `followup_deadline` لازم يبقى هنا: الجدول والكروت
            # بيعرضوا «فاضل كام» على كل ليد عشان الموظف يشوف اللي
            # قرب يتسحب منه من غير ما يفتحه. من غير العمود ده الشارة
            # بتختفي في صمت (بيوصلها `undefined` من غير أي خطأ) —
            # وده بالظبط اللي كان حاصل قبل ما الميزة تتوصّل بالواجهة.
            'followup_deadline, '
            'created_at, updated_at, new_lead_received_at, utm_source, utm_medium, utm_campaign, '
            'projects(name, slug)', count='exact'
        ).eq('is_active', True)

        if not is_admin:
            query = query.eq('assigned_to', request.user_id)
        elif assigned_to:
            query = query.eq('assigned_to', assigned_to)

        # الفرق الخاصة: ليدز أعضائها مش موجودة لأي حد غير المالك.
        # ⚠️ `or` مع `is.null` مش `not.in` لوحده: `NOT IN` بيرمي
        # الليدز اللي مش متعيّنة (NULL) — يعني المخزن كله كان هيختفي.
        if is_admin:
            hidden = hidden_lead_owner_ids(request.user_id)
            if hidden:
                query = query.or_('assigned_to.is.null,assigned_to.not.in.({})'.format(
                    ','.join(map(pgrst_lit, sorted(hidden)))))

        if status:
            query = query.eq('status', status)
        # ── التبويبات: نشط / صفقة / مخزن ──
        group = request.args.get('group')
        import core
        import lead_batches
        if group == 'new_inbound':
            query = query.not_.is_('new_lead_received_at', 'null')
        elif group == 'backlog':
            query = query.is_('new_lead_received_at', 'null')
        if group in ('batch', 'batch_followups') and lead_batches.enabled(core.get_tenant()):
            ids = lead_batches.queue_ids(core.get_tenant(), request.user_id, assigned_to, followups=group == 'batch_followups')
            query = query.in_('work_batch_id', ids or ['00000000-0000-0000-0000-000000000000'])
            if group == 'batch_followups':
                query = query.not_.in_('status', ['closed_won', 'closed_lost', 'rejected'])
        if group == 'active':
            query = query.not_.in_('status', ['closed_won', 'closed_lost', 'rejected'])
        elif group == 'deal':
            query = query.eq('status', 'closed_won')
        elif group == 'pool' and is_admin:
            query = query.is_('assigned_to', 'null')

        # ── الأدمن يشوف المسحوب بس ──
        #
        # الليدز اللي لسه في الأرشيف (٨,٩٣٣ من ٩,٦٣٣) كانت بتغرق القايمة
        # وتخلّي شغل الفريق الفعلي مش باين. هي **مش بتتشال** — مكانها
        # تبويب «المخزن» وصفحة أرشيف الليدز، والعدد ظاهر هناك.
        #
        # ⚠️ البحث مستثنى بالكامل. العميل اللي بيتصل ورقمه في الأرشيف
        # لازم يتلاقى، لأن `leads.phone_clean` **مالهوش قيد UNIQUE**
        # و`create_lead` مافيهوش فحص تكرار — فبحث بيقول «مفيش» معناه
        # إن اللي بيدوّر هيضيف الرقم تاني ويبقى في نسختين لنفس العميل،
        # كل واحدة عند مندوب.
        #
        # والموظف مالوش دعوة بالفرع ده أصلاً — هو شايف بتوعه بس من فوق.
        #
        # ⚠️ `if` مستقل مش `elif`: لو اتحط في السلسلة اللي فوق، تبويبات
        # «نشط» و«صفقات» هتفضل بتعرض غير المسحوب — والتبويبين دول
        # أكتر حاجة بتتفتح.
        if (is_admin and group not in ('pool', 'new_inbound')
                and not (search or request.args.get('phone') or request.args.get('name'))):
            query = query.not_.is_('assigned_to', 'null')
        if quality:
            query = query.eq('quality', quality)
        if project_id:
            query = query.eq('project_id', project_id)
        if ad_campaign_id:
            query = query.eq('ad_campaign_id', ad_campaign_id)
        if source:
            query = query.eq('source', source)
        # ── الفلاتر الإضافية ──
        nationality = request.args.get('nationality')
        if nationality:
            query = query.eq('nationality', nationality)
        property_type = request.args.get('property_type')
        if property_type:
            query = query.eq('property_type', property_type)
        community = request.args.get('community')
        if community:
            query = query.ilike('preferred_location', f'%{community}%')
        rooms = request.args.get('rooms')
        if rooms:
            query = query.eq('bedrooms', rooms)
        phone_f = request.args.get('phone')
        if phone_f:
            query = query.ilike('phone_clean', f"%{re.sub(chr(92)+'D', '', phone_f)}%")
        name_f = request.args.get('name')
        if name_f:
            query = query.ilike('name', f'%{name_f}%')
        meta_form = request.args.get('meta_form')
        if meta_form:
            query = query.eq('facebook_form_id', meta_form)
        budget_min = request.args.get('budget_min')
        if budget_min:
            with contextlib.suppress(TypeError, ValueError):
                query = query.gte('budget', float(budget_min))
        budget_max = request.args.get('budget_max')
        if budget_max:
            with contextlib.suppress(TypeError, ValueError):
                query = query.lte('budget', float(budget_max))
        developer = request.args.get('developer')
        if developer:
            query = query.eq('developer', developer)
        offplan_project_id = request.args.get('offplan_project_id')
        if offplan_project_id:
            query = query.eq('offplan_project_id', offplan_project_id)
        if date_from:
            query = query.gte('created_at', date_from)
        if date_to:
            query = query.lte('created_at', date_to + 'T23:59:59')
        if search:
            # بحث في الاسم + التليفون + الإيميل + الملخص + المشروع + الحملة + الموظف
            or_parts = [or_ilike(
                ('name', 'phone', 'email', 'ai_summary'), search)]
            # بحث بالمطوّر (developer) واسم الحملة (campaign)
            try:
                proj_res = db.table('projects').select('id').ilike('name', f'%{search}%').execute()
                proj_ids = [p['id'] for p in (proj_res.data or [])]
                if proj_ids:
                    # الـids جاية من القاعدة (UUID) مش من المستخدم، بس
                    # بنغلّفها برضه: القاعدة إن **مفيش** قيمة تتشابك خام
                    # في تعبير `or=`. الاستثناءات هي اللي بتنسى.
                    or_parts.append(
                        f"project_id.in.({','.join(map(pgrst_lit, proj_ids))})")
            except Exception:
                logger.debug('عطل مكتوم في app.py:755', exc_info=True)
            try:
                camp_res = db.table('ad_campaigns').select('id').ilike('name', f'%{search}%').execute()
                camp_ids = [c['id'] for c in (camp_res.data or [])]
                if camp_ids:
                    or_parts.append(
                        f"ad_campaign_id.in.({','.join(map(pgrst_lit, camp_ids))})")
            except Exception:
                logger.debug('عطل مكتوم في app.py:762', exc_info=True)
            try:
                emp_res = db.table('employees').select('id').ilike('full_name', f'%{search}%').execute()
                emp_ids = [e['id'] for e in (emp_res.data or [])]
                if emp_ids:
                    or_parts.append(
                        f"assigned_to.in.({','.join(map(pgrst_lit, emp_ids))})")
            except Exception:
                logger.debug('عطل مكتوم في app.py:769', exc_info=True)
            query = query.or_(",".join(or_parts))

        # ── الترتيب: الجديد فوق ──
        #
        # للأدمن: الأحدث إنشاءً.
        #
        # للموظف: الأحدث **وصولاً ليه**. الفرق بيبان لما الأدمن يحوّل
        # له ليد قديم — بترتيب `created_at` لوحده بيروح مدفون في آخر
        # الصفحات والموظف مايعرفش إنه استلمه أصلاً.
        #
        # ⚠️ **مافيش `nullslast` هنا، وده مقصود.** `postgrest-py` بتاعت
        # النسخة دي بتعرف تخرّج `.nullsfirst` بس، و`DESC` في بوستجرس
        # افتراضيه NULLS FIRST — يعني ليد `assigned_at` بتاعه فاضي كان
        # هيطلع **فوق** اللي وصل الموظف حالاً. (اتقاس على الإنتاج
        # بـ`inspect.getsource`، مش تخمين.)
        #
        # الضمانة إن الحالة دي مالهاش وجود: تريجر
        # `trg_stamp_lead_assigned_at` في القاعدة بيختم كل ليد متعيّن.
        # شوف migrations/lead_assigned_at_always_set.sql.
        # ⚠️ **الترتيب بقى قابل للتغيير — وده مش رفاهية.**
        #
        # الجدول فيه عمودين تاريخ: «التاريخ» (`created_at`) و«تاريخ
        # التوزيع» (`assigned_at`). والقايمة كانت مرتّبة بالأول
        # **دايمًا**، فعمود التوزيع بيبان مبعثر.
        #
        # وده مش عطل — ده نتيجة حتمية: مستحيل عمودين مختلفين يبقوا
        # مرتّبين في نفس القايمة مرة واحدة. الحل إن المستخدم يختار
        # يرتّب بأنهي عمود، مش إننا نخمّن له.
        #
        # وبيبان أوضح بعد أي توزيع جماعي: ٢٢ سبتمبر اتنقل ١٥٥ ليد
        # مرة واحدة، فبقى ليهم كلهم نفس توقيت التوزيع بالظبط وسط
        # قايمة مرتّبة بتاريخ الإنشاء.
        #
        # ⚠️ القايمة البيضا مقفولة عن قصد: اسم العمود بيروح لجملة
        # الاستعلام، فأي قيمة جاية من المستخدم لازم تتفحص الأول.
        _SORTABLE = ('created_at', 'assigned_at', 'lead_score', 'updated_at')
        _sort = request.args.get('sort') or ''
        _desc = (request.args.get('dir') or 'desc').lower() != 'asc'

        if group == 'new_inbound' and not _sort:
            query = query.order('new_lead_received_at', desc=True).order('id')
        elif _sort in _SORTABLE:
            query = query.order(_sort, desc=_desc)
            # مرساة ثابتة: من غيرها الصفوف المتساوية بيتنقل ترتيبها
            # بين صفحة وصفحة.
            if _sort != 'created_at':
                query = query.order('created_at', desc=True)
        elif is_admin:
            query = query.order('created_at', desc=True)
        else:
            query = query.order('assigned_at', desc=True)
            query = query.order('created_at', desc=True)
        query = query.range(*request.page_range)

        result = query.execute()
        try:
            _lead_ids = [l['id'] for l in (result.data or []) if l.get('id')]
            if _lead_ids:
                _pn = db.table('lead_notes').select('lead_id, note_text, created_at').eq('is_pinned', True).in_('lead_id', _lead_ids).order('created_at', desc=True).execute()
                _pmap = {}
                for _n in (_pn.data or []):
                    _lid = _n.get('lead_id')
                    if _lid and _lid not in _pmap:
                        _pmap[_lid] = _n.get('note_text')
                for _l in result.data:
                    _l['pinned_note'] = _pmap.get(_l.get('id'))
        except Exception:
            logger.debug('عطل مكتوم في app.py:788', exc_info=True)
        # ⚠️ الإخفاء في السيرفر مش في الواجهة: اللي مابيوصلش
        # المتصفح مايتسرّبش. الكشف بيبقى ليد بليد من
        # `/api/leads/<id>/contact` وبيتسجّل.
        if contact_privacy.masking_enabled() and not is_accounts_owner(request.user_id):
            contact_privacy.mask_rows(result.data)
        return success_response({
            'leads': result.data,
            'total': getattr(result, 'count', None),
            'page': page,
            'per_page': per_page,
            'is_admin_view': is_admin,
        })
    except Exception as e:
        return error_response(f"Lead Retrieval Error: {str(e)}", 500)


def _partner_can_access_lead(lead_id, user_id, owner_id):
    """هل الليد متشارك مع user_id عبر شراكة نشطة مع صاحب الليد؟"""
    try:
        if not owner_id or owner_id == user_id:
            return False
        res = db.table('partnerships').select('id, share_all, requester_id, partner_id').eq('status', 'active').execute()
        p = None
        for row in (res.data or []):
            ids = {row.get('requester_id'), row.get('partner_id')}
            if user_id in ids and owner_id in ids:
                p = row
                break
        if not p:
            return False
        if p.get('share_all'):
            return True
        sh = db.table('shared_leads').select('id').eq('partnership_id', p['id']).eq('lead_id', lead_id).execute()
        return bool(sh.data)
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (app.py:819)', exc_info=True)
        return False


def lead_guard(lead_id):
    """
    بيرجّع None لو المستخدم مسموح له بالليد، أو رد خطأ جاهز لو لأ.

    الاستخدام في أول المسار:
        blocked = lead_guard(lead_id)
        if blocked:
            return blocked

    مسموح لـ: الأدمن والمانيجر (كل الليدز) · صاحب الليد · الشريك
    بشراكة نشطة. الباقي 403.

    بيفشل **مغلق**: أي خطأ في القراءة = ممنوع، مش مسموح. الليد
    فيه بيانات عميل (تليفون وميزانية) فالفشل المفتوح هنا يساوي
    تسريب.
    """
    if _my_role() in ('admin', 'manager', 'owner'):
        return None
    try:
        owner = db.table('leads').select('assigned_to').eq(
            'id', lead_id).single().execute()
    except Exception:
        return error_response('الليد غير موجود', 404)
    if not owner.data:
        return error_response('الليد غير موجود', 404)

    owner_id = owner.data.get('assigned_to')
    if owner_id and owner_id == request.user_id:
        return None
    if _partner_can_access_lead(lead_id, request.user_id, owner_id):
        return None
    return error_response('الليد ده مش متاح ليك — اطلب من الأدمن يعيّنه لك', 403)


@bp.route('/api/leads/<lead_id>', methods=['GET'])
@require_auth
def get_lead(lead_id):
    """تفاصيل ليد واحد مع تاريخ التواصل"""
    blocked = lead_guard(lead_id)
    if blocked:
        return blocked
    try:
        lead = db.table('leads').select(
            '*, projects(name, slug)'
        ).eq('id', lead_id).single().execute()
    except Exception:
        try:
            lead = db.table('leads').select('*').eq('id', lead_id).single().execute()
        except Exception:
            return error_response('الليد غير موجود', 404)

    actions_data, messages_data = [], []
    try:
        actions = db.table('actions_log').select('*').eq(
            'lead_id', lead_id
        ).order('created_at', desc=True).limit(20).execute()
        actions_data = actions.data or []
    except Exception:
        logger.debug('عطل مكتوم في app.py:893', exc_info=True)
    try:
        messages = db.table('whatsapp_messages').select('*').eq(
            'lead_id', lead_id
        ).order('created_at', desc=True).limit(50).execute()
        messages_data = messages.data or []
    except Exception:
        logger.debug('عطل مكتوم في app.py:900', exc_info=True)

    # ── الملاحظات (lead_notes) عشان تظهر في التايملاين ──
    notes_data = []
    with quiet():
        nt = db.table('lead_notes').select(
            '*, employees(full_name, avatar_url)'
        ).eq('lead_id', lead_id).order('is_pinned', desc=True).order(
            'created_at', desc=True
        ).execute()
        notes_data = nt.data or []

    # ── الموظفين اللي العميل اتحوّل لهم أو كلّموه ──
    ld = lead.data or {}
    phone_key = ld.get('phone_clean') or ld.get('phone')
    handoffs_data = []
    with quiet():
        if phone_key:
            ho = db.table('lead_handoffs').select(
                'employee_id, status, created_at'
            ).eq('customer_phone', phone_key).order('created_at', desc=True).execute()
            handoffs_data = ho.data or []

    emp_ids = set()
    for h in handoffs_data:
        if h.get('employee_id'):
            emp_ids.add(h['employee_id'])
    for a in actions_data:
        if a.get('employee_id'):
            emp_ids.add(a['employee_id'])
    if ld.get('assigned_to'):
        emp_ids.add(ld['assigned_to'])

    emp_map = {}
    with quiet():
        if emp_ids:
            er = db.table('employees').select('id, full_name, role, whatsapp').in_(
                'id', list(emp_ids)).execute()
            for e in (er.data or []):
                emp_map[e['id']] = e

    handlers, seen = [], set()
    for h in handoffs_data:
        eid = h.get('employee_id')
        if not eid or eid in seen:
            continue
        seen.add(eid)
        e = emp_map.get(eid, {})
        handlers.append({
            'id': eid, 'name': e.get('full_name') or '—', 'role': e.get('role'),
            'whatsapp': e.get('whatsapp'), 'status': h.get('status'),
            'at': h.get('created_at'), 'via': 'تحويل',
        })
    aid = ld.get('assigned_to')
    if aid and aid not in seen:
        seen.add(aid)
        e = emp_map.get(aid, {})
        handlers.append({
            'id': aid, 'name': e.get('full_name') or '—', 'role': e.get('role'),
            'whatsapp': e.get('whatsapp'), 'status': 'assigned', 'at': None, 'via': 'مسند',
        })
    for a in actions_data:
        eid = a.get('employee_id')
        if eid and eid not in seen:
            seen.add(eid)
            e = emp_map.get(eid, {})
            handlers.append({
                'id': eid, 'name': e.get('full_name') or '—', 'role': e.get('role'),
                'whatsapp': e.get('whatsapp'), 'status': None,
                'at': a.get('created_at'), 'via': 'تواصل',
            })

    assigned_name = emp_map.get(aid, {}).get('full_name') if aid else None

    # ── مين فتح العميل ده وإمتى ──
    # بيتقرا **قبل** ما نسجّل فتحة اللي بيفتح دلوقتي، عشان مايشوفش
    # نفسه في القايمة كل مرة يفتح.
    views = _lead_views(lead_id)
    _record_lead_view(lead_id)

    if contact_privacy.masking_enabled() and not is_accounts_owner(request.user_id):
        contact_privacy.mask_row(lead.data)

    return jsonify({
        'lead': lead.data,
        'actions': actions_data,
        'messages': messages_data,
        'notes': notes_data,
        'handlers': handlers,
        'assigned_name': assigned_name,
        'views': views,
    })


def _record_lead_view(lead_id):
    """
    يسجّل إن المستخدم الحالي فتح الليد.

    **بيدمج الفتحات المتقاربة** (٣٠ دقيقة): الموظف بيفتح ويقفل
    ويرجع وهو بيشتغل على نفس العميل. من غير الدمج، جلسة شغل
    واحدة بتبان ١٢ فتحة والسجل يبقى ضوضاء.
    """
    uid = getattr(request, 'user_id', None)
    if not uid:
        return
    try:
        cutoff = (datetime.utcnow() - timedelta(minutes=_VIEW_DEDUPE_MIN)).isoformat()
        recent = db.table('lead_views').select('id, view_count').eq(
            'lead_id', lead_id).eq('employee_id', uid).gte(
            'viewed_at', cutoff).order('viewed_at', desc=True).limit(1).execute().data or []
        if recent:
            db.table('lead_views').update({
                'viewed_at': datetime.utcnow().isoformat(),
                'view_count': (recent[0].get('view_count') or 1) + 1,
            }).eq('id', recent[0]['id']).execute()
        else:
            db.table('lead_views').insert({
                'lead_id': lead_id, 'employee_id': uid,
                'viewed_at': datetime.utcnow().isoformat(), 'view_count': 1,
            }).execute()
    except Exception as e:
        # ⚠️ فشل التسجيل **ممنوع** يمنع الموظف من فتح العميل. ده
        # سجل مساعد، مش شرط للشغل. بس بيتكتب في اللوج — عشان
        # «السجل فاضي» يبقى سؤال ليه إجابة.
        logger.warning('تعذّر تسجيل فتح الليد %s: %s', lead_id, e)


def _lead_views(lead_id, limit=20):
    """مين فتح الليد ده وإمتى — الأحدث الأول."""
    try:
        rows = db.table('lead_views').select(
            'employee_id, viewed_at, view_count'
        ).eq('lead_id', lead_id).order('viewed_at', desc=True).limit(limit).execute().data or []
    except Exception as e:
        logger.warning('تعذّر قراءة فتحات الليد %s: %s', lead_id, e)
        return []
    if not rows:
        return []
    names = {}
    with quiet('قراءة أسماء اللي فتحوا الليد'):
        ids = list({r['employee_id'] for r in rows if r.get('employee_id')})
        if ids:
            emps = db.table('employees').select('id, full_name').in_(
                'id', ids).execute().data or []
            names = {e['id']: e.get('full_name') for e in emps}
    return [{
        'employee_id': r.get('employee_id'),
        'name': names.get(r.get('employee_id')) or '—',
        'at': r.get('viewed_at'),
        'times': r.get('view_count') or 1,
    } for r in rows]


@bp.route('/api/leads/<lead_id>/status', methods=['PATCH'])
@require_auth
def update_lead_status(lead_id):
    """
    تحديث حالة الليد عن طريق RPC اللي بيعمل:
    - التحقق من صحة التحويل (state machine)
    - تسجيل التاريخ في lead_status_history
    """
    try:
        data = request.json or {}
        new_status = data.get('status')
        reason = data.get('reason')

        valid_statuses = {'new', 'contacted', 'interested', 'meeting_set',
                          'negotiation', 'closed_won', 'closed_lost', 'rejected', 'no_answer', 'hot'}
        if new_status not in valid_statuses:
            return error_response('Invalid lead status provided')

        # ⚠️ **الفرق الوحيد بين التيلي سيلز والمندوب** — وهو هنا.
        #
        # التيلي سيلز بيرث كل صلاحيات المندوب (ROLE_ALIASES)، عشان
        # مانعدّلش ٥١ فحص. الاستثناء الوحيد هو قفل الصفقة: شغله
        # إنه يكلّم ويحجز ميتنج ويحوّل، والقفل شغل المندوب الميداني.
        #
        # المنع عند **نقطة القفل نفسها** مش عند بوابة الشاشة: أي
        # طريق تاني يوصل لـclosed_won بيعدّي من هنا برضه.
        if new_status == 'closed_won' and _my_role() == 'telesales':
            return error_response(
                'التيلي سيلز مايقفلش صفقات — حوّل الليد لمندوب مبيعات', 403)

        # تحقق إن الليد مخصص للموظف
        owner = db.table('leads').select('assigned_to, status').eq(
            'id', lead_id
        ).single().execute()
        if not owner.data:
            return error_response('Lead not found', 404)
        if owner.data['assigned_to'] != request.user_id:
            # الأدمن والمانيجر يقدروا يغيروا حالة أي ليد — الموظف بس المقيّد بليداته
            try:
                emp = db.table('employees').select('role').eq(
                    'id', request.user_id).single().execute()
                role = (emp.data or {}).get('role')
            except Exception:
                role = None
            if role not in ('admin', 'manager', 'owner') and not _partner_can_access_lead(lead_id, request.user_id, owner.data.get('assigned_to')):
                return error_response('الليد ده مش متعيّن ليك — اطلب من الأدمن يعيّنه لك الأول', 403)

        # لو الحالة زي ما هي — مفيش حاجة تتعمل (بدل ما الـ RPC يرفضها بـ invalid_transition)
        if owner.data.get('status') == new_status:
            return success_response({'status': new_status, 'unchanged': True},
                                    'الحالة محفوظة بالفعل — مفيش تغيير')

        result = db.rpc('change_lead_status', {
            'p_lead_id':     lead_id,
            'p_employee_id': request.user_id,
            'p_new_status':  new_status,
            'p_reason':      reason,
        }).execute()

        payload = result.data or {}
        if payload.get('error'):
            # رسالة عربية مفهومة بدل JSON خام
            _ar = {'new': 'جديد', 'contacted': 'اتواصل', 'interested': 'مهتم',
                   'meeting_set': 'ميتنج', 'negotiation': 'تفاوض',
                   'closed_won': 'فاز', 'closed_lost': 'خسارة', 'rejected': 'رافض التواصل'}
            if payload.get('error') == 'invalid_transition':
                msg = 'لا يمكن تحويل الحالة من "{}" إلى "{}"'.format(
                    _ar.get(payload.get('from'), payload.get('from')),
                    _ar.get(payload.get('to'), payload.get('to')))
                return error_response(msg, 400)
            return error_response(str(payload.get('error')), 400)

        # سجل الأكشن في actions_log عشان الـ quests والإحصائيات
        db.table('actions_log').insert({
            'employee_id': request.user_id,
            'lead_id':     lead_id,
            'action':      'status_changed',
            'xp_earned':   0,
            'coins_earned': 0,
            'details':     payload,
            'ref_type':    'lead_status',
        }).execute()

        # Trigger ML scoring in background thread
        threading.Thread(target=score_lead_ml, args=(lead_id,), daemon=True).start()

        _public_feed(request.user_id, 'status_changed', 'غيّر حالة ليد', '🔄', lead_id)
        return success_response(payload, 'Lead status updated successfully')
    except Exception as e:
        return error_response(f"Lead Update Error: {str(e)}", 500)


def _public_feed(employee_id, event_type, title, icon='📌', lead_id=None):
    """كتابة حركة في نشاط الأدمن اللحظي."""
    try:
        _emp = db.table('employees').select('full_name').eq('id', employee_id).single().execute()
        _nm = (_emp.data or {}).get('full_name') or 'موظف'
        db.table('activity_feed').insert({
            'employee_id': employee_id, 'event_type': event_type,
            'title': f'{icon} {_nm}: {title}', 'message': '', 'icon': icon,
            'is_public': True, 'metadata': {'lead_id': lead_id} if lead_id else {},
        }).execute()
    except Exception:
        logger.debug('عطل مكتوم في app.py:1075', exc_info=True)


def notify_lead_assigned(employee_id, lead_name=None, lead_phone=None, lead_id=None):
    """🔔 إشعار للموظف لما يتعين له ليد: صف في activity_feed (بيوصل لحظياً
    عبر Realtime + جرس التطبيق) + Web Push حقيقي بيرن حتى والتطبيق مقفول."""
    if not employee_id:
        return
    label = lead_name or lead_phone or 'ليد جديد'
    with quiet():
        db.table('activity_feed').insert({
            'employee_id': employee_id,
            'event_type':  'lead_assigned',
            'title':       f'📋 ليد جديد اتعين ليك: {label}',
            'message':     lead_phone or '',
            'icon':        '📋',
            'is_public':   False,
            'metadata':    {'lead_id': lead_id},
        }).execute()
    with quiet():
        send_push_to_employee(employee_id, '📋 ليد جديد', f'اتعين ليك: {label}',
                              '/admin#lead-' + str(lead_id) if lead_id else '/notifications')


@bp.route('/api/leads/<lead_id>/followup', methods=['PATCH'])
@require_auth
def set_lead_followup(lead_id):
    """⏰ مؤقّت المتابعة: الموظف يحدد عدد أيام — لو خلصت من غير أي أكشن على
    الليد، بيتسحب تلقائياً ويتعين لموظف تاني (عن طريق followup-sweep)."""
    try:
        body = request.get_json() or {}
        days = body.get('days')

        lead = db.table('leads').select('assigned_to').eq('id', lead_id).single().execute()
        if not lead.data:
            return error_response('الليد غير موجود', 404)
        if lead.data['assigned_to'] != request.user_id:
            try:
                emp = db.table('employees').select('role').eq(
                    'id', request.user_id).single().execute()
                role = (emp.data or {}).get('role')
            except Exception:
                role = None
            if role not in ('admin', 'manager', 'owner'):
                return error_response('الليد ده مش متعيّن ليك', 403)

        if not days:
            # إلغاء المؤقّت
            db.table('leads').update({
                'followup_deadline': None, 'followup_set_at': None,
            }).eq('id', lead_id).execute()
            return success_response({'cancelled': True}, 'تم إلغاء المؤقّت')

        days = int(days)
        if days < 1 or days > 60:
            return error_response('المدة لازم تكون من يوم لـ 60 يوم', 400)
        deadline = (datetime.utcnow() + timedelta(days=days)).isoformat()
        db.table('leads').update({
            'followup_deadline': deadline,
            'followup_set_at': datetime.utcnow().isoformat(),
        }).eq('id', lead_id).execute()
        return success_response({'followup_deadline': deadline, 'days': days},
                                'تم ضبط مؤقّت المتابعة ⏰')
    except Exception as e:
        return error_response(f'Followup Error: {str(e)}', 500)


@bp.route('/api/leads/followup-sweep', methods=['POST'])
def followup_sweep():
    """يلف على الليدز اللي مؤقّتها خلص: لو فيه أكشن خلال المدة بيلغي المؤقّت بس،
    ولو مفيش — بيسحب الليد ويعيّنه لأقل موظف نشط تحميلاً.
    السبب بيتسجل في admin_audit_log بس (مش بيظهر في صفحة الموظف الجديد).
    محمي بـ CRON_SECRET أو دور admin."""
    secret = os.getenv('CRON_SECRET', '')
    authorized = bool(secret) and request.headers.get('X-Cron-Secret', '') == secret
    if not authorized:
        try:
            from core import request_token
            auth = request_token()
            user = supabase.auth.get_user(auth)
            emp = db.table('employees').select('role').eq('id', user.user.id).single().execute()
            authorized = (emp.data or {}).get('role') in ('admin', 'owner')
        except Exception:
            authorized = False
    if not authorized:
        return error_response('forbidden', 403)

    # ⚠️ ده أكتر مسار بيسحب ليدز من تحت إيد الموظف. في وضع المراقبة
    # بنلغي المؤقّتات المنتهية بس ومابنسحبش حاجة — الوكيل بيتفرّج.
    observing = agent_is_observing()

    try:
        now_iso = datetime.utcnow().isoformat()
        expired = db.table('leads').select(
            'id, name, assigned_to, followup_set_at, followup_deadline'
        # ⚠️ `.neq('assigned_to', None)` كان بيتحوّل لسترنج `"None"` في
        # الكويري، وPostgREST بيرفض مقارنة uuid بكلمة → 400 → 500 كل ساعة.
        ).lt('followup_deadline', now_iso).not_.is_(
            'assigned_to', 'null').limit(200).execute()

        reassigned, cleared = [], 0
        agents_res = db.table('employees').select('id, full_name').eq(
            'role', 'sales_agent').eq('is_active', True).execute()
        agents = agents_res.data or []

        # ⚠️ **حِمل المناديب بيتحسب مرة واحدة، مش جوّه اللوب.**
        #
        # كان الاستعلام ده جوّه اللوب — يعني لكل ليد منتهي مؤقّته
        # بنسحب **كل** الليدز المفتوحة للفريق كله من الداتابيز.
        # ٢٠٠ ليد × ١٠ آلاف صف = مليونين صف في طلب واحد، وكلهم
        # بيرجّعوا نفس النتيجة تقريباً.
        #
        # بنعدّ مرة واحدة، وبنزوّد العدّاد محلياً بعد كل تعيين —
        # فالتوزيع بيفضل متوازن زي ما كان من غير أي استعلام إضافي.
        load = {}
        try:
            all_open = db.table('leads').select('assigned_to').in_(
                'assigned_to', [a['id'] for a in agents]).not_.in_(
                'status', ['closed_won', 'closed_lost']).execute()
            for r in (all_open.data or []):
                load[r['assigned_to']] = load.get(r['assigned_to'], 0) + 1
        except Exception:
            # الحِمل مش معروف → الترتيب بيبقى بترتيب الجدول. التعيين
            # لسه بيتم؛ اللي بيضيع هو التوازن بس.
            logger.warning('followup-sweep: تعذّر حساب حِمل المناديب', exc_info=True)

        for ld in (expired.data or []):
            old_emp = ld['assigned_to']
            # هل فيه أي أكشن من الموظف على الليد بعد ما المؤقّت اتضبط؟
            acted = False
            try:
                acts = db.table('actions_log').select('id').eq(
                    'lead_id', ld['id']).eq('employee_id', old_emp).gt(
                    'created_at', ld.get('followup_set_at') or '1970-01-01'
                ).limit(1).execute()
                acted = bool(acts.data)
            except Exception:
                acted = True  # في الشك، ما نسحبش

            if acted or observing:
                db.table('leads').update({
                    'followup_deadline': None, 'followup_set_at': None,
                }).eq('id', ld['id']).execute()
                cleared += 1
                continue

            # اختار موظف تاني (أقل واحد عنده ليدز مفتوحة)
            candidates = [a for a in agents if a['id'] != old_emp]
            if not candidates:
                continue
            new_agent = min(candidates, key=lambda a: load.get(a['id'], 0))
            # العدّاد بيتحدّث محلياً عشان الليد اللي بعده مايروحش لنفس
            # الواحد. من غير السطر ده كل الـ٢٠٠ ليد كانوا هيروحوا
            # لأقل مندوب واحد.
            load[new_agent['id']] = load.get(new_agent['id'], 0) + 1

            db.table('leads').update({
                'assigned_to': new_agent['id'],
                'followup_deadline': None, 'followup_set_at': None,
            }).eq('id', ld['id']).execute()

            # 🔔 إشعار محايد للموظف الجديد (من غير أي إشارة إنه كان مع حد قبله)
            notify_lead_assigned(new_agent['id'], ld.get('name'), None, ld['id'])

            # السبب يتسجل للأدمن بس — مفيش أي أثر في صفحة الموظف الجديد
            old_name = next((a['full_name'] for a in agents if a['id'] == old_emp), None)
            if not old_name:
                try:
                    oe = db.table('employees').select('full_name').eq('id', old_emp).single().execute()
                    old_name = (oe.data or {}).get('full_name') or '—'
                except Exception:
                    old_name = '—'
            with quiet():
                db.table('admin_audit_log').insert({
                    'admin_id': None,
                    'action': 'lead_auto_reassigned',
                    'target_type': 'lead',
                    'target_id': ld['id'],
                    'details': {
                        'lead_name': ld.get('name'),
                        'from': old_name, 'from_id': old_emp,
                        'to': new_agent['full_name'], 'to_id': new_agent['id'],
                        'reason': '⏰ انتهى مؤقّت المتابعة بدون أي أكشن من الموظف',
                    },
                }).execute()
            reassigned.append({'lead': ld.get('name'), 'from': old_name, 'to': new_agent['full_name']})

        if observing:
            return success_response(
                {'reassigned': [], 'timers_cleared': cleared, 'observing': True},
                f'⏸️ وضع المراقبة — مسحبناش أي ليد، ألغينا {cleared} مؤقّت بس')
        return success_response({'reassigned': reassigned, 'timers_cleared': cleared},
                                f'سحب {len(reassigned)} وليد، ألغى {cleared} مؤقّت (فيه أكشن)')
    except Exception as e:
        return error_response(f'Sweep Error: {str(e)}', 500)


@bp.route('/api/leads', methods=['POST'])
# ⚠️ `owner` مكتوب صراحةً حتى لو `ROLE_ALIASES` بيورّثه `admin`.
# الوراثة سهل تتغيّر، والنتيجة ساعتها بتبقى «الأونر مش عارف يضيف
# ليد» من غير أي رسالة تقول ليه. و`telesales` بيورث `sales_agent`.
@check_role(['admin', 'manager', 'sales_agent', 'owner'])
@audit_log('lead_create', target_type='lead')
def create_lead():
    """إنشاء ليد جديد يدوي (مع ربط بإعلان اختياري)"""
    try:
        body = request.get_json()
        phone = (body.get('phone') or '').strip()
        if not phone:
            return error_response('رقم التليفون مطلوب', 400)

        import re
        phone_clean = re.sub(r'\D', '', phone)

        row = {
            'phone': phone,
            'phone_clean': phone_clean,
            'name': body.get('name') or None,
            'email': body.get('email') or None,
            'project_id': body.get('project_id') or None,
            'assigned_to': ((body.get('assigned_to') or request.user_id) if (db.table('employees').select('role').eq('id', request.user_id).single().execute().data or {}).get('role') in ('admin', 'manager', 'owner') else request.user_id),
            'source': body.get('source') or 'manual',
            # ⚠️ `created_by` غير `assigned_to`. التاني بيتغيّر مع كل
            # تحويل — المندوب يضيف ليد، المدير يحوّله لزميله، وبعد
            # شهر محدش يعرف مين اللي جابه. ومع العمولات ده بيبقى
            # خلاف. الأول بيتكتب مرة واحدة ومابيتغيّرش.
            'created_by': request.user_id,
            # ⚠️ من غير السطر ده الليد الجديد بيوصل الموظف بـ`assigned_at`
            # فاضية، وترتيب قايمته (الأحدث وصولاً فوق) بيرجّعه لمكانه
            # حسب `created_at` بس. يعني المندوب يضيف ليد ومايلقهوش فوق.
            'assigned_at': datetime.utcnow().isoformat(),
            'quality': body.get('quality', 'unknown'),
            'ad_campaign_id': body.get('ad_campaign_id') or None,
            'developer': body.get('developer') or None,
            'offplan_project_id': body.get('offplan_project_id') or None,
            'utm_source': body.get('utm_source') or None,
            'utm_medium': body.get('utm_medium') or None,
            'utm_campaign': body.get('utm_campaign') or None,
            'developer': body.get('developer') or None,
        }
        if row['assigned_to'] != request.user_id:
            denied = deny_private_assign(request.user_id, row['assigned_to'])
            if denied:
                return denied
        # ⚠️ المسار ده كان بيعمل `insert` على طول من غير أي فحص —
        # و`manual` طلع طرف في كل حالة تكرار تقريباً في القاعدة.
        # الرقم الموجود دلوقتي بيتحدّث بدل ما يتكرر، و**مابيتسرقش**
        # من المندوب اللي شايله (`assigned_to` محمي في lead_upsert).
        new_lead, was_created = upsert_lead(db, row)
        if not new_lead:
            return error_response('تعذّر إنشاء الليد', 500)

        if was_created:
            if new_lead.get('assigned_to'):
                notify_lead_assigned(new_lead['assigned_to'], new_lead.get('name'),
                                     new_lead.get('phone'), new_lead.get('id'))
            # التقييم بيحتاج `id`. لو الإدخال رجع من غيره، الليد
            # اتعمل فعلاً — فمانفشّلش الطلب عشان خطوة إضافية.
            if new_lead.get('id'):
                threading.Thread(target=score_lead_ml, args=(new_lead['id'],),
                                 daemon=True).start()
            return success_response(new_lead, 'تم إنشاء الليد ✅', 201)

        # الرقم موجود — بنقول لمين عشان اللي بيضيف ميفضلش يحاول
        owner = ''
        if new_lead.get('assigned_to'):
            with contextlib.suppress(Exception):
                e = db.table('employees').select('full_name').eq(
                    'id', new_lead['assigned_to']).single().execute()
                if e.data:
                    owner = f" — عند {e.data.get('full_name')}"
        return success_response(new_lead, f'الرقم ده موجود عندنا خلاص{owner} ✅ حدّثنا الناقص', 200)
    except Exception as e:
        return error_response(f"Lead Create Error: {str(e)}", 500)


@bp.route('/api/leads/<lead_id>/contact', methods=['GET'])
@require_auth
@rate_limit('lead_contact_reveal', max_per_min=20)
def reveal_lead_contact(lead_id):
    """رقم وإيميل ليد **واحد** — للضغط على زرار مكالمة أو واتساب.

    ⚠️ ده الباب الوحيد اللي بيخرج منه رقم عميل لغير المالك بعد
    إخفاء القوايم. عشان كده:
      • ليد واحد في الطلب — مفيش تصدير بالجملة من هنا
      • بيعدّي على نفس فحص ملكية الليد بتاع باقي المسارات
      • كل كشف بيتسجّل في `admin_audit_log` باسم اللي فتحه
      • سقف ٢٠ في الدقيقة — الشغل الطبيعي تحته بكتير
    """
    blocked = lead_guard(lead_id)
    if blocked:
        return blocked
    try:
        row = db.table('leads').select('id, name, phone, email').eq(
            'id', lead_id).single().execute().data
    except Exception:
        row = None
    if not row:
        return error_response('الليد غير موجود', 404)

    with quiet('تسجيل كشف رقم عميل'):
        db.table('admin_audit_log').insert({
            'admin_id': request.user_id, 'action': 'lead_contact_revealed',
            'target_type': 'lead', 'target_id': lead_id,
            'details': {'name': row.get('name')},
        }).execute()

    return success_response({'phone': row.get('phone'), 'email': row.get('email')})


@bp.route('/api/leads/<lead_id>', methods=['PATCH'])
@require_auth
@audit_log('lead_update', target_type='lead')
def admin_update_lead(lead_id):
    """تحديث بيانات ليد (أدمن/مانيجر/إيجنت)."""
    blocked = lead_guard(lead_id)
    if blocked:
        return blocked
    try:
        body = request.get_json() or {}
        allowed = [
            'name', 'phone', 'email', 'source', 'status', 'assigned_to',
            'budget', 'preferred_location', 'property_type', 'notes', 'developer', 'utm_campaign', 'offplan_project_id'
        ]
        updates = {k: body[k] for k in allowed if k in body}
        if not updates:
            return error_response('لا توجد بيانات للتحديث', 400)

        # ── إعادة التعيين: للأدمن والمانيجر بس ──
        #
        # من غير الفحص ده الموظف يبعت {"assigned_to": "<id بتاعه>"} على
        # ليد شريكه وياخده — والعمولة والـXP معاه. التحويل بين الموظفين
        # ليه مسار خاص (/api/leads/<id>/transfer) فيه سجل وموافقة.
        #
        # ⚠️ **بس الفحص لازم يبقى على «هل اتغيّر فعلاً؟» مش على «هل
        # المفتاح موجود في الطلب؟».** الفرق ده كان بق حقيقي كلّف مندوب
        # أسبوعين:
        #
        #   فورم تعديل الليد بيبعت `assigned_to` **دايمًا**. والمندوب
        #   مالوش صلاحية على /api/admin/employees، فالقايمة بتفضل
        #   فاضية والقيمة بتخرج `null`. يعني كل مرة المندوب يعدّل
        #   **اسم** ليد، الطلب بيحمل `assigned_to: null` — والفحص
        #   القديم كان بيرد 403 «إعادة التعيين للأدمن أو المانيجر».
        #
        #   المندوب شايف إنه بيغيّر اسم، والرسالة بتكلّمه عن تعيين
        #   مالهوش أي علاقة بيه. اتبلّغت على إنها «رسالة غريبة بتقول
        #   للأدمن» — ومحدش ربطها بالتعديل.
        #
        # وكمان: `null` هنا معناها «شيل الليد من صاحبه». حتى لو الفحص
        # سمح، المندوب كان هيفقد الليد وهو بيصلّح حرف في الاسم.
        if 'assigned_to' in updates:
            _new_owner = updates.get('assigned_to')
            _cur_owner = None
            with quiet():
                _c = db.table('leads').select('assigned_to').eq('id', lead_id).single().execute()
                _cur_owner = (_c.data or {}).get('assigned_to')
            # قيمة فاضية أو نفس الموظف = مش إعادة تعيين. بنشيلها من
            # التحديث خالص بدل ما نرفض الطلب كله.
            if not _new_owner or _new_owner == _cur_owner:
                updates.pop('assigned_to', None)
            elif _my_role() not in ('admin', 'manager', 'owner'):
                return error_response(
                    'إعادة تعيين الليد للأدمن أو المانيجر — استخدم طلب التحويل', 403)
            else:
                denied = deny_private_assign(request.user_id, _new_owner)
                if denied:
                    return denied
            if not updates:
                return error_response('لا توجد بيانات للتحديث', 400)

        if 'phone' in updates and updates['phone']:
            import re
            updates['phone_clean'] = re.sub(r'\D', '', updates['phone'])

        # هل الموظف المسؤول بيتغير؟ (عشان نرنّ عليه بعد الحفظ)
        newly_assigned = None
        if updates.get('assigned_to'):
            with quiet():
                cur = db.table('leads').select('assigned_to').eq('id', lead_id).single().execute()
                if (cur.data or {}).get('assigned_to') != updates['assigned_to']:
                    newly_assigned = updates['assigned_to']

        result = db.table('leads').update(updates).eq('id', lead_id).execute()
        if not result.data:
            return error_response('الليد غير موجود', 404)

        # 🔔 رنّ على الموظف الجديد لو التعيين اتغير
        if newly_assigned:
            row = result.data[0]
            notify_lead_assigned(newly_assigned, row.get('name'), row.get('phone'), lead_id)

        # سجّل في تايم لاين الليد مين اللي عدّل وإيه اللي اتغيّر (يظهر في "السجل")
        try:
            editor = db.table('employees').select('full_name').eq(
                'id', request.user_id).single().execute()
            editor_name = (editor.data or {}).get('full_name') or 'موظف'
            _field_ar = {'name': 'الاسم', 'phone': 'الموبايل', 'email': 'الإيميل',
                         'source': 'المصدر', 'status': 'الحالة', 'assigned_to': 'الموظف المسؤول',
                         'budget': 'الميزانية', 'preferred_location': 'المنطقة',
                         'property_type': 'نوع العقار', 'notes': 'الملاحظات'}
            changed_ar = [_field_ar.get(k, k) for k in updates if k != 'phone_clean']
            db.table('actions_log').insert({
                'employee_id': request.user_id,
                'lead_id':     lead_id,
                'action':      'lead_updated',
                'xp_earned':   0,
                'coins_earned': 0,
                'details':     {'by': editor_name,
                                'fields': changed_ar,
                                'summary': '✏️ {} عدّل: {}'.format(editor_name, '، '.join(changed_ar))},
                'ref_type':    'lead_update',
            }).execute()
        except Exception:
            logger.debug('عطل مكتوم في app.py:1356', exc_info=True)

        # Trigger ML scoring in background thread
        threading.Thread(target=score_lead_ml, args=(lead_id,), daemon=True).start()

        return success_response(result.data[0], 'تم تحديث بيانات الليد ✅')
    except Exception as e:
        return error_response(f"Lead Update Error: {str(e)}", 500)


@bp.route('/api/leads/<lead_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('lead_delete', target_type='lead')
def admin_delete_lead(lead_id):
    """حذف ليد فردي وسجلاته المرتبطة."""
    try:
        # Delete related data first
        related = ['lead_status_history', 'whatsapp_messages', 'lead_notes', 'actions_log', 'activity_feed']
        for tbl in related:
            with quiet():
                db.table(tbl).delete().eq('lead_id', lead_id).execute()

        db.table('leads').delete().eq('id', lead_id).execute()
        return success_response(None, 'تم حذف الليد بنجاح')
    except Exception as e:
        return error_response(f"Lead Delete Error: {str(e)}", 500)


@bp.route('/api/leads/delete-multiple', methods=['POST'])
@rate_limit('leads_bulk_delete', max_per_min=10)
@check_role(['admin', 'manager'])
@audit_log('leads_bulk_delete', target_type='lead')
def admin_delete_multiple_leads():
    """حذف جماعي لليدز."""
    try:
        body = request.get_json() or {}
        lead_ids = body.get('ids', [])
        if not lead_ids:
            return error_response('يجب تحديد معرّفات للحذف', 400)
        hidden = hidden_lead_owner_ids(request.user_id)
        if hidden:
            own = db.table('leads').select('id, assigned_to').in_('id', lead_ids).execute().data or []
            if any(str(r.get('assigned_to') or '') in hidden for r in own):
                return error_response('الليدز مش موجودة', 404)

        # Delete related first
        related = ['lead_status_history', 'whatsapp_messages', 'lead_notes', 'actions_log', 'activity_feed']
        for tbl in related:
            with quiet():
                db.table(tbl).delete().in_('lead_id', lead_ids).execute()

        db.table('leads').delete().in_('id', lead_ids).execute()
        return success_response(None, f'تم حذف {len(lead_ids)} من الليدز بنجاح')
    except Exception as e:
        return error_response(f"Leads Bulk Delete Error: {str(e)}", 500)


@bp.route('/api/leads/<lead_id>/link-ad', methods=['PATCH'])
@check_role(['admin', 'manager'])
@audit_log('lead_link_ad', target_type='lead')
def link_lead_to_ad(lead_id):
    """ربط ليد بإعلان أو فك الارتباط"""
    try:
        body = request.get_json()
        updates = {
            'ad_campaign_id': body.get('ad_campaign_id') or None,
        }
        if 'utm_source' in body:
            updates['utm_source'] = body['utm_source'] or None
        if 'utm_medium' in body:
            updates['utm_medium'] = body['utm_medium'] or None
        if 'utm_campaign' in body:
            updates['utm_campaign'] = body['utm_campaign'] or None

        result = db.table('leads').update(updates).eq('id', lead_id).execute()
        return success_response(result.data[0] if result.data else {}, 'تم ربط الليد بالإعلان ✅')
    except Exception as e:
        return error_response(f"Link Ad Error: {str(e)}", 500)


@bp.route('/api/leads/import', methods=['POST'])
@rate_limit('leads_import', max_per_min=6)
@check_role(['admin', 'manager'])
@audit_log('leads_import')
def import_leads_excel():
    """استيراد ليدز من Excel — كل الشيتات، كشف عمود الأرقام تلقائياً، تنظيف float/سلاش/نقطة، استثناء الملّاك/الموظفين."""
    from datetime import date as _date
    from datetime import datetime as _dt

    import openpyxl

    f = request.files.get('file')
    if not f or not f.filename.endswith(('.xlsx', '.xls')):
        return error_response('يرجى رفع ملف Excel (.xlsx)', 400)

    PHONE_ALIASES = {'phone','phone number','phone no','phonenumber','mobile','mobile number','mobile no',
        'number','numbers','contact','contact number','whatsapp','whatsapp number','tel','telephone',
        'الموبايل','رقم الموبايل','الهاتف','رقم الهاتف','رقم','الرقم','تليفون','التليفون','موبايل','الأرقام','الارقام','واتساب','الواتساب'}
    NAME_ALIASES = {'name','client name','lead name','full name','clientname','client','الاسم','اسم العميل','اسم','العميل'}
    EMAIL_ALIASES = {'email','email address','mail','الإيميل','الايميل','البريد'}
    NOTE_ALIASES = {'notes','comments','comment','description','ملاحظات','الملاحظات','تعليق'}
    SOURCE_ALIASES = {'source','lead source','المصدر'}
    LOCATION_ALIASES = {'location','city','المدينة','الموقع','المنطقة'}
    DEVELOPER_ALIASES = {'developer','المطور','المطوّر','مطور','developer name','المطوِّر','project','مشروع','المشروع','project name','بروجكت'}
    CAMPAIGN_ALIASES = {'campaign','الحملة','الحمله','الاعلان','الإعلان','ad','ad name','adname','campaign name','utm_campaign','utm','الكامبين','كامبين','اعلان'}
    STATUS_ALIASES = {'status','lead status','stage','الحالة','الحاله','حالة','حالة العميل','المرحلة','المرحله','الاستاتوس'}
    SKIP_SHEET = re.compile(r'owner|employee|staff|dashboard|ملّ?اك|موظف|مالك|إحصائ|stats', re.I)

    status_map = {'جديد':'new','new':'new','اتواصل':'contacted','contacted':'contacted','تم التواصل':'contacted',
        'مهتم':'interested','interested':'interested',
        'لم يرد':'no_answer','لم يرد على المكالمة':'no_answer','no answer':'no_answer','no_answer':'no_answer','مردش':'no_answer',
        'غير مهتم':'rejected','rejected':'rejected','not interested':'rejected',
        'ميتنج':'meeting_set','meeting_set':'meeting_set','meeting':'meeting_set','اجتماع':'meeting_set','اجتماع محدد':'meeting_set','موعد محدد':'meeting_set',
        'تفاوض':'negotiation','negotiation':'negotiation',
        'فاز':'closed_won','closed_won':'closed_won','won':'closed_won','تم البيع':'closed_won','مكسوب':'closed_won',
        'خسارة':'closed_lost','closed_lost':'closed_lost','lost':'closed_lost','خساره':'closed_lost'}

    def _norm(h):
        return re.sub(r'\s+', ' ', str(h).strip().lower()) if h is not None else ''

    _ar_digits = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')
    default_cc = (request.form.get('default_country') or '971').strip()
    def _add_cc(d):
        if not d:
            return ''
        if d.startswith('00'):
            d = d[2:]
        # إماراتي محلي بدون كود
        if len(d) == 10 and d.startswith('05'):
            return '971' + d[1:]
        if len(d) == 9 and d.startswith('5'):
            return '971' + d
        # مصري محلي بدون كود
        if len(d) == 11 and d.startswith('01'):
            return '20' + d[1:]
        # أي رقم تاني نسيبه زي ما هو (معاه كوده بالفعل)
        return d
    #  ⚠️ الحد الأدنى كان **٨** خانات قبل إضافة كود البلد، فالاستيراد كان
    #  بيقبل قمامة في صمت. النتيجة في الداتا: ١٨ ليد بأرقام مستحيل
    #  الاتصال بيها — ٩ منهم من ٨ خانات ببادئات موبايل إماراتي
    #  (`50383673`, `55562820`, …) يعني **خانة ناقصة**، و٩ من ٩ خانات
    #  بتبدأ ٣/٤/٦ (`605667378`, `396043585`, …) والإماراتي بيبدأ ٥ دايماً.
    #
    #  الرقم الناقص خانة **مش مشوّه — ضايع**. مفيش طريقة تعرف الخانة إيه
    #  ولا مكانها، فالصح إن الاستيراد يرفضه ويقوله في تقرير الأخطاء بدل
    #  ما يدخّله ويخلّي مندوب يضيّع وقته عليه بعد شهور.
    #
    #  الحد بقى **١٠ خانات بعد** إضافة كود البلد — أقصر رقم دولي معقول.
    MIN_PHONE_DIGITS = 10

    def _valid_phone(d):
        return bool(d) and d.isdigit() and MIN_PHONE_DIGITS <= len(d) <= 15

    def _digits_of(v):
        if v is None or isinstance(v, (_dt, _date)):
            return ''
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        return re.sub(r'\D', '', str(v).translate(_ar_digits))

    def _to_phone(v):
        if v is None or isinstance(v, (_dt, _date)):
            return ''
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        s = str(v).translate(_ar_digits)
        # الفحص بيتم على الرقم **بعد** إضافة كود البلد، مش قبلها — لأن
        # `_add_cc` هو اللي بيحوّل `501234567` لـ`971501234567`.
        for p in re.split(r'[\/,|؛;\n]+', s):
            d = _add_cc(re.sub(r'\D', '', p))
            if _valid_phone(d):
                return d
        d = _add_cc(re.sub(r'\D', '', s))
        return d if _valid_phone(d) else ''

    try:
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), read_only=True, data_only=True)
    except Exception as e:
        return error_response(f'تعذّر فتح الملف: {str(e)}', 400)

    created = 0; skipped = 0; duplicates = 0; updated = 0; bad_phones = 0; errors = []; sheets_report = []; seen_phones = set()
    total_sheets = len(wb.sheetnames)

    for sheet_name in wb.sheetnames:
        if SKIP_SHEET.search(sheet_name or ''):
            sheets_report.append(f'{sheet_name}: تم تخطيه (مش ليدز)'); continue
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(min_row=1, values_only=True))
        if len(rows) < 2:
            continue
        headers = [_norm(h) for h in rows[0]]
        col_map = {}
        for i, h in enumerate(headers):
            if h in PHONE_ALIASES and 'phone' not in col_map.values(): col_map[i] = 'phone'
            elif h in NAME_ALIASES and 'name' not in col_map.values(): col_map[i] = 'name'
            elif h in EMAIL_ALIASES and 'email' not in col_map.values(): col_map[i] = 'email'
            elif h in NOTE_ALIASES and 'notes' not in col_map.values(): col_map[i] = 'notes'
            elif h in SOURCE_ALIASES and 'source' not in col_map.values(): col_map[i] = 'source'
            elif h in LOCATION_ALIASES and 'city' not in col_map.values(): col_map[i] = 'city'
            elif h in DEVELOPER_ALIASES and 'developer' not in col_map.values(): col_map[i] = 'developer'
            elif h in CAMPAIGN_ALIASES and 'campaign' not in col_map.values(): col_map[i] = 'campaign'
            elif h in STATUS_ALIASES and 'status' not in col_map.values(): col_map[i] = 'status'
        if 'phone' not in col_map.values():
            ncols = max((len(r) for r in rows), default=0)
            best_col, best_hits = None, 0
            for c in range(ncols):
                if c in col_map: continue
                hits = sum(1 for r in rows[1:] if c < len(r) and _to_phone(r[c]))
                if hits > best_hits: best_hits, best_col = hits, c
            if best_col is not None and best_hits >= max(3, 0.2 * (len(rows) - 1)):
                col_map[best_col] = 'phone'
        if 'phone' not in col_map.values() and 'name' not in col_map.values():
            sheets_report.append(f'{sheet_name}: مفيش عمود أرقام/أسماء'); continue

        sheet_created = 0
        for row_idx, row in enumerate(rows[1:], start=2):
            parsed = {}
            for col_idx, field in col_map.items():
                val = row[col_idx] if col_idx < len(row) else None
                if val is not None: parsed[field] = val
            phone_raw = parsed.get('phone')
            phone_clean = _to_phone(phone_raw)
            name = str(parsed.get('name')).strip() if parsed.get('name') is not None else ''
            # فيه رقم مكتوب في الشيت لكنه مارضيش يعدّي الفحص.
            #
            # مابنرفضش الصف لو فيه اسم — ده قرار موجود ومختبَر
            # (`test_too_short_phone_rejected`): الليد بيتقبل بالاسم بس.
            # اللي بنضيفه إن الرقم المكسور **يتقال** ويتعلّم بدل ما يعدّي
            # في صمت ويقعد في الأرشيف لحد ما حد يكتشفه بعد شهور.
            _raw_digits = _digits_of(phone_raw)
            _bad_phone = bool(_raw_digits) and not phone_clean
            if _bad_phone:
                bad_phones += 1
                if len(errors) < 10:
                    errors.append(f'{sheet_name} صف {row_idx}: رقم غير صالح ({_raw_digits})')
            if not phone_clean and not name:
                skipped += 1; continue
            if phone_clean and phone_clean in seen_phones:
                duplicates += 1; continue
            _dev = (str(parsed.get('developer')).strip() if parsed.get('developer') else None)
            _src = (str(parsed.get('source')).strip() if parsed.get('source') else None)
            _loc = (str(parsed.get('city')).strip() if parsed.get('city') else None)
            if phone_clean:
                try:
                    ex = db.table('leads').select('id').eq('phone_clean', phone_clean).limit(1).execute()
                    if ex.data:
                        _upd = {}
                        if _dev: _upd['developer'] = _dev
                        if _src and _src != 'excel_import': _upd['source'] = _src
                        if _loc: _upd['preferred_location'] = _loc
                        if _upd:
                            with quiet():
                                db.table('leads').update(_upd).eq('id', ex.data[0]['id']).execute()
                                updated += 1
                        seen_phones.add(phone_clean); duplicates += 1; continue
                except Exception:
                    logger.debug('عطل مكتوم في app.py:1568', exc_info=True)
            phone_display = ('+' + phone_clean) if phone_clean else (str(phone_raw).strip() if phone_raw is not None else None)
            raw_status = str(parsed.get('status', '')).strip().lower()
            lead_status = status_map.get(raw_status, 'new')
            email_val = str(parsed.get('email')).strip() if parsed.get('email') is not None else None
            if email_val and '@' not in email_val: email_val = None
            lead_row = {
                'name': name or None,
                'phone': phone_display,
                'phone_clean': phone_clean or None,
                'email': email_val,
                'source': (str(parsed.get('source')).strip() if parsed.get('source') else None) or 'excel_import',
                'status': lead_status,
                'preferred_location': (str(parsed.get('city')).strip() if parsed.get('city') else None),
                'notes': (str(parsed.get('notes')).strip() if parsed.get('notes') else None),
                'developer': (str(parsed.get('developer')).strip() if parsed.get('developer') else None),
                'utm_campaign': (str(parsed.get('campaign')).strip() if parsed.get('campaign') else None),
                'imported_from': f'excel_{f.filename}:{sheet_name}',
            }
            if _bad_phone:
                # علامة صريحة عشان محدش يضيّع وقته، والرقم الأصلي محفوظ
                # في الملاحظة للمراجعة من الملف المصدر.
                lead_row['quality'] = 'invalid_phone'
                _n = (lead_row.get('notes') or '').strip()
                lead_row['notes'] = ((_n + '\n') if _n else '') + \
                    f'⚠️ الرقم في الملف غير صالح ({_raw_digits} — {len(_raw_digits)} خانة). محتاج مراجعة.'
            lead_row = {k: v for k, v in lead_row.items() if v is not None}
            try:
                # الفحص اللي فوق بيقع في `except` بيسجّل على `debug`
                # ويكمّل للإضافة — فلو الاستعلام وقع، النسخة بتتعمل
                # بصمت. `upsert_lead` بيفحص تاني وبيسجّل بصوت عالي.
                _lead, _new = upsert_lead(db, lead_row)
                if _new:
                    created += 1; sheet_created += 1
                else:
                    duplicates += 1
                if phone_clean: seen_phones.add(phone_clean)
            except Exception as e:
                if len(errors) < 10: errors.append(f'{sheet_name} صف {row_idx}: {str(e)[:80]}')
        sheets_report.append(f'{sheet_name}: {sheet_created} ليد')

    wb.close()
    msg = f'تم استيراد {created} ليد من {total_sheets} شيت'
    if updated: msg += f'، حُدّث {updated}'
    if duplicates: msg += f'، {duplicates} مكرر'
    if skipped: msg += f'، {skipped} صف فاضي'
    if bad_phones: msg += f'، {bad_phones} رقم غير صالح (اترفض)'
    if errors: msg += f'، {len(errors)} خطأ'
    return success_response({'created': created, 'updated': updated, 'duplicates': duplicates, 'skipped': skipped,
                             'bad_phones': bad_phones, 'errors': errors[:10], 'sheets': sheets_report}, msg)


@bp.route('/api/leads/template')
@require_auth
def leads_template():
    """تحميل نموذج Excel لاستيراد الليدز"""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'الليدز'
    ws.sheet_view.rightToLeft = True

    headers = ['الاسم', 'الموبايل', 'الإيميل', 'المصدر', 'الحالة', 'الجودة', 'الميزانية', 'المدينة', 'البلد', 'ملاحظات']
    header_font = Font(bold=True, color='FFFFFF', size=11)
    header_fill = PatternFill(start_color='3B82F6', end_color='3B82F6', fill_type='solid')
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )

    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center')
        cell.border = thin_border

    sample = [
        ['أحمد محمد', '0501234567', 'ahmed@email.com', 'Facebook', 'جديد', 'warm', '500K-1M', 'دبي', 'الإمارات', 'مهتم بفيلا'],
        ['سارة علي', '0559876543', 'sara@email.com', 'Instagram', 'مهتم', 'hot', '1M-2M', 'أبوظبي', 'الإمارات', ''],
    ]
    for r, data in enumerate(sample, 2):
        for c, val in enumerate(data, 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.border = thin_border
            cell.alignment = Alignment(horizontal='center')

    for col in range(1, len(headers) + 1):
        ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = 18

    # تعليمات
    ws2 = wb.create_sheet('تعليمات')
    ws2.sheet_view.rightToLeft = True
    instructions = [
        'تعليمات استيراد الليدز:',
        '',
        '1. عمود "الاسم" أو "الموبايل" مطلوب على الأقل',
        '2. الحالة: جديد، اتواصل، مهتم، ميتنج، تفاوض، فاز، خسارة',
        '3. الجودة: hot, warm, cold, unknown',
        '4. الأرقام المكررة يتم تخطيها تلقائياً',
        '5. المصدر: Facebook, Instagram, Google, WhatsApp, Website, referral, أو أي نص',
    ]
    for r, txt in enumerate(instructions, 1):
        ws2.cell(row=r, column=1, value=txt).font = Font(size=12)
    ws2.column_dimensions['A'].width = 60

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, download_name='leads_template.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@bp.route('/api/leads/assign-range', methods=['POST'])
@rate_limit('leads_assign_range', max_per_min=10)
@check_role(['admin', 'manager'])
@audit_log('leads_assign_range', target_type='lead')
def assign_leads_range():
    """توزيع يدوي: يخصّص الليدز من النطاق [start..end] (بترتيب الأحدث=1) لموظف معيّن."""
    data = request.json or {}
    employee_id = data.get('employee_id')
    project_id = data.get('project_id') or None
    try:
        start = int(data.get('start'))
        end = int(data.get('end'))
    except (TypeError, ValueError):
        return error_response('حدد بداية ونهاية النطاق بأرقام صحيحة', 400)
    if not employee_id:
        return error_response('اختر الموظف', 400)
    if start < 1 or end < start:
        return error_response('النطاق غير صحيح', 400)
    denied = deny_private_assign(request.user_id, employee_id)
    if denied:
        return denied
    try:
        q = db.table('leads').select('id')
        if project_id:
            q = q.eq('project_id', project_id)
        # ليدز الفرق الخاصة مش في النطاق أصلاً لغير المالك — وإلا
        # النطاق كان هيسحبها من أعضاء الفريق من غير ما حد يشوفها.
        hidden = hidden_lead_owner_ids(request.user_id)
        if hidden:
            q = q.or_('assigned_to.is.null,assigned_to.not.in.({})'.format(
                ','.join(map(pgrst_lit, sorted(hidden)))))
        rows = q.order('created_at', desc=True).limit(end).execute().data or []
        ids = [r['id'] for r in rows[start - 1:end]]
        if not ids:
            return error_response('مفيش ليدز في النطاق ده', 404)
        assigned = 0
        now_iso = datetime.utcnow().isoformat()
        for i in range(0, len(ids), 200):
            chunk = ids[i:i + 200]
            db.table('leads').update({'assigned_to': employee_id, 'assigned_at': now_iso}).in_('id', chunk).execute()
            assigned += len(chunk)
        with quiet():
            notify_lead_assigned(employee_id, f'{assigned} ليد', None, None)
        return success_response({'assigned': assigned, 'from': start, 'to': end},
                                f'تم تخصيص {assigned} ليد للموظف')
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/leads/my-transfer', methods=['POST'])
@require_auth
#  ⚠️ الراوت ده كان **من غير أي تسجيل تدقيق**، وهو أخطر عملية على
#  الليدز في النظام كله: بيشيل التعيين عن ليدز بالجملة، والأدمن يقدر
#  ينفّذه على ليدز أي حد.
#
#  الأثر الحقيقي: لما ٦٩٣ ليد فقدوا تعيينهم، البحث في
#  `admin_audit_log` رجع نضيف تماماً — لأن المسار اللي غالباً عمل
#  الحركة مكانش بيسجّل. عملية بالجملة من غير أثر معناها إنك مش
#  هتعرف مين عملها ولا امتى، وده اللي عطّل التشخيص.
@audit_log('leads_transfer')
def my_transfer_leads():
    """الموظف يحوّل ليدزه لزميل أو يرجّعها للمخزن. الأدمن/المانيجر على أي ليدز."""
    data = request.json or {}
    lead_ids = data.get('lead_ids') or []
    target = data.get('target') or None
    if not lead_ids:
        return error_response('محدّدش أي ليد', 400)
    try:
        _e = db.table('employees').select('role').eq('id', request.user_id).single().execute()
        is_admin = (_e.data or {}).get('role') in ('admin', 'manager', 'owner')
    except Exception:
        is_admin = False
    rows = db.table('leads').select('id, assigned_to, name, phone').in_('id', lead_ids).execute().data or []
    if not rows:
        return error_response('الليدز مش موجودة', 404)
    if not is_admin:
        for r in rows:
            if r.get('assigned_to') != request.user_id:
                return error_response('تقدر تحوّل ليدزك إنت بس', 403)
    try:
        hidden = hidden_lead_owner_ids(request.user_id)
    except Exception:
        logger.error('تعذّر فحص الفرق الخاصة', exc_info=True)
        return error_response('تعذّر التأكد من الصلاحية — جرّب تاني', 503)
    if any(str(r.get('assigned_to') or '') in hidden for r in rows):
        return error_response('الليدز مش موجودة', 404)
    if target:
        denied = deny_private_assign(request.user_id, target)
        if denied:
            return denied
    ids = [r['id'] for r in rows]
    now_iso = datetime.utcnow().isoformat()
    for i in range(0, len(ids), 200):
        chunk = ids[i:i + 200]
        db.table('leads').update({'assigned_to': target, 'assigned_at': (now_iso if target else None)}).in_('id', chunk).execute()
    if target:
        with quiet():
            if len(rows) == 1:
                lead = rows[0]
                notify_lead_assigned(target, lead.get('name'), lead.get('phone'), lead['id'])
            else:
                notify_lead_assigned(target, f'{len(ids)} ليد', None, None)
        return success_response({'count': len(ids)}, f'تم تحويل {len(ids)} ليد')
    return success_response({'count': len(ids)}, f'تم إرجاع {len(ids)} ليد للمخزن')


@bp.route('/api/leads/return', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('lead_return', target_type='lead')
def return_leads():
    """إرجاع ليدز للسيستم (إلغاء التخصيص) + تسجيل كل مرة إرجاع بالتاريخ + إشعار الموظف."""
    data = request.json or {}
    lead_ids = data.get('lead_ids') or []
    employee_id = data.get('employee_id')
    reason = (data.get('reason') or '').strip() or None
    try:
        # لو مفيش ليدز محددة بس فيه موظف => رجّع كل ليدزه
        if not lead_ids and employee_id:
            rows = db.table('leads').select('id, assigned_to').eq('assigned_to', employee_id).execute().data or []
        else:
            rows = db.table('leads').select('id, assigned_to').in_('id', lead_ids).execute().data or []
        hidden = hidden_lead_owner_ids(request.user_id)
        rows = [r for r in rows if r.get('assigned_to') and str(r['assigned_to']) not in hidden]
        if not rows:
            return error_response('مفيش ليدز مخصّصة للإرجاع', 404)

        now_iso = datetime.utcnow().isoformat()
        log_rows, ids, affected = [], [], {}
        for r in rows:
            prev = r.get('assigned_to')
            ids.append(r['id'])
            affected[prev] = affected.get(prev, 0) + 1
            log_rows.append({
                'lead_id': r['id'], 'employee_id': prev,
                'returned_by': request.user_id, 'reason': reason, 'returned_at': now_iso,
                # noqa: E501 — `released_by` كان بيفضل فاضي دايماً، فمافيش مساءلة على الإرجاع الجماعي
            })
        # إلغاء التخصيص دفعات
        for i in range(0, len(ids), 200):
            chunk = ids[i:i + 200]
            db.table('leads').update({
                'assigned_to': None, 'assigned_at': None,
                'released_at': now_iso, 'released_by': request.user_id,
            }).in_('id', chunk).execute()
        # تسجيل السجل
        with quiet():
            db.table('lead_return_log').insert(log_rows).execute()
        # إشعار كل موظف اترجعت ليدزه + كام مرة اترجع إجمالاً
        for emp_id, cnt in affected.items():
            total_ret = cnt
            with quiet():
                rc = db.table('lead_return_log').select('id', count='exact').eq('employee_id', emp_id).execute()
                total_ret = rc.count or cnt
            with quiet():
                db.table('activity_feed').insert({
                    'employee_id': emp_id, 'event_type': 'lead_returned',
                    'title': f'↩️ اترجع منك {cnt} ليد للسيستم',
                    'message': f'إجمالي مرات الإرجاع: {total_ret}' + (f' · السبب: {reason}' if reason else ''),
                    'icon': '↩️', 'is_public': False, 'metadata': {'count': cnt, 'total_returns': total_ret},
                }).execute()
            with quiet():
                send_push_to_employee(emp_id, '↩️ اترجعت ليدز', f'اترجع منك {cnt} ليد (إجمالي مرات الإرجاع: {total_ret})')

        return success_response(
            {'returned': len(ids), 'affected': affected},
            f'تم إرجاع {len(ids)} ليد للسيستم ✅')
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/admin/employees/<employee_id>/return-leads', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('return_employee_leads', target_type='employee')
def return_employee_leads(employee_id):
    """إرجاع كل ليدز موظف للمخزن (إلغاء الإسناد assigned_to=NULL)."""
    denied = deny_private_assign(request.user_id, employee_id)
    if denied:
        return denied
    try:
        updated = db.table('leads').update({
            'assigned_to': None,
            'updated_at':  datetime.utcnow().isoformat(),
        }).eq('assigned_to', employee_id).execute()
        count = len(updated.data or [])
        return success_response({'returned': count}, f'تم إرجاع {count} ليد')
    except Exception as e:
        return error_response(f"Return Leads Error: {str(e)}", 500)


@bp.route('/api/leads/bulk-assign', methods=['POST'])
@check_role(['admin'])
@rate_limit('bulk_assign', max_per_min=10)
@audit_log('bulk_assign', target_type='lead')
def bulk_assign_leads():
    """
    توزيع الليدز بسرعة الصاروخ باستخدام Database-side logic (RPC).
    هنا بنستخدم الـ Stored Procedure اللي عملناه في Postgres.
    """
    try:
        import core
        import lead_batches
        if lead_batches.enabled(core.get_tenant()):
            if (request.json or {}).get('project_id'):
                return error_response('دفعات الـ٥٠ تعطي الأولوية للإعلانات الجديدة على مستوى الشركة', 409)
            result = lead_batches.tick(core.get_tenant())
            return success_response(result, 'تم تحديث دفعات الليدز')
        data = request.json or {}
        project_id = data.get('project_id')
        limit = int(data.get('limit', 1000))  # الافتراضي توزيع 1000 ليد

        # ── سقف الليدز المفتوحة ──
        # من غير الحد ده، توزيعة واحدة بتحطّ ألف ليد على تسع موظفين
        # (١١١ للواحد فوق اللي معاهم أصلاً) والنتيجة كومة محدش بيفتحها.
        #
        # بنحسب الطاقة المتاحة الفعلية = مجموع (السقف − المفتوح حاليًا)
        # لكل مندوب نشط، وبنقصّ الـlimit عليها.
        #
        # ⚠️ تقريب مش ضمان: الـRPC بيوزّع بالتساوي (round-robin) ومابيبصّش
        # على حمل كل واحد، فالمندوب المحمّل ممكن يعدّي سقفه شوية. الحد
        # ده بيمنع الإغراق الجماعي، مش بيضبط كل حالة على حدة. الضبط
        # الدقيق محتاج تعديل الـRPC نفسه.
        if not data.get('override_cap'):
            try:
                agents = db.table('employees').select('id').eq(
                    'role', 'sales_agent').eq('is_active', True).execute().data or []
            except Exception:
                agents = []
            if agents:
                counts = [_open_leads_count(a['id']) for a in agents]
                if any(c < 0 for c in counts):
                    return error_response('تعذّر حساب أحمال المندوبين — حاول تاني', 503)
                capacity = sum(max(LEAD_OPEN_CAP - c, 0) for c in counts)
                if capacity <= 0:
                    return error_response(
                        f'كل المندوبين واصلين السقف ({LEAD_OPEN_CAP} ليد مفتوح). '
                        f'استنى لما يقفلوا اللي معاهم، أو ابعت override_cap=true '
                        f'لو التوزيع ده مقصود.', 409)
                if limit > capacity:
                    limit = capacity

        # ⚠️ في وضع المراقبة التوزيع التلقائي متوقّف. المسار ده بيتنده
        # من زرار الأدمن ومن صائب — والاتنين لازم يقفوا، وإلا «إيقاف
        # الوكيل» بيبقى كلام على الشاشة بس.
        if agent_is_observing():
            return agent_paused_response()

        # تنفيذ التوزيع بطلب واحد فقط لقاعدة البيانات
        result = db.rpc('distribute_leads_to_agents', {
            'p_project_id': project_id,
            'p_limit': limit
        }).execute()

        if result.data and result.data.get('error'):
            return error_response(result.data['error'], 400)

        return success_response(result.data, "Bulk distribution completed successfully")
    except Exception as e:
        return error_response(f"Bulk Assignment Error: {str(e)}", 500)


def score_lead_ml(lead_id):
    """Calculates and updates lead score using trained Machine Learning Logistic Regression."""
    try:
        # Fetch lead
        lead_res = db.table('leads').select('*').eq('id', lead_id).single().execute()
        lead = lead_res.data
        if not lead:
            return None
        if isinstance(lead, list):
            if len(lead) == 0:
                return None
            lead = lead[0]

        # Fetch messages for counts
        msg_res = db.table('whatsapp_messages').select('direction').eq('lead_id', lead_id).execute()
        msgs = msg_res.data or []
        inbound = sum(1 for m in msgs if m.get('direction') == 'inbound')
        outbound = sum(1 for m in msgs if m.get('direction') == 'outbound')

        # Load model weights from store_items
        weights_res = db.table('store_items').select('effect').eq('item_type', 'system_config').eq('name', 'ml_model_weights').execute()
        if weights_res.data and weights_res.data[0].get('effect'):
            model_data = weights_res.data[0]['effect']
            classifier = ml_scoring.LogisticRegressionClassifier.from_json(model_data)
        else:
            # Fallback if no weights have been trained yet
            classifier = ml_scoring.LogisticRegressionClassifier()

        features = ml_scoring.extract_features(lead, inbound, outbound)
        prob = classifier.predict_probability(features)
        score = int(prob * 100)

        # Update lead score in database
        db.table('leads').update({
            'lead_score': score,
            'score_updated_at': datetime.utcnow().isoformat()
        }).eq('id', lead_id).execute()

        return score
    except Exception as e:
        logger.error("Failed to score lead %s using ML: %s", lead_id, e)
        return None
