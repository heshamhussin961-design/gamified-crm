"""
ملف الموظف + المستندات الشخصية

اتنقل من `app.py` ضمن تقسيم الملف (شوف `docs/SPLITTING_APP.md`).
المسارات **زي ما هي بالحرف** — الـBlueprint مسجّل من غير `url_prefix`،
فأي نداء في الواجهة أو تكامل خارجي مابيتأثرش.
"""
import json
import os
import re
from datetime import datetime, timedelta

from flask import (
    Blueprint,  # noqa: F401
    jsonify,
    request,
)

import storage_local
from core import (
    _PERSONAL_DOC_CATS,
    hidden_lead_owner_ids,
    _is_admin_user,
    _my_role,
    audit_log,
    cached_response,
    can_manage_accounts,
    can_see_marketing,
    check_role,
    db,
    error_response,
    invalidate_lang_cache,
    is_accounts_owner,
    logger,
    quiet,
    rate_limit,
    require_auth,
    send_push_to_employee,
    success_response,
    supabase,
)
from modules.files import sign_file_url

bp = Blueprint('profile', __name__)

# ═══════════════════════════════════════════════════════════════
# DOCUMENT ARCHIVE
# ═══════════════════════════════════════════════════════════════
#
# ⚠️ تنزيل المستندات مقصور على الأدمن والأونر بس — طلب حسين صراحةً.
# الرفع يفضل مفتوح لأي حد (مفيش مشكلة فيه). الأونر بياخد رابط التنزيل
# على طول، والأدمن لازم يطلب ويستنى موافقة أونر على المستند بالتحديد
# (`_DOWNLOAD_APPROVAL_TTL_H` ساعات صلاحية بعد الموافقة). أي دور تاني
# مايشوفش رابط تنزيل خالص، ولا يقدر يطلب واحد.
_DOWNLOAD_APPROVAL_TTL_H = 2

_UUID_RE = re.compile(
    r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-'
    r'[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
)

# حجم صفحة تقرير الموظفين. مربوط بـ`PGRST_DB_MAX_ROWS` في
# docker-compose.yml — لو اتغيّر هناك لازم يتغيّر هنا، وإلا الصفحة
# بترجع ناقصة والـloop بيقف بدري ويعدّ نص الليدز.
_REPORT_PAGE = int(os.getenv('REPORT_PAGE_SIZE', 10000))

@bp.route('/api/me', methods=['GET'])
@require_auth
@cached_response(ttl=10)
def get_profile():
    """بروفايل الموظف الحالي (يتخزن مؤقتاً 10 ثوانٍ لتخفيف الضغط)"""
    try:
        emp = db.table('employees').select('*').eq(
            'id', request.user_id
        ).single().execute()
    except Exception:
        return error_response('الموظف غير موجود', 404)

    # جيب المشتريات النشطة (الجدول ممكن مش موجود)
    purchases_data = []
    try:
        purchases = db.table('employee_purchases').select(
            '*, store_items(name, icon, item_type)'
        ).eq('employee_id', request.user_id).eq('is_active', True).execute()
        purchases_data = purchases.data
    except Exception:
        logger.debug('عطل مكتوم في app.py:2532', exc_info=True)

    # جيب عدد المهمات المعلقة
    pending_count = 0
    try:
        pending_quests = db.table('quests').select(
            'id', count='exact'
        ).eq('employee_id', request.user_id).eq('status', 'pending').execute()
        pending_count = pending_quests.count
    except Exception:
        logger.debug('عطل مكتوم في app.py:2542', exc_info=True)

    return jsonify({
        'employee': emp.data,
        'active_purchases': purchases_data,
        'pending_quests': pending_count,
        # ⚠️ الواجهة **لازم** تعرف ده من السيرفر مش تحسبه بنفسها.
        # الاستثناء بالشخص، والواجهة عندها الدور بس — فلو حسبته
        # محليًا هتقفل التسويق على محمد العدل رغم إنه مسموح له.
        # `accounts` بتتحسب في السيرفر عشان الواجهة ماتخمّنش:
        # الشرط إيميل **أو** دور، والواجهة عندها الدور بس.
        'perms': {'marketing': can_see_marketing(request.user_id),
                  # اتوسّعت للأدمن والمدير؛ `downloads` تحتها
                  # فضلت للأونر وحده عن قصد.
                  'accounts': can_manage_accounts(request.user_id),
                  'downloads': is_accounts_owner(request.user_id)},
    })


@bp.route('/api/me/language', methods=['POST'])
@require_auth
def set_my_language():
    """يحفظ لغة الواجهة اللي الموظف مختارها.

    ⚠️ ده **تفضيل** مش تعديل حساب، عشان كده مش داخل تحت قفل
    «الحسابات لحسين»: الموظف بيغيّر لغته هو بس، والقيمة الوحيدة
    المسموحة `ar` أو `en`.

    السيرفر محتاجها عشان الإشعارات — دي الحاجة الوحيدة اللي
    بتوصل للموظف من غير ما تعدّي على المتصفح.
    """
    lang = ((request.get_json(silent=True) or {}).get('lang') or '').strip().lower()
    if lang not in ('ar', 'en'):
        return error_response('اللغة لازم تكون ar أو en', 400)
    try:
        db.table('employees').update({'language': lang}).eq(
            'id', request.user_id).execute()
        invalidate_lang_cache(request.user_id)
        return success_response({'lang': lang})
    except Exception as e:
        return error_response(f'فشل حفظ اللغة: {e}', 500)


@bp.route('/api/me/push-token', methods=['POST'])
@require_auth
def register_push_token():
    body = request.get_json(silent=True) or {}
    tok = body.get('token')
    if not isinstance(tok, str) or not 10 <= len(tok) <= 4096 or re.search(r'\s', tok):
        return error_response('invalid token', 400)
    plat = body.get('platform', 'android')
    if plat not in ('android', 'ios'):
        return error_response('invalid platform', 400)
    try:
        existing = db.table('device_tokens').select('id').eq('token', tok).execute()
        if existing.data:
            db.table('device_tokens').update({'employee_id': request.user_id, 'platform': plat, 'updated_at': datetime.utcnow().isoformat()}).eq('token', tok).execute()
        else:
            db.table('device_tokens').insert({'employee_id': request.user_id, 'token': tok, 'platform': plat}).execute()
    except Exception:
        logger.warning('Mobile device registration failed', exc_info=True)
        return error_response('Device registration failed', 503)
    return success_response({'ok': True}, 'تم تسجيل الجهاز')


@bp.route('/api/me/push-token', methods=['DELETE'])
@require_auth
def unregister_push_token():
    tok = (request.get_json(silent=True) or {}).get('token')
    if not isinstance(tok, str) or not 10 <= len(tok) <= 4096:
        return error_response('invalid token', 400)
    try:
        db.table('device_tokens').delete().eq('employee_id', request.user_id).eq('token', tok).execute()
        db.table('push_subscriptions').delete().eq('employee_id', request.user_id).eq('device_token', tok).execute()
        return success_response({'ok': True})
    except Exception:
        logger.warning('Mobile device unsubscribe failed', exc_info=True)
        return error_response('Device unsubscribe failed', 503)


@bp.route('/api/me/push-test', methods=['POST'])
@require_auth
@rate_limit('mobile_push_test', max_per_min=3)
def test_my_push():
    """One selected device owned by the caller; accepted is not delivered."""
    tok = (request.get_json(silent=True) or {}).get('token')
    if not isinstance(tok, str) or not 10 <= len(tok) <= 4096:
        return error_response('invalid token', 400)
    try:
        owned = db.table('device_tokens').select('id').eq('employee_id', request.user_id).eq('token', tok).limit(1).execute()
        if not owned.data:
            return error_response('Device not registered to this account', 403)
        import firebase_client
        from core import lang_of
        english = lang_of(request.user_id) == 'en'
        result = firebase_client.send_push(tok, 'Al Saeb',
            'Notifications are connected. Tap to open your inbox.' if english else 'إشعارات الصائب متصلة اضغط لفتح إشعاراتك',
            {'url': '/notifications', 'employee_id': request.user_id, 'kind': 'self_test'})
        return success_response({'accepted': bool(result.get('ok')), 'delivery_confirmed': False,
                                 'provider_status': 'accepted' if result.get('ok') else 'failed'})
    except Exception:
        logger.warning('Mobile self-test failed', exc_info=True)
        return error_response('Push test could not be confirmed', 503)


@bp.route('/api/me/profile', methods=['PATCH'])
@require_auth
def update_my_profile():
    """الموظف يعدّل بياناته الشخصية هو بس: الاسم، الباسورد، والصورة.
    مفيش أي تعديل على موظفين تانيين من هنا — الـ user_id بييجي من التوكن."""
    try:
        body = request.get_json() or {}
        updates = {}

        # الاسم الكامل
        full_name = (body.get('full_name') or '').strip()
        if full_name:
            if len(full_name) < 2 or len(full_name) > 80:
                return error_response('الاسم لازم يكون بين 2 و 80 حرف', 400)
            updates['full_name'] = full_name

        # بيانات التواصل اللي بتظهر للعميل في العروض
        for _f in ('phone', 'whatsapp', 'work_email', 'job_title', 'brn_number'):
            if _f in body:
                _v = (body.get(_f) or '').strip()
                if len(_v) > 120:
                    return error_response('قيمة طويلة جداً', 400)
                updates[_f] = _v or None

        # الصورة الشخصية (data URL مضغوطة من المتصفح — بتتخزن في avatar_url)
        avatar = body.get('avatar')
        if avatar:
            if not isinstance(avatar, str) or not avatar.startswith('data:image/'):
                return error_response('صيغة الصورة غير صحيحة', 400)
            if len(avatar) > 400_000:
                return error_response('الصورة كبيرة — اختر صورة أصغر', 400)
            updates['avatar_url'] = avatar

        if updates:
            db.table('employees').update(updates).eq('id', request.user_id).execute()

        # تغيير الباسورد (عن طريق Supabase Auth Admin بالـ service key)
        password = body.get('password')
        if password:
            if len(password) < 6:
                return error_response('الباسورد لازم يكون 6 أحرف على الأقل', 400)
            try:
                supabase.auth.admin.update_user_by_id(
                    request.user_id, {'password': password}
                )
            except Exception as pe:
                return error_response(f'فشل تغيير الباسورد: {str(pe)}', 500)

        if not updates and not password:
            return error_response('مفيش بيانات للتحديث', 400)

        return success_response(
            {'updated': list(updates.keys()) + (['password'] if password else [])},
            'تم حفظ بياناتك بنجاح ✅')
    except Exception as e:
        return error_response(f'Profile Update Error: {str(e)}', 500)


@bp.route('/api/me/mode', methods=['PATCH'])
@require_auth
def toggle_professional_mode():
    """الموظف يبدّل بين الوضع الاحترافي ووضع اللعب"""
    try:
        body = request.get_json() or {}
        mode = bool(body.get('professional_mode', False))
        db.table('employees').update(
            {'professional_mode': mode}
        ).eq('id', request.user_id).execute()
        return success_response({'professional_mode': mode},
                                'تم التبديل للوضع الاحترافي ✅' if mode else 'تم التبديل لوضع اللعب 🎮')
    except Exception as e:
        if 'professional_mode' in str(e) and ('not find' in str(e) or 'does not exist' in str(e)):
            return success_response({'professional_mode': mode},
                                    'شغّل schema_complete.sql في Supabase لتفعيل هذه الميزة')
        return error_response(f"Mode Toggle Error: {str(e)}", 500)


@bp.route('/api/me/stats', methods=['GET'])
@require_auth
@cached_response(ttl=20)
def get_my_stats():
    """إحصائيات مفصلة للموظف (مخزن مؤقتاً 20 ثانية)"""
    days = int(request.args.get('days', 7))
    since = (datetime.utcnow() - timedelta(days=days)).isoformat()

    try:
        from modules.report_rows import iter_report_rows
        actions = list(iter_report_rows(lambda: db.table('actions_log').select(
            'action, xp_earned, coins_earned, created_at', count='exact'
        ).eq('employee_id', request.user_id).gte('created_at', since)))
    except Exception:
        return error_response('تعذر تحميل إحصائيات النشاط', 503)

    # حسب الإحصائيات
    stats = {
        'messages_sent': 0,
        'calls_made': 0,
        'deals_closed': 0,
        'meetings_booked': 0,
        'total_xp': 0,
        'total_coins': 0,
        'daily_breakdown': {}
    }

    for action in actions:
        stats['total_xp'] += action['xp_earned']
        stats['total_coins'] += action['coins_earned']

        if action['action'] == 'whatsapp_sent':
            stats['messages_sent'] += 1
        elif action['action'] == 'call_made':
            stats['calls_made'] += 1
        elif action['action'] == 'deal_closed':
            stats['deals_closed'] += 1
        elif action['action'] == 'meeting_booked':
            stats['meetings_booked'] += 1

        # التقسيم اليومي
        day = action['created_at'][:10]
        if day not in stats['daily_breakdown']:
            stats['daily_breakdown'][day] = {'xp': 0, 'actions': 0}
        stats['daily_breakdown'][day]['xp'] += action['xp_earned']
        stats['daily_breakdown'][day]['actions'] += 1

    return jsonify({'stats': stats, 'period_days': days})


def _gate_document_download(doc_row):
    """يوقّع رابط التنزيل بس لو مسموح، وإلا بيشيله ويحط علم بدل منه.

    بتتنده على كل صف مستند قبل ما يوصل للواجهة — في `/api/documents`
    و`/api/personal-records/*`. المكانين دول هما المصدر الوحيد لتوقيع
    الروابط في الكود كله (`sign_file_url` مالهاش نداء تالت)، فالبوابة
    هنا كافية من غير ما نلمس مسار تقديم الملفات نفسه.
    """
    raw_url = doc_row.get('file_url')
    if not raw_url:
        return
    role = _my_role()
    if role == 'owner':
        doc_row['file_url'] = sign_file_url(raw_url, uid=request.user_id)
        return
    doc_row['file_url'] = None
    if role != 'admin':
        return
    try:
        recent = db.table('workflows').select('responded_at').eq('type', 'document_download') \
            .eq('entity_id', doc_row.get('id')).eq('requested_by', request.user_id) \
            .eq('status', 'approved').order('responded_at', desc=True).limit(1).execute().data
        if recent and recent[0].get('responded_at'):
            approved_at = datetime.fromisoformat(recent[0]['responded_at'].replace('Z', '+00:00')).replace(tzinfo=None)
            if (datetime.utcnow() - approved_at).total_seconds() < _DOWNLOAD_APPROVAL_TTL_H * 3600:
                doc_row['file_url'] = sign_file_url(raw_url, uid=request.user_id)
                return
    except Exception:
        logger.debug('عطل مكتوم في فحص موافقة تنزيل مستند', exc_info=True)
    doc_row['download_locked'] = 'needs_owner_approval'


@bp.route('/api/documents/<doc_id>/request-download', methods=['POST'])
@check_role(['admin'])
@rate_limit('doc_download_request', max_per_min=20)
def request_document_download(doc_id):
    """الأدمن بيطلب تنزيل مستند بعينه — الأونر بس يقدر يوافق. الأونر
    نفسه مش محتاج المسار ده، رابطه بيتوقّع مباشرة في `/api/documents`."""
    try:
        doc = db.table('documents').select('id, file_url, file_name').eq(
            'id', doc_id).is_('deleted_at', 'null').single().execute().data
        if not doc:
            return error_response('المستند مش موجود', 404)

        recent = db.table('workflows').select('responded_at').eq('type', 'document_download') \
            .eq('entity_id', doc_id).eq('requested_by', request.user_id) \
            .eq('status', 'approved').order('responded_at', desc=True).limit(1).execute().data
        if recent and recent[0].get('responded_at'):
            approved_at = datetime.fromisoformat(recent[0]['responded_at'].replace('Z', '+00:00')).replace(tzinfo=None)
            if (datetime.utcnow() - approved_at).total_seconds() < _DOWNLOAD_APPROVAL_TTL_H * 3600:
                return success_response({'status': 'approved', 'file_url': sign_file_url(doc['file_url'], uid=request.user_id)})

        pending = db.table('workflows').select('id').eq('type', 'document_download') \
            .eq('entity_id', doc_id).eq('requested_by', request.user_id) \
            .eq('status', 'pending').limit(1).execute().data
        if pending:
            return success_response({'status': 'pending'}, 'الطلب لسه مستنّي موافقة الأونر ⏳')

        db.table('workflows').insert({
            'type': 'document_download', 'entity_type': 'document', 'entity_id': doc_id,
            'requested_by': request.user_id, 'status': 'pending',
            'notes': f"طلب تنزيل مستند: {doc.get('file_name') or doc_id}",
        }).execute()

        with quiet():
            me = db.table('employees').select('full_name').eq('id', request.user_id).single().execute().data or {}
            owners = db.table('employees').select('id').eq('role', 'owner').eq('is_active', True).execute().data or []
            for o in owners:
                db.table('activity_feed').insert({
                    'employee_id': o['id'], 'event_type': 'document_download_request',
                    'title': f"📄 {me.get('full_name', 'أدمن')} طلب تنزيل مستند: {doc.get('file_name') or ''}",
                    'message': '', 'icon': '📄', 'is_public': False,
                    'metadata': {'document_id': doc_id, 'requested_by': request.user_id},
                }).execute()
                send_push_to_employee(o['id'], '📄 طلب تنزيل مستند',
                                       f"{me.get('full_name', 'أدمن')} محتاج موافقتك على تنزيل مستند")

        return success_response({'status': 'pending'}, 'الطلب اتبعت لصاحب النظام للموافقة ✅')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/documents', methods=['GET'])
@require_auth
def list_documents():
    """قائمة المستندات (مع تصفية حسب entity_type + entity_id + category)."""
    try:
        # Page over visible documents only. Older clients still use limit alone.
        paged = 'page' in request.args or 'per_page' in request.args
        try:
            page = int(request.args.get('page', 1))
            size = min(int(request.args.get('per_page', request.args.get('limit', 100))), 500)
        except (ValueError, TypeError):
            return error_response('رقم الصفحة أو حجمها غير صحيح', 400)
        if page < 1 or size < 1:
            return error_response('رقم الصفحة أو حجمها غير صحيح', 400)
        skip = (page - 1) * size
        et = request.args.get('entity_type')
        eid = request.args.get('entity_id')
        cat = request.args.get('category')

        def read_page(offset):
            q = db.table('documents').select('*, employees(full_name)').is_('deleted_at', 'null').order('uploaded_at', desc=True)
            if et:
                q = q.eq('entity_type', et)
            if eid:
                q = q.eq('entity_id', eid)
            if cat:
                q = q.eq('category', cat)
            if paged:
                return q.order('id', desc=True).range(offset, offset + size - 1).execute()
            return q.limit(size).execute()

        def fingerprint(items):
            # Keep only bounded per-page comparisons for the skipped records.
            from hashlib import sha256
            import json
            return sha256(json.dumps(items, sort_keys=True, default=str).encode()).digest()

        offset = 0
        seen = set()
        selected = []
        pages = []
        while len(selected) < size:
            result = read_page(offset)
            if paged:
                pages.append((offset, fingerprint(result.data or [])))
            rows = result.data or []
            if not rows:
                break
            if paged:
                for row in rows:
                    key = row.get('id')
                    if key is None or key in seen:
                        return error_response('تغيّرت قائمة المستندات. أعد المحاولة.', 409)
                    seen.add(key)
                offset += len(rows)
            # 🔒 المستندات الشخصية (جواز/هوية/إقامة/شهادة راتب/عقد) — لصاحبها وللأدمن فقط
            if not _is_admin_user():
                uid = str(request.user_id)
                rows = [
                    d for d in rows
                    if not (d.get('entity_type') in ('employee', 'lead')
                            and d.get('category') in _PERSONAL_DOC_CATS
                            and not (d.get('entity_type') == 'employee' and str(d.get('entity_id')) == uid))
                ]

            # 🔒 المستندات الشخصية تظهر في صفحة الملف الشخصي بس — حتى للأدمن.
            # المكتبة العامة بتتفتح جنب صور العقارات وفي اجتماعات وعلى شاشة
            # مشاركة؛ جواز موظف مالوش لازمة يبان هناك. الوصول ليها من
            # /api/personal-records اللي بيطلب entity_id صريح.
            if not (eid and et in ('employee', 'lead')):
                rows = [
                    d for d in rows
                    if not (d.get('entity_type') in ('employee', 'lead')
                            and d.get('category') in _PERSONAL_DOC_CATS)
                ]
            hidden_prefix = min(skip, len(rows))
            skip -= hidden_prefix
            selected.extend(rows[hidden_prefix:hidden_prefix + size - len(selected)])
            if not paged:
                break
        # Verify offset stability before resolving owner names or signing any link.
        if len(pages) > 1:
            for start, original in pages:
                if fingerprint(read_page(start).data or []) != original:
                    return error_response('تغيّرت قائمة المستندات. أعد المحاولة.', 409)
        rows = selected
        # ── اسم صاحب الملف ──
        # ⚠️ بيتحسب **بعد** فلاتر الخصوصية فوق، على الصفوف اللي
        # فضلت بس. لو اتحسب قبلها، كنا هنجيب أسماء أصحاب ملفات
        # المستخدم مش مفروض يشوفها أصلاً.
        #
        # وملحوظة: `employees(full_name)` اللي في الـselect ده اسم
        # **اللي رفع** الملف، مش صاحبه. الاتنين بيختلفوا كتير —
        # الأدمن بيرفع مستندات لموظفين، فالكرت كان بيقول اسم
        # الأدمن على ملف بتاع حد تاني.
        _owner_name(rows)

        # التوقيع بيتحط **بعد** الفلترة — اللي اتشال من القائمة
        # مابياخدش رابط صالح، فمايقدرش يفتح الملف حتى لو خمّن المسار
        #
        # ⚠️ التنزيل الفعلي (مش مجرد الظهور في القايمة) مقصور على
        # الأدمن والأونر — طلب حسين صراحةً. الرفع يفضل مفتوح للكل.
        for d in rows:
            _gate_document_download(d)
        return jsonify({'documents': rows})
    except Exception as e:
        return error_response(str(e), 500)


def _owner_name(rows):
    """
    بيحط `owner_name` على كل صف — اسم الموظف أو الليد اللي الملف بتاعه.

    من غيره الأرشيف بيقول «👤 موظف» وبس، ومحدش يعرف أنهي موظف —
    فمكتبة فيها ٥٠٠ ملف بتبقى مالهاش لازمة.

    بيفشل **صامت للأسماء بس**: لو الاستعلام وقع، الملفات بتترجع
    من غير اسم بدل ما الصفحة كلها تقع. الاسم تحسين عرض، مش شرط
    للوصول للملف.
    """
    by_type = {}
    for d in rows:
        eid, et = d.get('entity_id'), d.get('entity_type')
        if eid and et in ('employee', 'lead'):
            by_type.setdefault(et, set()).add(eid)

    names = {}
    for et, table, col in (('employee', 'employees', 'full_name'),
                           ('lead', 'leads', 'name')):
        ids = by_type.get(et)
        if not ids:
            continue
        try:
            got = db.table(table).select(f'id, {col}').in_(
                'id', list(ids)).execute().data or []
            for r in got:
                names[(et, r['id'])] = r.get(col)
        except Exception as e:
            logger.warning('تعذّر جلب أسماء %s للأرشيف: %s', table, e)

    for d in rows:
        d['owner_name'] = names.get((d.get('entity_type'), d.get('entity_id')))


def _clean_uuid(raw):
    """
    خانة اختيارية بتتخزّن في عمود UUID.

    من غير الفحص ده أي نص (فاضي أو كلام عادي) بيوصل لـPostgreSQL
    وبيرجّع خطأ خام `22P02: invalid input syntax for type uuid`
    مالوش أي معنى للمستخدم. الفاضي → NULL، والغلط → ValueError
    برسالة عربية واضحة.
    """
    val = (raw or '').strip()
    if not val:
        return None
    if not _UUID_RE.match(val):
        raise ValueError(
            'خانة "ID المرتبط" لازم تكون UUID (زي '
            '123e4567-e89b-12d3-a456-426614174000) أو سيبها فاضية'
        )
    return val.lower()


@bp.route('/api/documents', methods=['POST'])
@require_auth
@rate_limit('doc_upload', max_per_min=20)
def upload_document_meta():
    """تسجيل مستند جديد. يقبل JSON (file_url جاهز) أو multipart/form-data (رفع فعلي)."""
    try:
        # Check if this is a file upload (multipart) or metadata-only (JSON)
        if request.content_type and 'multipart' in request.content_type:
            # --- Actual file upload to local storage ---
            f = request.files.get('file')
            if not f:
                return error_response('الملف مطلوب', 400)
            title = request.form.get('title', f.filename or 'بدون عنوان')
            entity_type = request.form.get('entity_type', 'general')
            if entity_type not in ('employee', 'lead', 'transaction', 'property', 'contract', 'general'):
                return error_response('entity_type غير صحيح', 400)
            try:
                entity_id = _clean_uuid(request.form.get('entity_id'))
            except ValueError as e:
                # قبل الحفظ على القرص — مفيش ملف يتيم لو الإدخال غلط
                return error_response(str(e), 400)
            try:
                file_info = storage_local.save_file(f, category='documents')
            except storage_local.UnsafeFileType as e:
                # رسالة واضحة للمستخدم بدل 500 مبهم
                return error_response(str(e), 400)
            record = {
                'title': title[:200],
                'description': (request.form.get('description') or '')[:1000] or None,
                'file_url': file_info['file_url'],
                'file_name': file_info['file_name'],
                'file_size': file_info['file_size'],
                'mime_type': file_info['mime_type'],
                'entity_type': entity_type,
                'entity_id': entity_id,
                'category': (request.form.get('category') or 'other')[:50],
                'tags': json.loads(request.form.get('tags', '[]')),
                'uploaded_by': request.user_id,
                'metadata': json.loads(request.form.get('metadata', '{}')),
            }
        else:
            # --- JSON metadata only (legacy: file_url already exists) ---
            body = request.get_json() or {}
            required = ['title', 'file_url', 'file_name', 'entity_type']
            for k in required:
                if not body.get(k):
                    return error_response(f'الحقل {k} مطلوب', 400)
            if body['entity_type'] not in ('employee', 'lead', 'transaction', 'property', 'contract', 'general'):
                return error_response('entity_type غير صحيح', 400)
            try:
                entity_id = _clean_uuid(body.get('entity_id'))
            except ValueError as e:
                return error_response(str(e), 400)
            record = {
                'title': body['title'][:200],
                'description': (body.get('description') or '')[:1000] or None,
                'file_url': body['file_url'],
                'file_name': body['file_name'][:255],
                'file_size': body.get('file_size'),
                'mime_type': (body.get('mime_type') or '')[:100] or None,
                'entity_type': body['entity_type'],
                'entity_id': entity_id,
                'category': (body.get('category') or 'other')[:50],
                'tags': body.get('tags') or [],
                'uploaded_by': request.user_id,
                'metadata': body.get('metadata') or {},
            }
        # 🔒 رفع مستند شخصي (جواز/هوية/إقامة/راتب/عقد) — الأدمن أو صاحبه فقط
        if (record.get('entity_type') in ('employee', 'lead')
                and record.get('category') in _PERSONAL_DOC_CATS
                and not _is_admin_user()
                and not (record.get('entity_type') == 'employee'
                         and str(record.get('entity_id')) == str(request.user_id))):
            return error_response('غير مصرّح برفع مستندات شخصية لغيرك', 403)

        r = db.table('documents').insert(record).execute()
        return success_response({'document': (r.data or [None])[0]}, 'تم رفع المستند')
    except ValueError as ve:
        return error_response(str(ve), 413)
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/documents/<doc_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@rate_limit('doc_delete', max_per_min=20)
@audit_log('document_deleted', 'document')
def delete_document(doc_id):
    """حذف مستند (soft delete)."""
    try:
        db.table('documents').update({
            'deleted_at': datetime.utcnow().isoformat()
        }).eq('id', doc_id).execute()
        return success_response(None, 'تم الحذف')
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/admin/employees/report', methods=['GET'])
@check_role(['admin', 'manager'])
# ⚠️ الكاش مش تحسين تجميلي — هو اللي بيمنع أسوأ حِمل في النظام.
#
# الشريط الجانبي في شاشة الليدز كان بينده المسار ده **كل ٥ ثواني**
# لكل أدمن/مدير فاتح النظام، والمسار كان بيسحب كل صفوف `leads`
# (صفحتين × ١٠٠٠٠ صف) ويعدّهم في بايثون. يعني ٢٠ ألف صف على الشبكة
# كل ٥ ثواني لكل مستخدم — والقاعدة بتقف، وكل الشاشات بتبقى بطيئة.
#
# اتصلّح على تلات مستويات مع بعض:
#   ١. الواجهة بقت تنده كل ٢٠ ثانية و**وهي ظاهرة بس**.
#   ٢. العدّ بقى `GROUP BY` في القاعدة (`employees_lead_report`).
#   ٣. الكاش ده بيجمّع طلبات الأجهزة/التبويبات المتعددة في نداء واحد.
@cached_response(ttl=20)
def employees_lead_report():
    """تقرير شامل: كل موظف وكام ليد أخد + توزيع الحالات + نشاطه."""
    try:
        emps = db.table('employees').select(
            'id, full_name, email, role, total_calls, total_messages, total_deals'
        ).eq('is_active', True).execute().data or []
        from collections import defaultdict
        agg = defaultdict(lambda: defaultdict(int))
        unassigned_n = 0

        # المسار السريع: التجميع بيتعمل في القاعدة ويرجّع عشرات الصفوف
        # بدل عشرات الآلاف. لو الـRPC لسه ماترحّلش (النشر بيسبق الترحيل)
        # بنقع على المسار القديم تحت من غير ما حاجة تكسر.
        aggregated = False
        try:
            rpc_rows = db.rpc('employees_lead_report', {}).execute().data
            # ⚠️ الفحص ده مش شكلي. RPC مش موجود بيرجّع شكل تاني خالص
            # (dict أو None) — والحلقة تحت كانت هتلف على مفاتيح الـdict
            # وترمي AttributeError جوّه `try`، فالسقوط للمسار القديم
            # كان بيتم بالصدفة مش بالتصميم.
            if not isinstance(rpc_rows, list):
                raise TypeError('employees_lead_report مرجّعش قايمة')
            for r in rpc_rows:
                aid = r.get('assigned_to')
                cnt = int(r.get('n') or 0)
                if not aid:
                    unassigned_n += cnt
                    continue
                agg[aid]['total'] += cnt
                agg[aid][r.get('status') or 'new'] += cnt
            aggregated = True
        except Exception:
            logger.warning('employees_lead_report RPC مش متاح — رجعنا للعدّ في التطبيق',
                           exc_info=True)

        page = 0
        while not aggregated:
            # ⚠️ `is_active` كان ناقص — فالتقرير كان بيعدّ النسخ المدموجة
            # المعطّلة كمان. النتيجة إن الشريط الجانبي بيقول ٥ ليدز وشاشة
            # الليدز نفسها بتقول ٢ على نفس الصفحة. رقمين متعارضين قدام
            # المستخدم أسوأ من رقم واحد ناقص.
            # الصفحة كانت ١٠٠٠ — يعني ١١ ذهاب وعودة لـ١٠,٤٨٦ ليد،
            # والمسار ده بيتنده كل ما تتفتح شاشة الليدز. PostgREST
            # مضبوط على `PGRST_DB_MAX_ROWS=10000` (شوف docker-compose)
            # فـ١٠,٠٠٠ هو أكبر صفحة مسموحة، ومعاها بقت ذهابين بس.
            rows = db.table('leads').select('assigned_to, status').eq(
                'is_active', True).range(
                page * _REPORT_PAGE, page * _REPORT_PAGE + _REPORT_PAGE - 1
            ).execute().data or []
            for l in rows:
                aid = l.get('assigned_to')
                if not aid:
                    # ⚠️ كان `continue` مجرّد — فـ`agg[None]` مكانش بيتكوّن
                    # أبداً، والرد تحت بيقرا `agg.get(None)` فبيرجّع **صفر
                    # دايماً**. عدّاد الأرشيف في شريط الليدز كان مستحيل
                    # يطلع رقم غير صفر — مقياس مكسور من ناحية البناء
                    # نفسها، مش قيمة غلط.
                    unassigned_n += 1
                    continue
                agg[aid]['total'] += 1
                agg[aid][l.get('status') or 'new'] += 1
            if len(rows) < _REPORT_PAGE:
                break
            page += 1
            if page > 100:
                break
        report = []
        for e in emps:
            a = agg.get(e['id'], {})
            report.append({
                'id': e['id'], 'name': e.get('full_name') or e.get('email'), 'role': e.get('role'),
                'total_leads': a.get('total', 0),
                'by_status': {k: v for k, v in a.items() if k != 'total'},
                'calls': e.get('total_calls', 0), 'messages': e.get('total_messages', 0), 'deals': e.get('total_deals', 0),
            })
        report.sort(key=lambda x: x['total_leads'], reverse=True)
        return success_response({'report': report, 'unassigned': unassigned_n})
    except Exception as e:
        return error_response(f'فشل التقرير: {str(e)}', 500)


@bp.route('/api/admin/employees/<user_id>/profile', methods=['GET'])
@require_auth
@cached_response(ttl=20)
def admin_employee_profile(user_id):
    """بروفايل تفصيلي لموظف — بيانات أساسية + إحصائيات + شارات + آخر النشاطات.

    المسار اسمه admin بس كان محميّ بـ@require_auth بس — أي موظف كان
    يقدر يقرا بروفايل أي زميل (آخر ليداته وإيميله ونشاطه). الواجهة
    مابتفتحوش غير من شاشات الأدمن والمدير، فالتقييد مش بيغيّر أي
    استخدام قايم. الموظف لسه بيشوف بروفايله هو.
    (الكاش per-user — شوف cached_response — فالرفض مابيتخزّنش لغيره.)
    """
    if _my_role() not in ('admin', 'manager', 'owner') and str(user_id) != str(request.user_id):
        return error_response('البروفايل ده مش متاح ليك', 403)
    try:
        # Basic employee info
        emp = db.table('employees').select(
            'id, email, full_name, avatar_color, role, level, title, total_xp, current_xp, '
            'syb_coins, total_deals, total_leads, total_messages, total_calls, '
            'is_active, is_locked, daily_streak, stamina, last_seen_at, created_at'
        ).eq('id', user_id).single().execute()
        emp_data = emp.data
        if not emp_data:
            return error_response('الموظف غير موجود', 404)

        # Last 30 days stats
        since = (datetime.utcnow() - timedelta(days=30)).isoformat()
        actions = db.table('actions_log').select('action, xp_earned, coins_earned, created_at').eq(
            'employee_id', user_id
        ).gte('created_at', since).execute()
        action_rows = actions.data or []
        stats_30d = {
            'messages_sent': sum(1 for a in action_rows if a.get('action') == 'whatsapp_sent'),
            'calls_made': sum(1 for a in action_rows if a.get('action') == 'call_made'),
            'deals_closed': sum(1 for a in action_rows if a.get('action') == 'deal_closed'),
            'meetings_booked': sum(1 for a in action_rows if a.get('action') == 'meeting_booked'),
            'total_xp_30d': sum(a.get('xp_earned', 0) for a in action_rows),
            'total_actions': len(action_rows),
        }

        # Daily breakdown for last 14 days
        daily = {}
        for a in action_rows:
            day = (a.get('created_at') or '')[:10]
            if not day:
                continue
            if day not in daily:
                daily[day] = {'xp': 0, 'actions': 0, 'deals': 0}
            daily[day]['xp'] += a.get('xp_earned', 0)
            daily[day]['actions'] += 1
            if a.get('action') == 'deal_closed':
                daily[day]['deals'] += 1

        # الشارات المكتسبة — الجدول الصحيح user_badges (كان employee_badges الغلط
        # فالشارات كانت بترجع فاضية دايمًا في بروفايل الموظف)
        badges = []
        with quiet():
            b = db.table('user_badges').select(
                'badge_id, earned_at, badges:badge_id(name, description, icon, tier)'
            ).eq('user_id', user_id).execute()
            badges = b.data or []

        # Active leads count
        active_leads = 0
        try:
            r = db.table('leads').select('id', count='exact').eq(
                'assigned_to', user_id
            ).in_('status', ['new', 'contacted', 'interested', 'meeting_set', 'negotiation']).execute()
            active_leads = r.count or 0
        except Exception:
            logger.debug('عطل مكتوم في app.py:2980', exc_info=True)

        # Recent leads (5 most recently updated)
        recent_leads = []
        try:
            # عضو فريق خاص: عملاؤه مايتعرضوش لغير المالك (العدد فوق مش سر).
            if str(user_id) in hidden_lead_owner_ids(request.user_id):
                raise PermissionError('private team')
            r = db.table('leads').select('id, name, phone, status, updated_at').eq(
                'assigned_to', user_id
            ).order('updated_at', desc=True).limit(5).execute()
            recent_leads = r.data or []
        except Exception:
            logger.debug('عطل مكتوم في app.py:2990', exc_info=True)

        # Current rank
        rank_info = {'rank': None, 'total_employees': 0}
        try:
            ranked = db.rpc('get_leaderboard_rank', {'p_employee_id': user_id}).execute()
            if ranked.data:
                rank_info = ranked.data if isinstance(ranked.data, dict) else {'rank': ranked.data}
        except Exception:
            # Fallback: count manually
            try:
                all_emps = db.table('employees').select('id, total_xp').eq('is_active', True).execute().data or []
                sorted_emps = sorted(all_emps, key=lambda e: e.get('total_xp', 0), reverse=True)
                for idx, e in enumerate(sorted_emps):
                    if e['id'] == user_id:
                        rank_info = {'rank': idx + 1, 'total_employees': len(sorted_emps)}
                        break
            except Exception:
                logger.debug('عطل مكتوم في app.py:3008', exc_info=True)

        # ملاحظات الموظف (آخر 50) مع اسم الليد
        notes = []
        try:
            nr = db.table('lead_notes').select(
                'id, note_text, created_at, lead_id, leads:lead_id(name, phone)'
            ).eq('employee_id', user_id).order('created_at', desc=True).limit(50).execute()
            notes = nr.data or []
        except Exception:
            try:
                nr = db.table('lead_notes').select('id, note_text, created_at, lead_id').eq('employee_id', user_id).order('created_at', desc=True).limit(50).execute()
                notes = nr.data or []
            except Exception:
                notes = []

        # سجل إرجاع الليدز لهذا الموظف
        returns = []
        try:
            rr = db.table('lead_return_log').select('id, lead_id, returned_at, reason, returned_by').eq('employee_id', user_id).order('returned_at', desc=True).limit(100).execute()
            returns = rr.data or []
        except Exception:
            returns = []

        # تقييم تلقائي (نجوم 1-5) بناءً على الأداء آخر 30 يوم
        _deals = stats_30d.get('deals_closed', 0)
        _meet = stats_30d.get('meetings_booked', 0)
        _calls = stats_30d.get('calls_made', 0)
        _msgs = stats_30d.get('messages_sent', 0)
        _ret = len(returns)
        _score = _deals * 25 + _meet * 10 + _calls * 1.5 + _msgs * 0.5 - _ret * 8
        if _score >= 120:
            _stars, _label = 5, 'ممتاز'
        elif _score >= 70:
            _stars, _label = 4, 'جيد جداً'
        elif _score >= 35:
            _stars, _label = 3, 'جيد'
        elif _score >= 12:
            _stars, _label = 2, 'مقبول'
        else:
            _stars, _label = 1, 'يحتاج تحسين'
        rating = {'stars': _stars, 'label': _label, 'score': round(_score)}

        return jsonify({
            'employee': emp_data,
            'stats_30d': stats_30d,
            'daily_breakdown': daily,
            'badges': badges,
            'active_leads_count': active_leads,
            'recent_leads': recent_leads,
            'rank': rank_info,
            'notes': notes,
            'returns': returns,
            'return_count': len(returns),
            'rating': rating,
        })
    except Exception as e:
        return error_response(f'فشل التحميل: {str(e)}', 500)
