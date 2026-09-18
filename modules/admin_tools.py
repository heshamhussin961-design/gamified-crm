"""
أدوات الأدمن: محادثات البوت، طلبات التوظيف، إصدارات العملاء، المتصلين، ونصايح الذكاء

اتنقل من `app.py` ضمن تقسيم الملف (شوف `docs/SPLITTING_APP.md`).
المسارات **زي ما هي بالحرف** — الـBlueprint مسجّل من غير `url_prefix`،
فأي نداء في الواجهة أو تكامل خارجي مابيتأثرش.
"""
from datetime import datetime, timedelta

from flask import Blueprint, current_app, jsonify, request  # noqa: F401

from core import (
    _my_role,
    audit_log,
    cached_response,
    check_role,
    db,
    error_response,
    logger,
    quiet,
    rate_limit,
    require_auth,
    success_response,
)

bp = Blueprint('admin_tools', __name__)

@bp.route('/api/admin/bot/conversations', methods=['GET'])
@check_role(['admin', 'manager'])
@cached_response(ttl=10)
def admin_bot_conversations():
    """قائمة محادثات البوت (آخر ٥٠ محادثة)."""
    try:
        state = request.args.get('state')
        q = db.table('bot_conversations').select('*').order('last_message_at', desc=True).limit(50)
        if state:
            q = q.eq('state', state)
        r = q.execute()
        return jsonify({'conversations': r.data or []})
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/admin/bot/conversations/<conv_id>/messages', methods=['GET'])
@check_role(['admin', 'manager'])
def admin_bot_messages(conv_id):
    """رسائل محادثة محددة."""
    try:
        r = db.table('bot_messages').select('*').eq(
            'conversation_id', conv_id
        ).order('created_at', desc=False).execute()
        return jsonify({'messages': r.data or []})
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/admin/bot/conversations/<conv_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('bot_conversation_delete')
def admin_delete_bot_conversation(conv_id):
    """حذف محادثة بوت ورسائلها المرتبطة."""
    try:
        # Delete related messages first
        with quiet():
            db.table('bot_messages').delete().eq('conversation_id', conv_id).execute()

        db.table('bot_conversations').delete().eq('id', conv_id).execute()
        return success_response(None, 'تم حذف المحادثة بنجاح')
    except Exception as e:
        return error_response(f"Delete Bot Conversation Error: {str(e)}", 500)


@bp.route('/api/admin/bot/conversations/<conv_id>/reset', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('bot_conversation_reset')
def admin_reset_bot_conversation(conv_id):
    """تصفير محادثة بوت: نمسح الرسائل والحالة عشان نبدأ من نضيف ونختبر صح.
    العميل يرجع لخالد بحالة active وبيانات فاضية، من غير ما نمسح المحادثة نفسها."""
    try:
        with quiet():
            db.table('bot_messages').delete().eq('conversation_id', conv_id).execute()
        db.table('bot_conversations').update({
            'current_bot': 'khaled',
            'state': 'active',
            'customer_data': {},
            'handed_off_to': None,
            'handed_off_at': None,
            'handoff_summary': None,
        }).eq('id', conv_id).execute()
        return success_response(None, 'تم تصفير المحادثة — جاهزة لاختبار جديد')
    except Exception as e:
        return error_response(f"Reset Bot Conversation Error: {str(e)}", 500)


@bp.route('/api/admin/bot/conversations/delete-multiple', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('bot_conversations_bulk_delete')
def admin_delete_multiple_bot_conversations():
    """حذف جماعي لمحادثات البوت."""
    try:
        body = request.get_json() or {}
        conv_ids = body.get('ids', [])
        if not conv_ids:
            return error_response('يجب تحديد معرّفات للحذف', 400)

        # Delete related messages first
        with quiet():
            db.table('bot_messages').delete().in_('conversation_id', conv_ids).execute()

        db.table('bot_conversations').delete().in_('id', conv_ids).execute()
        return success_response(None, f'تم حذف {len(conv_ids)} من المحادثات بنجاح')
    except Exception as e:
        return error_response(f"Bot Conversations Bulk Delete Error: {str(e)}", 500)


@bp.route('/api/admin/job-applications', methods=['GET'])
@check_role(['admin', 'manager'])
@cached_response(ttl=10)
def admin_job_applications():
    """قائمة طلبات التوظيف من بوت سارة."""
    try:
        status = request.args.get('status')
        q = db.table('job_applications').select('*').order('created_at', desc=True).limit(100)
        if status:
            q = q.eq('status', status)
        r = q.execute()
        return jsonify({'applications': r.data or []})
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/admin/job-applications/<app_id>/status', methods=['PATCH'])
@check_role(['admin', 'manager'])
@audit_log('job_app_status_change', 'job_application')
def admin_change_job_status(app_id):
    """تعديل حالة متقدم وظيفة (مثلاً: قبول/رفض/تعيين)."""
    try:
        body = request.get_json() or {}
        new_status = (body.get('status') or '').strip()
        allowed = ['pending', 'screening', 'qualified', 'rejected', 'hired', 'archived']
        if new_status not in allowed:
            return error_response(f'حالة غير صحيحة. المسموح: {allowed}', 400)
        db.table('job_applications').update({
            'status': new_status,
            'updated_at': datetime.utcnow().isoformat(),
        }).eq('id', app_id).execute()
        return success_response(None, 'تم التحديث')
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/admin/job-applications/<app_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('job_app_delete', 'job_application')
def admin_delete_job_application(app_id):
    """حذف طلب توظيف فردي."""
    try:
        db.table('job_applications').delete().eq('id', app_id).execute()
        return success_response(None, 'تم حذف طلب التوظيف بنجاح')
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/admin/job-applications/delete-multiple', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('job_apps_bulk_delete', 'job_application')
def admin_delete_multiple_job_applications():
    """حذف عدة طلبات توظيف."""
    try:
        body = request.get_json() or {}
        app_ids = body.get('ids', [])
        if not app_ids:
            return error_response('يجب تحديد معرفات للحذف', 400)

        db.table('job_applications').delete().in_('id', app_ids).execute()
        return success_response(None, f'تم حذف {len(app_ids)} من طلبات التوظيف بنجاح')
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/admin/client-versions', methods=['GET'])
@check_role(['admin', 'manager'])
def admin_client_versions():
    """مين شايف آخر نسخة ومين لسه على تبويب قديم — للموظفين اللي
    فتحوا النظام في آخر ساعة."""
    try:
        # `asset` متسجّلة في جينجا من app.py — بناخدها من هناك بدل استيراد دائري
        current = current_app.jinja_env.globals['asset']('/static/js/app/01-config-supabase.js').split('?v=')[-1]
        cutoff = (datetime.utcnow() - timedelta(hours=1)).isoformat()
        rows = db.table('employees').select(
            'id, full_name, role, avatar_color, avatar_url, last_seen_at, client_build, client_build_at'
        ).gte('last_seen_at', cutoff).eq('is_active', True).order(
            'last_seen_at', desc=True).execute().data or []
        out = []
        for r in rows:
            out.append({**r, 'up_to_date': bool(r.get('client_build')) and r['client_build'] == current})
        return success_response({
            'current_build': current,
            'employees': out,
            'up_to_date': sum(1 for x in out if x['up_to_date']),
            'outdated': sum(1 for x in out if not x['up_to_date']),
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/admin/force-refresh', methods=['POST'])
@check_role(['admin'])
@audit_log('force_client_refresh', 'system')
def admin_force_refresh():
    """إجبار كل التبويبات المفتوحة على إعادة التحميل — الأدمن والأونر بس."""
    try:
        now = datetime.utcnow().isoformat()
        db.table('app_settings').upsert({
            'key': 'force_client_refresh',
            'value': {'at': now, 'by': str(request.user_id)},
            'updated_at': now,
            'updated_by': request.user_id,
        }).execute()
        return success_response({'force_at': now}, 'كل الأجهزة المفتوحة هتحدّث خلال دقيقة ✅')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/admin/online-users', methods=['GET'])
@require_auth
@cached_response(ttl=10)
def admin_online_users():
    """الموظفين الفاتحين السيستم في آخر 5 دقايق.

    ⚠️ من غير `@check_role`، كل موظف — مش الأدمن/المدير بس — بيقدر
    يشوف شريط "مين أونلاين". ده قرار متعمد من حسين: عايزها تبان لكل
    الفريق، مش أداة إدارية. بس الإيميل وحالة القفل معلومات إدارية —
    بتترجع للأدمن/المدير/الأونر بس، مش لكل حد بيسأل.
    """
    try:
        privileged = _my_role() in ('admin', 'manager', 'owner')
        cols = 'id, full_name, avatar_color, avatar_url, role, title, level, last_seen_at'
        if privileged:
            cols += ', email, is_locked'
        cutoff = (datetime.utcnow() - timedelta(minutes=5)).isoformat()
        r = db.table('employees').select(cols).gte(
            'last_seen_at', cutoff).order('last_seen_at', desc=True).execute()
        users = r.data or []
        # Filter out locked + add online status (active in last 2 min)
        now = datetime.utcnow()
        for u in users:
            try:
                ls = datetime.fromisoformat(u['last_seen_at'].replace('Z', '+00:00')).replace(tzinfo=None)
                u['minutes_ago'] = int((now - ls).total_seconds() / 60)
                u['is_active'] = u['minutes_ago'] < 2
            except Exception:
                u['minutes_ago'] = 99
                u['is_active'] = False
        return jsonify({'users': users, 'count': len(users), 'active_count': sum(1 for u in users if u.get('is_active'))})
    except Exception as e:
        return jsonify({'users': [], 'count': 0, 'active_count': 0, 'error': str(e)})


@bp.route('/api/ai/coach', methods=['GET'])
@rate_limit('ai_coach', max_per_min=20)
@require_auth
def ai_coach_tip():
    """نصيحة سريعة من AI بناء على بيانات الموظف الحالية (للعبة 3D)."""
    try:
        emp = db.table('employees').select(
            'full_name, level, total_xp, syb_coins, total_deals, total_leads, stamina, title'
        ).eq('id', request.user_id).single().execute().data or {}

        # Get recent activity (last 24h)
        since = (datetime.utcnow() - timedelta(hours=24)).isoformat()
        try:
            recent = db.table('actions_log').select('action, xp_earned').eq(
                'employee_id', request.user_id
            ).gte('created_at', since).execute().data or []
        except Exception:
            recent = []

        deals_today = sum(1 for a in recent if a.get('action') == 'deal_closed')
        msgs_today = sum(1 for a in recent if a.get('action') == 'whatsapp_sent')
        calls_today = sum(1 for a in recent if a.get('action') == 'call_made')

        # Build context for AI
        context = (
            f"اللاعب اسمه {emp.get('full_name','')} لقبه {emp.get('title','')}، "
            f"المستوى {emp.get('level',1)}، عدد الصفقات اليوم {deals_today}، "
            f"رسائل اليوم {msgs_today}، مكالمات اليوم {calls_today}، "
            f"رصيد العملات {emp.get('syb_coins',0)}، إجمالي الصفقات {emp.get('total_deals',0)}."
        )
        prompt = (
            f"{context}\n"
            "اقترح نصيحة قصيرة جداً (سطر واحد، أقل من 70 حرف، عربي) لتحفيز اللاعب أو "
            "تذكيره بحاجة مهمة بناء على أرقامه. لا تكتب مقدمات."
        )

        # Try OpenAI → fallback to canned tip
        tip = ''
        try:
            from ai_client import generate_text
            tip = (generate_text(prompt, max_tokens=80) or '').strip().strip('"').strip("'")
            if len(tip) > 140:
                tip = tip[:140] + '...'
        except Exception as e:
            logger.warning('AI coach failed: %s', e)

        # Fallback tips based on player state
        if not tip:
            tips = []
            if deals_today == 0:
                tips.append('لسه ماقفلتش صفقة اليوم — يلا 💪')
            if msgs_today < 5:
                tips.append('ابعت رسالة WhatsApp جديدة لليدز بتاعك')
            if calls_today < 3:
                tips.append('مكالمة سريعة بترفع XP — جرب الآن')
            if emp.get('stamina', 100) < 30:
                tips.append('طاقتك قليلة — روح غرفة الاستراحة ☕')
            if not tips:
                tips.append(f"أنت في {emp.get('title','نجم')}! استمر 🚀")
            import random as _r
            tip = _r.choice(tips)

        return jsonify({'tip': tip})
    except Exception as e:
        return jsonify({'tip': 'استمر في العمل! 💪', 'error': str(e)}), 200


@bp.route('/api/ai/npc-chat', methods=['POST'])
@rate_limit('ai_npc', max_per_min=30)
@require_auth
def ai_npc_chat():
    """محادثة مع زميل افتراضي (NPC) باستخدام OpenAI."""
    try:
        body = request.get_json() or {}
        user_msg = (body.get('message') or '').strip()[:500]
        npc_name = (body.get('npc_name') or 'زميل')[:30]
        if not user_msg:
            return jsonify({'reply': 'إيه عاوز؟ كلمني'}), 200

        prompt = (
            f"أنت {npc_name}، مندوب مبيعات شغّال في شركة AlSaeb CRM. ردك يكون قصير "
            f"(جملة أو اثنين)، عربي عامية مصرية، وشخصيتك ودودة ومتحمسة للشغل. "
            f"الزميل بيقولك: \"{user_msg}\""
        )
        reply = ''
        try:
            from ai_client import generate_text
            reply = (generate_text(prompt, max_tokens=120) or '').strip().strip('"').strip("'")
            if len(reply) > 240:
                reply = reply[:240] + '...'
        except Exception as e:
            logger.warning('NPC chat AI failed: %s', e)

        if not reply:
            replies = [
                'هلا، أنا شغال على ليد جديد 💪',
                'صفقاتك كام النهارده؟',
                'لازم نقفل أكتر صفقات الأسبوع ده',
                'العميل بتاع آخر مكالمة طلع كويس!',
                'تعال نشرب قهوة بعد ما تخلص الليد ده ☕',
            ]
            import random as _r
            reply = _r.choice(replies)

        return jsonify({'reply': reply}), 200
    except Exception as e:
        return jsonify({'reply': 'مش فاهم، قول تاني', 'error': str(e)}), 200
