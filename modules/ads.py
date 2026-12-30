"""
الإعلانات: الحملات + استقبال الليدز من Meta والويبهوك

اتنقل من `app.py` ضمن تقسيم الملف (شوف `docs/SPLITTING_APP.md`).
المسارات **زي ما هي بالحرف** — الـBlueprint مسجّل من غير `url_prefix`،
فأي نداء في الواجهة أو تكامل خارجي مابيتأثرش.
"""
import hashlib
import hmac
import os
import re
from datetime import datetime

from flask import (
    Blueprint,  # noqa: F401
    Response,
    jsonify,
    request,
)

from core import (
    _ip_rate_ok,
    audit_log,
    db,
    error_response,
    fire_webhooks,
    logger,
    or_ilike,
    quiet,
    require_marketing,
    success_response,
)
from lead_upsert import upsert_lead

bp = Blueprint('ads', __name__)

FB_VERIFY_TOKEN = os.getenv('FB_VERIFY_TOKEN', 'alsaeb_crm_verify')
FB_APP_SECRET = os.getenv('FB_APP_SECRET', '')

# ── إدارة إعلانات ميتا الحيّة (المرحلة A: تفعيل/تعطيل) ──
@bp.route('/api/admin/ads/live', methods=['GET'])
@require_marketing
def ads_live_campaigns():
    """الحملات الحيّة من ميتا بحالتها (ACTIVE/PAUSED) — للتحكم."""
    import meta_ads
    return success_response(meta_ads.list_campaigns())


@bp.route('/api/admin/ads/<campaign_id>/status', methods=['POST'])
@require_marketing
@audit_log('ad_campaign_status', target_type='campaign')
def ads_set_status(campaign_id):
    """
    تفعيل/تعطيل حملة على ميتا. body: {active: true|false}.

    ⚠️ الفلوس حقيقية — active=صرف فوري. محمي admin + مسجّل في التدقيق.
    """
    body = request.get_json() or {}
    active = bool(body.get('active'))
    import meta_ads
    r = meta_ads.set_campaign_status(campaign_id, active)
    if not r.get('ok'):
        return error_response(r.get('error') or 'فشل تغيير الحالة', 502)
    return success_response(r, 'تم تفعيل الحملة' if active else 'تم تعطيل الحملة')


@bp.route('/api/admin/ads/live-summary', methods=['GET'])
@require_marketing
def ads_live_summary():
    """إجماليات حساب فيسبوك (آخر ٣٠ يوم) — للشريط المجمّع فوق صفحة الإعلانات."""
    import meta_ads
    # ⚠️ نسخة مالهاش حساب إعلانات مربوط (عميل جديد، ديمو) كانت بترجع
    # 502 كل مرة الشاشة تتفتح — خطأ أحمر في الكونسول على حاجة مش عطل.
    if not meta_ads.is_configured():
        return success_response({'configured': False, 'summary': {}})
    r = meta_ads.account_summary(days=30)
    if not r.get('ok'):
        return error_response(r.get('error') or 'تعذّر جلب الإجماليات', 502)
    return success_response(r)


@bp.route('/api/admin/ads/live/<campaign_id>', methods=['GET'])
@require_marketing
def ads_get_live_details(campaign_id):
    """تفاصيل حملة فيسبوك واحدة + إحصائياتها + مجموعاتها — لصفحة التفاصيل."""
    import meta_ads
    r = meta_ads.get_campaign_details(campaign_id)
    if not r.get('ok'):
        return error_response(r.get('error') or 'تعذّر جلب التفاصيل', 502)
    return success_response(r)


@bp.route('/api/admin/ads/live/<campaign_id>', methods=['DELETE'])
@require_marketing
@audit_log('ad_campaign_delete_live', target_type='campaign')
def ads_delete_live(campaign_id):
    """يمسح حملة نهائيًا من ميتا. محمي admin + مسجّل. لا رجعة فيه."""
    import meta_ads
    r = meta_ads.delete_campaign(campaign_id)
    if not r.get('ok'):
        return error_response(r.get('error') or 'فشل حذف الحملة', 502)
    return success_response(r, 'تم حذف الحملة من فيسبوك')


@bp.route('/api/admin/ads/live/<campaign_id>/duplicate', methods=['POST'])
@require_marketing
@audit_log('ad_campaign_duplicate_live', target_type='campaign')
def ads_duplicate_live(campaign_id):
    """
    ينشئ حملة جديدة بنسخ حملة مُجرّبة — كلها PAUSED (مفيش صرف).
    body: {name?: اسم النسخة}. ده أضمن طريق لإنشاء إعلان من السيستم.
    """
    body = request.get_json() or {}
    new_name = (body.get('name') or '').strip() or None
    import meta_ads
    r = meta_ads.duplicate_campaign(campaign_id, new_name)
    if not r.get('ok'):
        return error_response(r.get('error') or 'فشل إنشاء النسخة', 502)
    return success_response(r, 'اتعملت نسخة موقوفة — راجعها وشغّلها لما تجهز')


@bp.route('/api/admin/ads/pull-leads', methods=['POST'])
@require_marketing
@audit_log('ad_pull_leads', target_type='campaign')
def ads_pull_leads():
    """
    يسحب ليدز إعلانات فيسبوك مباشرة (بديل/باك-أب للويبهوك) ويضيفها
    للـCRM موزّعة على العدلي. body: {days?: 30}. بيرجّع أعداد.
    """
    body = request.get_json(silent=True) or {}
    try:
        days = int(body.get('days') or 30)
        if not 1 <= days <= 90:
            raise ValueError
    except (ValueError, TypeError):
        return error_response('عدد الأيام يجب أن يكون من 1 إلى 90', 400)
    import fb_lead_sync
    res = fb_lead_sync.sync(days=days)
    if not res.get('ok'):
        return error_response(res.get('error') or 'فشل سحب الليدز', 502)
    return success_response(
        res, f"اتسحب {res['created']} ليد جديد ({res['updated']} موجود قبل كده)")


@bp.route('/api/admin/ads', methods=['GET'])
@require_marketing
def list_ad_campaigns():
    """كل الإعلانات مع إحصائيات الليدز"""
    try:
        platform = request.args.get('platform')
        status = request.args.get('status')
        project_id = request.args.get('project_id')
        search = request.args.get('search', '').strip()
        page = int(request.args.get('page', 1))
        # ⚠️ الافتراضي ٢٠ — وده صح لجدول الإعلانات اللي بيتصفّح،
        # **غلط** لقايمة فلتر محتاجة كل الحملات. الواجهة بتبعت
        # `per_page=500` صريح للفلتر. (قايمة الفلتر كانت بتعرض
        # أول ٢٠ بس والباقي مختفي من غير رسالة.)
        #
        # والسقف ٥٠٠ عشان `per_page` كان **مفتوح على الآخر**:
        # `?per_page=999999` كان بيجيب الجدول كله في نداء واحد،
        # وكل حملة بيتحسبلها إحصائيات بعدها — يعني استعلام واحد
        # يقدر يوقّف السيرفر.
        per_page = max(1, min(int(request.args.get('per_page', 20)), 500))

        q = db.table('ad_campaigns').select(
            '*, projects(name, slug)'
        ).order('created_at', desc=True)

        if platform:
            q = q.eq('platform', platform)
        if status:
            q = q.eq('status', status)
        if project_id:
            q = q.eq('project_id', project_id)
        if search:
            q = q.or_(or_ilike(
                ('name', 'platform_campaign_id', 'notes'), search))

        q = q.range((page - 1) * per_page, page * per_page - 1)
        result = q.execute()
        campaigns = result.data or []

        # إحصائيات الليدز لكل إعلان
        for camp in campaigns:
            leads_q = db.table('leads').select(
                'id', count='exact'
            ).eq('ad_campaign_id', camp['id']).eq('is_active', True).execute()
            camp['leads_count'] = leads_q.count or 0

            won_q = db.table('leads').select(
                'id', count='exact'
            ).eq('ad_campaign_id', camp['id']).eq('status', 'closed_won').execute()
            camp['won_count'] = won_q.count or 0

            spent = float(camp.get('spent') or 0)
            camp['cpl'] = round(spent / camp['leads_count'], 2) if camp['leads_count'] > 0 else 0

        return success_response({
            'campaigns': campaigns,
            'page': page,
            'per_page': per_page,
        })
    except Exception as e:
        if 'ad_campaigns' in str(e) and ('not find' in str(e) or 'does not exist' in str(e)):
            return success_response({'campaigns': [], 'page': 1, 'per_page': 20},
                                    'جدول الإعلانات لسه ما اتعمل — شغّل schema_complete.sql في Supabase')
        return error_response(f"Ads List Error: {str(e)}", 500)


@bp.route('/api/admin/ads', methods=['POST'])
@require_marketing
@audit_log('ad_campaign_create')
def create_ad_campaign():
    """إنشاء إعلان جديد"""
    try:
        body = request.get_json()
        if not body.get('name') or not body.get('platform'):
            return error_response('الاسم والمنصة مطلوبين', 400)

        def safe_int(v, mx=2_000_000_000):
            try:
                return min(int(v), mx)
            except (TypeError, ValueError):
                logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (app.py:7861)', exc_info=True)
                return 0

        row = {
            'name': body['name'],
            'platform': body['platform'],
            'project_id': body.get('project_id') or None,
            'owner_employee_id': body.get('owner_employee_id') or None,
            'platform_campaign_id': body.get('platform_campaign_id') or None,
            'status': body.get('status', 'active'),
            'budget': float(body.get('budget') or 0),
            'spent': float(body.get('spent') or 0),
            'currency': body.get('currency', 'AED'),
            'start_date': body.get('start_date') or None,
            'end_date': body.get('end_date') or None,
            'target_audience': body.get('target_audience') or None,
            'ad_content': body.get('ad_content', {}),
            'impressions': safe_int(body.get('impressions', 0)),
            'clicks': safe_int(body.get('clicks', 0)),
            'utm_source': body.get('utm_source') or None,
            'utm_medium': body.get('utm_medium') or None,
            'utm_campaign': body.get('utm_campaign') or None,
            'notes': body.get('notes') or None,
            'created_by': request.user_id,
        }
        result = db.table('ad_campaigns').insert(row).execute()
        return success_response(result.data[0] if result.data else {}, 'تم إنشاء الإعلان ✅', 201)
    except Exception as e:
        return error_response(f"Ad Create Error: {str(e)}", 500)


@bp.route('/api/admin/ads/<ad_id>', methods=['GET'])
@require_marketing
def get_ad_campaign(ad_id):
    """تفاصيل إعلان واحد مع الليدز المرتبطة"""
    try:
        camp = db.table('ad_campaigns').select(
            '*, projects(name, slug)'
        ).eq('id', ad_id).single().execute()

        leads = db.table('leads').select(
            'id, name, phone, email, status, lead_score, created_at'
        ).eq('ad_campaign_id', ad_id).order('created_at', desc=True).limit(50).execute()

        return success_response({
            'campaign': camp.data,
            'leads': leads.data or [],
        })
    except Exception as e:
        return error_response(f"Ad Detail Error: {str(e)}", 500)


@bp.route('/api/admin/ads/<ad_id>', methods=['PATCH'])
@require_marketing
@audit_log('ad_campaign_update')
def update_ad_campaign(ad_id):
    """تعديل بيانات إعلان"""
    try:
        body = request.get_json()
        allowed = [
            'name', 'platform', 'project_id', 'platform_campaign_id',
            'status', 'budget', 'spent', 'currency', 'start_date', 'end_date',
            'target_audience', 'ad_content', 'impressions', 'clicks',
            'utm_source', 'utm_medium', 'utm_campaign', 'notes', 'owner_employee_id',
        ]
        updates = {k: body[k] for k in allowed if k in body}
        if 'owner_employee_id' in updates:
            updates['owner_employee_id'] = updates['owner_employee_id'] or None
        updates['updated_at'] = datetime.utcnow().isoformat()
        result = db.table('ad_campaigns').update(updates).eq('id', ad_id).execute()
        return success_response(result.data[0] if result.data else {}, 'تم التعديل ✅')
    except Exception as e:
        return error_response(f"Ad Update Error: {str(e)}", 500)


@bp.route('/api/admin/ads/<ad_id>', methods=['DELETE'])
@require_marketing
@audit_log('ad_campaign_delete')
def delete_ad_campaign(ad_id):
    """حذف إعلان (soft: فك ارتباط الليدز أولاً)"""
    try:
        # فك ارتباط الليدز قبل الحذف
        db.table('leads').update(
            {'ad_campaign_id': None}
        ).eq('ad_campaign_id', ad_id).execute()

        db.table('ad_campaigns').delete().eq('id', ad_id).execute()
        return success_response(None, 'تم حذف الإعلان')
    except Exception as e:
        return error_response(f"Ad Delete Error: {str(e)}", 500)


@bp.route('/api/admin/ads/delete-multiple', methods=['POST'])
@require_marketing
@audit_log('ad_campaigns_bulk_delete')
def delete_multiple_ad_campaigns():
    """حذف جماعي للإعلانات."""
    try:
        body = request.get_json() or {}
        ad_ids = body.get('ids', [])
        if not ad_ids:
            return error_response('يجب تحديد معرّفات للحذف', 400)

        # فك ارتباط الليدز قبل الحذف
        with quiet():
            db.table('leads').update(
                {'ad_campaign_id': None}
            ).in_('ad_campaign_id', ad_ids).execute()

        db.table('ad_campaigns').delete().in_('id', ad_ids).execute()
        return success_response(None, f'تم حذف {len(ad_ids)} من الإعلانات بنجاح')
    except Exception as e:
        return error_response(f"Ads Bulk Delete Error: {str(e)}", 500)


@bp.route('/api/admin/ads/dashboard', methods=['GET'])
@require_marketing
def ads_dashboard():
    """إحصائيات شاملة لكل الإعلانات"""
    try:
        camps = db.table('ad_campaigns').select('*').execute()
        all_camps = camps.data or []

        total_budget = sum(float(c.get('budget') or 0) for c in all_camps)
        total_spent = sum(float(c.get('spent') or 0) for c in all_camps)
        total_impressions = sum(int(c.get('impressions') or 0) for c in all_camps)
        total_clicks = sum(int(c.get('clicks') or 0) for c in all_camps)

        # ليدز من إعلانات
        ad_leads = db.table('leads').select(
            'id', count='exact'
        ).not_.is_('ad_campaign_id', 'null').eq('is_active', True).execute()
        total_ad_leads = ad_leads.count or 0

        won_leads = db.table('leads').select(
            'id', count='exact'
        ).not_.is_('ad_campaign_id', 'null').eq('status', 'closed_won').execute()
        total_won = won_leads.count or 0

        cpl = round(total_spent / total_ad_leads, 2) if total_ad_leads > 0 else 0
        ctr = round((total_clicks / total_impressions) * 100, 2) if total_impressions > 0 else 0
        conversion_rate = round((total_won / total_ad_leads) * 100, 2) if total_ad_leads > 0 else 0

        # حسب المنصة
        by_platform = {}
        for c in all_camps:
            p = c.get('platform', 'other')
            if p not in by_platform:
                by_platform[p] = {'count': 0, 'spent': 0, 'budget': 0, 'impressions': 0, 'clicks': 0}
            by_platform[p]['count'] += 1
            by_platform[p]['spent'] += float(c.get('spent') or 0)
            by_platform[p]['budget'] += float(c.get('budget') or 0)
            by_platform[p]['impressions'] += int(c.get('impressions') or 0)
            by_platform[p]['clicks'] += int(c.get('clicks') or 0)

        # حسب الحالة
        by_status = {}
        for c in all_camps:
            s = c.get('status', 'active')
            by_status[s] = by_status.get(s, 0) + 1

        return success_response({
            'total_campaigns': len(all_camps),
            'total_budget': total_budget,
            'total_spent': total_spent,
            'total_impressions': total_impressions,
            'total_clicks': total_clicks,
            'total_leads': total_ad_leads,
            'total_won': total_won,
            'cpl': cpl,
            'ctr': ctr,
            'conversion_rate': conversion_rate,
            'by_platform': by_platform,
            'by_status': by_status,
        })
    except Exception as e:
        return error_response(f"Ads Dashboard Error: {str(e)}", 500)


@bp.route('/api/admin/ads/<ad_id>/update-stats', methods=['POST'])
@require_marketing
def update_ad_stats(ad_id):
    """تحديث إحصائيات الإعلان يدوياً (impressions, clicks, spent)"""
    try:
        body = request.get_json()
        updates = {}
        if 'impressions' in body:
            updates['impressions'] = int(body['impressions'])
        if 'clicks' in body:
            updates['clicks'] = int(body['clicks'])
        if 'spent' in body:
            updates['spent'] = float(body['spent'])
        if not updates:
            return error_response('لا توجد بيانات للتحديث', 400)
        updates['updated_at'] = datetime.utcnow().isoformat()
        result = db.table('ad_campaigns').update(updates).eq('id', ad_id).execute()
        return success_response(result.data[0] if result.data else {}, 'تم تحديث الإحصائيات ✅')
    except Exception as e:
        return error_response(f"Stats Update Error: {str(e)}", 500)


def _auto_assign_lead(lead_id):
    """
    Round-robin assign a webhook lead to the next available agent.

    ⚠️ الدور هنا كان مكتوب 'agent' والقيمة الصح في user_role هي
    'sales_agent'. الاستعلام كان بيرجّع فاضي **دايماً**، فمفيش ليد
    جاي من ويبهوك أو واتساب كان بيتعيّن لحد — و`except: pass` كان
    بيبلع السكات. دي كانت السبب الأساسي لتكوّم الليدز بلا أصحاب.
    """
    import core
    import lead_batches
    if lead_batches.enabled(core.get_tenant()):
        lead_batches.tick(core.get_tenant())
        return
    try:
        # بناخد كذا مرشّح مش واحد، عشان لو الأول موقوف (تحت الحد
        # اليومي) نعدّي للي بعده. لو أخدنا واحد بس وطلع موقوف، الليد
        # كان هيفضل في البول من غير سبب.
        agents = db.table('employees').select('id').eq(
            'role', 'sales_agent'
        ).eq('is_active', True).order(
            'last_lead_assigned_at', desc=False).limit(10).execute()

        if agents.data:
            import sales_targets
            available = [a for a in agents.data
                         if not sales_targets.is_on_hold(db, a['id'])]
            # لو الكل موقوف، بنوزّع عادي بدل ما الليد يضيع. الوقف
            # هدفه يضغط على الواقف، مش يوقف شغل الشركة.
            if available:
                agents.data = available
            else:
                logger.warning('auto-assign: كل المندوبين موقوفين — '
                               'وزّعنا عادي عشان الليد %s مايضيعش', lead_id)
        if not agents.data:
            # مفيش مندوبين نشطين — الليد بيفضل في البول. بنسجّلها
            # عشان الحالة دي ماتفضلش صامتة تاني.
            logger.warning('auto-assign: مفيش مندوب نشط — الليد %s سابته في البول', lead_id)
            return
        if agents.data:
            agent_id = agents.data[0]['id']
            db.table('leads').update({
                'assigned_to': agent_id,
                'status': 'new',
            }).eq('id', lead_id).execute()
            db.table('employees').update({
                'last_lead_assigned_at': datetime.utcnow().isoformat(),
            }).eq('id', agent_id).execute()
    except Exception as e:
        # مابيوقفش إنشاء الليد — بس بيتسجّل. الصمت التام هنا خلّى
        # باج الدور يعدّي شهور من غير ما حد يلاحظ.
        logger.warning('auto-assign فشل لليد %s: %s', lead_id, e)


def _mark_leadgen(leadgen_id, status, **extra):
    """
    يحدّث حالة حدث ليد جاي من ميتا.

    ⚠️ الدالة دي كانت متعرّفة **جوّه الحلقة** وبتلتقط `leadgen_id`
    من المدى الخارجي. كانت شغّالة بالصدفة لأنها بتتنده في نفس
    الدورة — بس أي تأجيل (نقل لـthread، أو تجميع النداءات) كان
    هيخلّي كل الأحداث تتعلّم بآخر id في الدفعة.
    """
    with quiet('تحديث حالة حدث ميتا'):
        db.table('meta_leadgen_events').update({
            'status': status,
            'processed_at': datetime.utcnow().isoformat(),
            **extra,
        }).eq('leadgen_id', str(leadgen_id)).execute()


@bp.route('/api/meta/status', methods=['GET'])
@require_marketing
def meta_status():
    """
    الربط شغّال ولا لأ — **بالحقيقة مش بوجود المفاتيح**.

    ⚠️ «المفتاح موجود» مش معناه «الربط شغّال»: التوكن بيخلص،
    والصلاحيات بتتسحب، والحساب بيتغيّر. الفحص ده بينده ميتا
    فعلاً ويرجّع رسالتها بنصّها.
    """
    import meta_ads
    if not meta_ads.is_configured():
        # ⚠️ نفرّق بين «ناقص» و«قيمة قالب اتنسيت». التانية بتخدع
        # أي فحص بيسأل «موجود؟» — والفرق ده ضيّع وقت فعلاً.
        raw = os.getenv('META_ADS_TOKEN') or os.getenv('WHATSAPP_TOKEN') or ''
        if raw and not meta_ads.looks_real(raw):
            why = (f'التوكن قيمة وهمية من القالب (طوله {len(raw)} حرف) — '
                   'مش مفتاح حقيقي')
        else:
            why = 'META_ADS_TOKEN أو META_AD_ACCOUNT_ID مش متظبطين في .env'
        return success_response({'configured': False, 'ok': False, 'error': why})
    res = meta_ads.fetch_insights(days=7)
    return success_response({
        'configured': True, 'ok': res['ok'], 'error': res['error'],
        'campaigns_seen': len(res['campaigns']),
    })


@bp.route('/api/meta/sync', methods=['POST'])
@require_marketing
@audit_log('meta_ads_sync')
def meta_sync():
    """يسحب الصرف والظهور من ميتا ويحدّث الحملات المربوطة."""
    import meta_ads
    res = meta_ads.sync_to_db(db, days=30)
    if not res['ok']:
        return error_response(f"سحب أرقام ميتا فشل: {res['error']}", 502)
    msg = f"اتحدّثت {res['updated']} حملة"
    if res['unmatched']:
        msg += f" · و{len(res['unmatched'])} حملة على ميتا مش مربوطة عندك"
    return success_response(res, msg)


@bp.route('/api/meta/cost-per-lead', methods=['GET'])
@require_marketing
def meta_cost_per_lead():
    """
    الصرف مقابل الليدز **اللي وصلت النظام فعلاً**.

    مش رقم ليدز ميتا — ميتا بتعدّ الفورم، والنظام بيعدّ اللي
    وصل لمندوب. التاني هو اللي بتشتري بيه.
    """
    import meta_ads
    res = meta_ads.cost_per_lead(db, days=30)
    if not res['ok']:
        return error_response(res['error'], 500)
    return success_response(res)


@bp.route('/api/meta/leadgen-log', methods=['GET'])
@require_marketing
def meta_leadgen_log():
    """
    آخر أحداث ليدز ميتا وحالتها.

    ⚠️ ده المكان اللي بيقول لك **ليه ليد مجاش**. من غيره،
    «الإعلان شغّال ومفيش ليدز» سؤال مالوش إجابة.
    """
    try:
        rows = db.table('meta_leadgen_events').select(
            'leadgen_id, page_id, form_id, status, error, created_at, lead_id'
        ).order('created_at', desc=True).limit(100).execute().data or []
    except Exception as e:
        return error_response(f'تعذّر قراءة السجل: {e}', 500)
    counts = {}
    for r in rows:
        counts[r['status']] = counts.get(r['status'], 0) + 1
    return success_response({'events': rows, 'counts': counts})


@bp.route('/webhook/facebook', methods=['GET'])
def facebook_webhook_verify():
    """Facebook webhook verification (hub.mode=subscribe)."""
    mode = request.args.get('hub.mode')
    token = request.args.get('hub.verify_token')
    challenge = request.args.get('hub.challenge')
    if mode == 'subscribe' and token == FB_VERIFY_TOKEN:
        return Response(challenge, status=200, mimetype='text/plain')
    return Response('Forbidden', status=403)


@bp.route('/webhook/facebook', methods=['POST'])
def facebook_webhook_receive():
    """استقبال ليدز من Facebook Lead Ads (leadgen events)."""
    # التحقق من التوقيع — **إجباري**
    #
    # ⚠️ كان `if FB_APP_SECRET:` والتعليق مكتوب فيه «اختياري».
    # السر الناقص كان بيلغي التحقق بدل ما يقفل المسار، والمسار ده
    # بينشئ **ليدز** في الـCRM. من غير توقيع أي حد يحقن ليدز مزيفة
    # ويلوّث التوزيع والإحصائيات ونسب تحويل الحملات.
    #
    # ⚠️ التحقق طلع بره الـ`try` كمان: كان جوّاه، فأي استثناء وقته
    # كان بيروح للـ`except` تحت اللي بيرجّع رد **نجاح** لميتا.
    # يعني توقيع بيرمي = طلب بيعدّي. الحارس مايصحّش يبقى تحت
    # مظلة بتبلع الأخطاء.
    if not FB_APP_SECRET:
        logger.error('فيسبوك: FB_APP_SECRET مش متظبط — كل طلبات '
                     'الويبهوك مرفوضة. ظبّطه من إعدادات تطبيق ميتا '
                     '(Settings → Basic → App Secret).')
        return jsonify({'error': 'Webhook not configured'}), 403

    sig_header = request.headers.get('X-Hub-Signature-256', '')
    expected = 'sha256=' + hmac.new(
        FB_APP_SECRET.encode(), request.data, hashlib.sha256
    ).hexdigest()
    # ⚠️ المقارنة بالبايتات مش بالنص.
    # `hmac.compare_digest` بترمي TypeError على نص فيه محارف غير
    # ASCII. المهاجم بيتحكم في الهيدر ده بالكامل، فهيدر توقيع فيه
    # حرف عربي كان بيطلّع استثناء بدل رفض نضيف. أول ما التحقق كان
    # جوه الـ`try` تحت، الاستثناء ده كان بيتحوّل لرد **200** —
    # يعني هيدر مشوّه كان بيعدّي. بالبايتات، الطول المختلف بيرجّع
    # False عادي من غير أي استثناء.
    if not hmac.compare_digest(
            sig_header.encode('utf-8', 'replace'), expected.encode()):
        logger.error('فيسبوك: التوقيع مش مطابق — اتّرفض. '
                     'راجع FB_APP_SECRET (طوله دلوقتي %d)',
                     len(FB_APP_SECRET))
        return jsonify({'error': 'Invalid signature'}), 403

    try:
        payload = request.get_json(force=True)
        leads_created = 0

        for entry in payload.get('entry', []):
            page_id = str(entry.get('id', ''))
            for change in entry.get('changes', []):
                if change.get('field') != 'leadgen':
                    continue
                value = change.get('value', {})
                leadgen_id = value.get('leadgen_id')
                form_id = str(value.get('form_id', ''))

                # ابحث عن الحملة المرتبطة بهذا الـ Page + Form
                q = db.table('ad_campaigns').select('*').eq(
                    'facebook_page_id', page_id
                )
                if form_id:
                    q = q.eq('facebook_form_id', form_id)
                camp_result = q.limit(1).execute()

                # لو مفيش form_id match، جرب page_id بس
                if not camp_result.data and form_id:
                    camp_result = db.table('ad_campaigns').select('*').eq(
                        'facebook_page_id', page_id
                    ).is_('facebook_form_id', 'null').limit(1).execute()

                campaign = camp_result.data[0] if camp_result.data else None

                if not leadgen_id:
                    logger.warning('meta: حدث leadgen من غير leadgen_id — %r', value)
                    continue

                # ── ١. سجّل اللي وصل قبل أي معالجة ──
                # ⚠️ `leadgen_id` عمود UNIQUE. لو ميتا بعتت نفس
                # الحدث تاني (وبتعمل كده مع كل إعادة محاولة)،
                # الإدخال بيفشل هنا وبنعدّي — من غير ليد مكرر.
                try:
                    db.table('meta_leadgen_events').insert({
                        'leadgen_id': str(leadgen_id),
                        'page_id': page_id, 'form_id': form_id or None,
                        'raw': value, 'status': 'received',
                    }).execute()
                except Exception as dup:
                    logger.info('meta: الحدث %s وصل قبل كده — اتخطّى (%s)',
                                leadgen_id, dup)
                    continue

                # ── ٢. هات البيانات من Graph API ──
                lead_data = _fetch_facebook_lead(leadgen_id)
                if not lead_data:
                    # الليد وصل بس مقدرناش نجيب بياناته. **مش
                    # بيضيع** — متسجّل فوق ويقدر يتعالج تاني.
                    logger.error('meta: مقدرناش نجيب بيانات الليد %s '
                                 '(التوكن؟ الصلاحيات؟)', leadgen_id)
                    _mark_leadgen(leadgen_id, 'failed',
                                  error='Graph API مارجّعش بيانات')
                    continue

                phone = lead_data.get('phone', '')
                name = lead_data.get('name')
                email = lead_data.get('email')

                # ⚠️ الليد اللي مالوش تليفون كان بيتـ`continue` في
                # صمت. فورم ميتا ممكن تجمّع إيميل بس — فكنا بنرمي
                # عميل حقيقي ومحدش يعرف. دلوقتي بيتسجّل بحالته.
                if not phone and not email:
                    logger.warning('meta: الليد %s من غير تليفون ولا '
                                   'إيميل — الفورم بتجمّع إيه؟', leadgen_id)
                    _mark_leadgen(leadgen_id, 'no_contact', fetched=lead_data)
                    continue

                row = {
                    'phone': phone or None,
                    'phone_clean': re.sub(r'\D', '', phone) if phone else None,
                    'name': name,
                    'email': email,
                    'source': 'facebook_lead_ad',
                    'status': 'new',
                    'quality': 'warm',
                    'imported_from': f'fb_leadgen_{leadgen_id}',
                }
                # ليدز إعلانات فيسبوك تروح لموظف محدّد (محمد العدلي — المدير
                # الفعلي) بدل ما تفضل غير موزّعة. FB_LEADS_ASSIGN_TO = الـUUID
                # بتاعه. لو مش متظبّط، بتفضل غير موزّعة زي ما كانت.
                from fb_lead_sync import legacy_assignment_owner
                _fb_owner = legacy_assignment_owner()
                if _fb_owner:
                    row['assigned_to'] = _fb_owner

                if campaign:
                    row['ad_campaign_id'] = campaign['id']
                    row['utm_source'] = campaign.get('utm_source') or 'facebook'
                    row['utm_medium'] = campaign.get('utm_medium') or 'paid'
                    row['utm_campaign'] = campaign.get('utm_campaign') or campaign.get('name')
                    if campaign.get('project_id'):
                        row['project_id'] = campaign['project_id']

                try:
                    # نفس الشخص ممكن يملا فورمين إعلان. من غير الفحص ده
                    # بيتعمل ليدان وبيروحوا لمندوبين مختلفين — والعميل
                    # بياخد مكالمتين من نفس الشركة.
                    new_lead, was_created = upsert_lead(db, row)
                except Exception as ins:
                    logger.error('meta: فشل إنشاء الليد من %s: %s', leadgen_id, ins)
                    _mark_leadgen(leadgen_id, 'failed', fetched=lead_data,
                                  error=str(ins)[:500])
                    continue

                if not new_lead:
                    _mark_leadgen(leadgen_id, 'failed', fetched=lead_data,
                                  error='الإدخال رجع فاضي')
                    continue

                # ⚠️ العدّاد بيعدّ الجديد بس. لو عدّ المكرر كمان،
                # تقرير «كام ليد جابه الإعلان» بيبقى أكبر من الحقيقة
                # وتكلفة الليد بتطلع أرخص من اللي إنت دافعه فعلاً.
                if was_created:
                    leads_created += 1
                lead_id = new_lead['id']
                _mark_leadgen(leadgen_id, 'done', fetched=lead_data, lead_id=lead_id)

                if campaign:
                    with quiet('تحديث عدّاد الحملة'):
                        db.table('ad_campaigns').update({
                            'webhook_leads_count': (campaign.get('webhook_leads_count') or 0) + 1,
                            'updated_at': datetime.utcnow().isoformat(),
                        }).eq('id', campaign['id']).execute()

                # ⚠️ التوزيع بقى **دايماً**، مش لما `auto_assign`
                # تكون مفعّلة على الحملة بس. ليد إعلان مدفوع بيقعد
                # في البول محدش شايفه = فلوس اتصرفت على عميل محدش
                # كلّمه. والحملة أصلاً ممكن تكون مش متعرّفة هنا.
                _auto_assign_lead(lead_id)
                if was_created:
                    fire_webhooks('lead.created', new_lead)

        return jsonify({'status': 'ok', 'leads_created': leads_created}), 200
    except Exception as e:
        # ⚠️ **بنرد 200 حتى مع العطل.** ميتا بتعيد الإرسال على أي
        # رد مش 200، والإعادة مع عطل مستمر = نفس الحدث كذا مرة في
        # الساعة. اللي وصل متسجّل في `meta_leadgen_events` خلاص،
        # فالإعادة مش هتضيف حاجة — بس هتزوّد الضوضاء.
        logger.exception('meta webhook فشل: %s', e)
        return jsonify({'status': 'error', 'logged': True}), 200


def _fetch_facebook_lead(leadgen_id):
    """جلب بيانات الليد من Facebook Graph API باستخدام leadgen_id."""
    token = os.getenv('WHATSAPP_TOKEN') or os.getenv('FB_PAGE_ACCESS_TOKEN', '')
    if not token or not leadgen_id:
        return {}
    try:
        import requests as req_lib
        url = f"https://graph.facebook.com/v18.0/{leadgen_id}"
        resp = req_lib.get(url, params={'access_token': token}, timeout=10)
        if resp.status_code != 200:
            return {}
        data = resp.json()
        fields = {}
        for fd in data.get('field_data', []):
            name_key = fd.get('name', '').lower()
            val = fd.get('values', [''])[0] if fd.get('values') else ''
            if 'phone' in name_key or 'mobile' in name_key:
                fields['phone'] = val
            elif 'email' in name_key:
                fields['email'] = val
            elif 'name' in name_key:
                if 'full' in name_key or name_key == 'name':
                    fields['name'] = val
                elif 'first' in name_key:
                    fields['first_name'] = val
                elif 'last' in name_key:
                    fields['last_name'] = val
        # لو فيه first + last بس مفيش full name
        if not fields.get('name') and (fields.get('first_name') or fields.get('last_name')):
            fields['name'] = f"{fields.get('first_name', '')} {fields.get('last_name', '')}".strip()
        return fields
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (app.py:8254)', exc_info=True)
        return {}


def _ingest_campaign_leads(campaign, leads_list):
    """
    تسجيل ليدز حملة — المنطق المشترك بين الويب هوك وصفحة الهبوط.
    بيرجّع الليدز اللي اتعملت جديد بس (المكرر بيتدمج في الموجود).
    """
    created = []
    for item in leads_list:
        phone = (item.get('phone') or '').strip()
        if not phone:
            continue

        phone_clean = re.sub(r'\D', '', phone)

        row = {
            'phone': phone,
            'phone_clean': phone_clean,
            'name': item.get('name') or None,
            'email': item.get('email') or None,
            'source': item.get('source') or 'webhook',
            'quality': item.get('quality') or 'unknown',
            'status': 'new',
            'ad_campaign_id': campaign['id'],
            'utm_source': campaign.get('utm_source') or item.get('utm_source'),
            'utm_medium': campaign.get('utm_medium') or item.get('utm_medium'),
            'utm_campaign': campaign.get('utm_campaign') or item.get('utm_campaign'),
            'imported_from': f"webhook_{campaign['name']}",
        }
        # حملة ليها صاحب (إعلان الموظف نفسه) → العميل بتاعه هو
        if campaign.get('owner_employee_id'):
            row['assigned_to'] = campaign['owner_employee_id']
        # الملاحظات كانت مكتوبة في توثيق الويب هوك ومابتتحفظش.
        if item.get('notes'):
            row['notes'] = item['notes']
        if item.get('project_id'):
            row['project_id'] = item['project_id']
        elif campaign.get('project_id'):
            row['project_id'] = campaign['project_id']

        new_lead, was_created = upsert_lead(db, row)
        if new_lead and was_created:
            created.append(new_lead)

            if campaign.get('auto_assign') and not campaign.get('owner_employee_id'):
                _auto_assign_lead(new_lead['id'])

            fire_webhooks('lead.created', new_lead)

    # تحديث عداد الويب هوك
    if created:
        db.table('ad_campaigns').update({
            'webhook_leads_count': (campaign.get('webhook_leads_count') or 0) + len(created),
            'updated_at': datetime.utcnow().isoformat(),
        }).eq('id', campaign['id']).execute()
    return created


def _from_google_ads(body):
    """فورم إعلانات جوجل (Lead Form webhook) → شكل الليد العادي.

    جوجل بيبعت {user_column_data: [{column_id: FULL_NAME/PHONE_NUMBER/EMAIL/…, string_value}],
    google_key, is_test, campaign_id, form_id, gcl_id}. أي سؤال إضافي في الفورم بيتحفظ في الملاحظات.
    """
    cols = {}
    extra = []
    for c in body.get('user_column_data') or []:
        cid, val = str(c.get('column_id') or '').upper(), str(c.get('string_value') or '').strip()
        if not val:
            continue
        cols[cid] = val
        if cid not in ('FULL_NAME', 'FIRST_NAME', 'LAST_NAME', 'PHONE_NUMBER', 'EMAIL'):
            extra.append(f"{c.get('column_name') or cid}: {val}")
    name = cols.get('FULL_NAME') or ' '.join(x for x in (cols.get('FIRST_NAME'), cols.get('LAST_NAME')) if x)
    test = bool(body.get('is_test'))
    notes = ' · '.join(extra + [f"Google Ads campaign {body.get('campaign_id')} / form {body.get('form_id')}"])
    return {'phone': cols.get('PHONE_NUMBER', ''), 'email': cols.get('EMAIL'),
            'name': ('[اختبار جوجل] ' if test else '') + (name or 'عميل إعلان جوجل'),
            'source': 'google', 'notes': notes}


@bp.route('/webhook/lead/<campaign_id>', methods=['POST'])
def generic_webhook_lead(campaign_id):
    """
    Generic webhook — أي منصة تقدر تبعت ليدز.
    Auth: ?key=WEBHOOK_KEY (من ad_campaigns.webhook_key)

    POST body JSON:
    {
      "phone": "05XXXXXXXX",           (مطلوب)
      "name": "Ahmed",                  (اختياري)
      "email": "a@b.com",               (اختياري)
      "source": "google_ads",           (اختياري — default: webhook)
      "quality": "warm",                (اختياري — default: unknown)
      "notes": "Interested in...",       (اختياري)
      "project_id": "uuid"              (اختياري)
    }
    """
    # المسار ده مفتوح على النت وبيقبل مفتاح في الـquery — يعني
    # قابل للتخمين بالتكرار، ولكل محاولة استعلام على القاعدة.
    # @rate_limit مابينفعش هنا لأنه بيتطلّب تسجيل دخول، فالحد بالـIP.
    if not _ip_rate_ok('webhook_lead', max_per_min=60):
        return jsonify({'error': 'Too many requests'}), 429
    try:
        body = request.get_json(force=True, silent=True) or {}
        # Auth by webhook key — جوجل بيبعت المفتاح جوّه الجسم (google_key) مش في اللينك
        key = request.args.get('key', '') or (body.get('google_key') if isinstance(body, dict) else '') or ''
        if not key:
            return jsonify({'error': 'Missing key parameter'}), 401

        camp = db.table('ad_campaigns').select('*').eq(
            'id', campaign_id
        ).eq('webhook_key', key).limit(1).execute()

        if not camp.data:
            return jsonify({'error': 'Invalid campaign ID or key'}), 403

        campaign = camp.data[0]
        if isinstance(body, dict) and 'user_column_data' in body:
            body = _from_google_ads(body)

        # قبول ليد واحد أو مصفوفة ليدز
        leads_list = body if isinstance(body, list) else [body]
        created = _ingest_campaign_leads(campaign, leads_list)

        return jsonify({
            'status': 'ok',
            'leads_created': len(created),
            'leads': [{'id': ld['id'], 'phone': ld['phone']} for ld in created],
        }), 201 if created else 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@bp.route('/api/admin/ads/<ad_id>/webhook', methods=['POST'])
@require_marketing
@audit_log('webhook_key_generate')
def generate_webhook_key(ad_id):
    """توليد أو تجديد مفتاح الويب هوك لحملة إعلانية."""
    try:
        import secrets
        new_key = secrets.token_urlsafe(32)
        result = db.table('ad_campaigns').update({
            'webhook_key': new_key,
            'updated_at': datetime.utcnow().isoformat(),
        }).eq('id', ad_id).execute()
        if not result.data:
            return error_response('الحملة غير موجودة', 404)
        base_url = request.host_url.rstrip('/')
        return success_response({
            'webhook_key': new_key,
            'webhook_url': f"{base_url}/webhook/lead/{ad_id}?key={new_key}",
            'facebook_webhook_url': f"{base_url}/webhook/facebook",
        }, 'تم توليد مفتاح الويب هوك ✅')
    except Exception as e:
        return error_response(f"Webhook Key Error: {str(e)}", 500)


@bp.route('/api/admin/ads/<ad_id>/webhook', methods=['GET'])
@require_marketing
def get_webhook_info(ad_id):
    """عرض معلومات الويب هوك لحملة إعلانية."""
    try:
        camp = db.table('ad_campaigns').select(
            'id,name,webhook_key,facebook_page_id,facebook_form_id,auto_assign,webhook_leads_count'
        ).eq('id', ad_id).single().execute()
        if not camp.data:
            return error_response('الحملة غير موجودة', 404)
        base_url = request.host_url.rstrip('/')
        data = camp.data
        data['webhook_url'] = f"{base_url}/webhook/lead/{ad_id}?key={data.get('webhook_key', 'GENERATE_KEY_FIRST')}"
        data['facebook_webhook_url'] = f"{base_url}/webhook/facebook"
        return success_response(data)
    except Exception as e:
        return error_response(f"Webhook Info Error: {str(e)}", 500)


@bp.route('/api/admin/ads/<ad_id>/webhook', methods=['PATCH'])
@require_marketing
@audit_log('webhook_settings_update')
def update_webhook_settings(ad_id):
    """تحديث إعدادات الويب هوك (Facebook IDs, auto_assign)."""
    try:
        body = request.get_json() or {}
        updates = {}
        if 'facebook_page_id' in body:
            updates['facebook_page_id'] = body['facebook_page_id'] or None
        if 'facebook_form_id' in body:
            updates['facebook_form_id'] = body['facebook_form_id'] or None
        if 'auto_assign' in body:
            updates['auto_assign'] = bool(body['auto_assign'])
        if not updates:
            return error_response('لا توجد بيانات للتحديث', 400)
        updates['updated_at'] = datetime.utcnow().isoformat()
        result = db.table('ad_campaigns').update(updates).eq('id', ad_id).execute()
        if not result.data:
            return error_response('الحملة غير موجودة', 404)
        return success_response(result.data[0], 'تم تحديث إعدادات الويب هوك ✅')
    except Exception as e:
        return error_response(f"Webhook Settings Error: {str(e)}", 500)
