"""
modules/offers.py — اتفصلت من app.py.

الأقسام المنقولة:
  • SALES OFFERS (عروض العقارات)

مفيش أي تغيير في السلوك — نفس المسارات ونفس الردود.
"""

from datetime import datetime
import contextlib
import io
import os
import re
import secrets

import wa_gateway
import whatsapp_client

from flask import Blueprint, render_template, request, send_file

from core import (
    send_email,
    send_push_to_employee,
    _ip_rate_ok,
    db,
    success_response,
    error_response,
    require_auth,
    check_role,
    audit_log,
)

bp = Blueprint('offers', __name__)

# ==================== SALES OFFERS (عروض العقارات) ====================

def _notify_employee(employee_id, title, message='', icon='🔔', metadata=None):
    """إشعار عام للموظف: صف في activity_feed + Web Push."""
    if not employee_id:
        return
    with contextlib.suppress(Exception):
        db.table('activity_feed').insert({
            'employee_id': employee_id,
            'event_type': 'offer',
            'title': title,
            'message': message or '',
            'icon': icon,
            'is_public': False,
            'metadata': metadata or {},
        }).execute()
    with contextlib.suppress(Exception):
        send_push_to_employee(employee_id, title, message or '')


def _company_info():
    """بيانات الشركة اللي بتظهر في العروض — من .env مع قيم افتراضية."""
    return {
        'name': os.getenv('COMPANY_NAME', 'AL SAEB Real Estate'),
        'phone': os.getenv('COMPANY_PHONE', ''),
        'email': os.getenv('COMPANY_EMAIL', ''),
        'address': os.getenv('COMPANY_ADDRESS', ''),
        'website': os.getenv('COMPANY_WEBSITE', ''),
        'license': os.getenv('COMPANY_LICENSE', ''),
    }


def _offer_public_url(token):
    base = os.getenv('PUBLIC_BASE_URL', '').rstrip('/') or request.host_url.rstrip('/')
    return f'{base}/offer/{token}'


def _listing_snapshot(row):
    """لقطة مختصرة من العقار عشان العرض ما يتأثرش لو العقار اتعدّل بعدين."""
    keys = ('id', 'title', 'description', 'property_type', 'listing_type', 'price', 'currency',
            'area_sqft', 'bedrooms', 'bathrooms', 'location', 'city', 'district', 'building_name',
            'images', 'features', 'permit_number', 'reference_number', 'floor_number',
            'parking_spots', 'furnished', 'view_type', 'lat', 'lng')
    return {k: row.get(k) for k in keys if row.get(k) is not None}


def _offplan_snapshot(row):
    keys = ('id', 'name', 'developer', 'location', 'city', 'handover_date', 'price_from',
            'price_to', 'description', 'images', 'brochure_url', 'payment_plan', 'amenities')
    return {k: row.get(k) for k in keys if row.get(k) is not None}


@bp.route('/api/offers', methods=['GET'])
@require_auth
def list_offers():
    """عروضي (أو كل العروض للأدمن/المدير)."""
    try:
        role = (db.table('employees').select('role').eq(
            'id', request.user_id).single().execute().data or {}).get('role')
        q = db.table('offers').select(
            '*, leads(name, phone), agents:employees!offers_agent_id_fkey(full_name)'
        ).order('created_at', desc=True).limit(300)
        if role not in ('admin', 'manager', 'owner'):
            q = q.eq('agent_id', request.user_id)
        if request.args.get('status'):
            q = q.eq('status', request.args['status'])
        if request.args.get('lead_id'):
            q = q.eq('lead_id', request.args['lead_id'])
        rows = q.execute().data or []
        stats = {}
        if rows:
            with contextlib.suppress(Exception):
                for it in (db.table('offer_items').select(
                        'offer_id, client_response, snapshot').in_(
                        'offer_id', [r['id'] for r in rows]).execute().data or []):
                    s = stats.setdefault(it['offer_id'],
                                         {'total': 0, 'interested': 0, 'rejected': 0, 'titles': []})
                    s['total'] += 1
                    if it.get('client_response') == 'interested':
                        s['interested'] += 1
                        snap = it.get('snapshot') or {}
                        s['titles'].append(snap.get('title') or snap.get('name') or 'عقار')
                    elif it.get('client_response') == 'rejected':
                        s['rejected'] += 1
        for r in rows:
            s = stats.get(r['id'], {'total': 0, 'interested': 0, 'rejected': 0, 'titles': []})
            r['public_url'] = _offer_public_url(r['token'])
            r['items_count'] = s['total']
            r['interested_count'] = s['interested']
            r['rejected_count'] = s['rejected']
            r['interested_titles'] = s['titles'][:4]
        return success_response({'offers': rows})
    except Exception:
        return success_response({'offers': []})


@bp.route('/api/offers', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('create_offer', 'offer')
def create_offer():
    """إنشاء عرض عقاري لمجموعة عقارات."""
    try:
        body = request.get_json() or {}
        listing_ids = body.get('listing_ids') or []
        offplan_ids = body.get('offplan_ids') or []
        if not listing_ids and not offplan_ids:
            return error_response('اختر عقار واحد على الأقل', 400)

        client_name = body.get('client_name')
        client_phone = body.get('client_phone')
        client_email = body.get('client_email')
        lead_id = body.get('lead_id')
        if lead_id and not (client_name and client_phone):
            with contextlib.suppress(Exception):
                ld = db.table('leads').select('name, phone, email').eq(
                    'id', lead_id).single().execute().data or {}
                client_name = client_name or ld.get('name')
                client_phone = client_phone or ld.get('phone')
                client_email = client_email or ld.get('email')

        token = secrets.token_urlsafe(12)
        row = {
            'token': token,
            'title': body.get('title') or 'عرض عقاري',
            'lead_id': lead_id,
            'agent_id': request.user_id,
            'client_name': client_name,
            'client_phone': client_phone,
            'client_email': client_email,
            'note': body.get('note'),
            'discount_pct': body.get('discount_pct') or 0,
            'discount_note': body.get('discount_note'),
            'payment_plan': body.get('payment_plan') or [],
            'valid_until': body.get('valid_until'),
            'status': 'draft',
        }
        row = {k: v for k, v in row.items() if v is not None}
        offer = (db.table('offers').insert(row).execute().data or [{}])[0]
        oid = offer.get('id')

        items = []
        order = 0
        if listing_ids:
            rows = db.table('listings').select('*').in_('id', listing_ids).execute().data or []
            by_id = {r['id']: r for r in rows}
            for lid in listing_ids:
                r = by_id.get(lid)
                if not r:
                    continue
                items.append({'offer_id': oid, 'listing_id': lid,
                              'snapshot': _listing_snapshot(r), 'sort_order': order})
                order += 1
        if offplan_ids:
            rows = db.table('offplan_projects').select('*').in_('id', offplan_ids).execute().data or []
            by_id = {r['id']: r for r in rows}
            for pid in offplan_ids:
                r = by_id.get(pid)
                if not r:
                    continue
                items.append({'offer_id': oid, 'offplan_id': pid,
                              'snapshot': _offplan_snapshot(r), 'sort_order': order})
                order += 1
        if items:
            db.table('offer_items').insert(items).execute()

        offer['public_url'] = _offer_public_url(token)
        return success_response({'offer': offer}, 'تم إنشاء العرض', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/offers/<offer_id>', methods=['GET'])
@require_auth
def get_offer(offer_id):
    try:
        o = db.table('offers').select(
            '*, leads(name, phone), agents:employees!offers_agent_id_fkey(full_name, email)'
        ).eq('id', offer_id).single().execute().data or {}
        o['items'] = db.table('offer_items').select('*').eq(
            'offer_id', offer_id).order('sort_order').execute().data or []
        o['public_url'] = _offer_public_url(o.get('token', ''))
        return success_response({'offer': o})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 404)


@bp.route('/api/offers/<offer_id>', methods=['DELETE'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('delete_offer', 'offer')
def delete_offer(offer_id):
    try:
        db.table('offers').delete().eq('id', offer_id).execute()
        return success_response({}, 'تم حذف العرض')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/offers/<offer_id>/send', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('send_offer', 'offer')
def send_offer(offer_id):
    """إرسال العرض للعميل — واتساب و/أو إيميل. الرد بيرجّع اللينك للنسخ."""
    try:
        body = request.get_json() or {}
        channels = body.get('channels') or ['link']
        o = db.table('offers').select('*').eq('id', offer_id).single().execute().data or {}
        if not o:
            return error_response('العرض غير موجود', 404)
        url = _offer_public_url(o['token'])
        title = o.get('title') or 'عرض عقاري'
        name = o.get('client_name') or ''
        msg = f"مرحباً {name}\n\n{title}\n\nتقدر تشوف العرض من هنا:\n{url}"
        if o.get('valid_until'):
            msg += f"\n\n⏳ العرض ساري حتى {o['valid_until']}"

        sent = []
        if 'whatsapp' in channels and o.get('client_phone'):
            phone = re.sub(r'\D', '', o['client_phone'])
            ok = False
            with contextlib.suppress(Exception):
                acc = db.table('wa_accounts').select('id').eq(
                    'status', 'connected').limit(1).execute().data
                if acc:
                    wa_gateway.send_message(acc[0]['id'], phone, msg)
                    ok = True
            if not ok:
                with contextlib.suppress(Exception):
                    r = whatsapp_client.send_text(phone, msg)
                    ok = bool(r and r.get('ok'))
            if ok:
                sent.append('whatsapp')

        if 'email' in channels and o.get('client_email'):
            html = (f"<div dir='rtl' style='font-family:Tahoma,Arial'>"
                    f"<p>مرحباً {name}</p><p>{title}</p>"
                    f"<p><a href='{url}' style='background:#2563EB;color:#fff;padding:10px 18px;"
                    f"border-radius:8px;text-decoration:none'>اعرض العقارات</a></p>"
                    f"<p style='color:#666;font-size:12px'>{url}</p></div>")
            send_email(o['client_email'], title, html)
            sent.append('email')

        db.table('offers').update({
            'status': 'sent',
            'sent_at': datetime.utcnow().isoformat(),
            'sent_via': ','.join(sent) if sent else 'link',
            'updated_at': datetime.utcnow().isoformat(),
        }).eq('id', offer_id).execute()

        return success_response({'sent': sent, 'public_url': url}, 'تم إرسال العرض')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


# ── العام: صفحة العرض + بياناتها + رد العميل (بدون تسجيل دخول) ──
@bp.route('/offer/<token>')
def public_offer_page(token):
    return render_template('offer.html', token=token)


@bp.route('/api/public/offer/<token>', methods=['GET'])
def public_offer_data(token):
    """بيانات العرض للعميل — بدون توثيق، بالتوكن السري فقط."""
    try:
        from datetime import date
        o = db.table('offers').select('*').eq('token', token).single().execute().data
        if not o:
            return error_response('العرض غير موجود', 404)

        expired = bool(o.get('valid_until')) and str(o['valid_until']) < date.today().isoformat()
        items = db.table('offer_items').select('*').eq(
            'offer_id', o['id']).order('sort_order').execute().data or []

        agent = {}
        if o.get('agent_id'):
            try:
                agent = db.table('employees').select(
                    'full_name, phone, whatsapp, email, work_email, job_title, brn_number, avatar_url'
                ).eq('id', o['agent_id']).single().execute().data or {}
            except Exception:
                # fallback لو الأعمدة الجديدة لسه مش مترحّلة
                with contextlib.suppress(Exception):
                    agent = db.table('employees').select(
                        'full_name, email, avatar_url').eq(
                        'id', o['agent_id']).single().execute().data or {}

        # تتبّع الفتح — أول فتح يبعت إشعار للموظف
        now = datetime.utcnow().isoformat()
        upd = {'last_viewed_at': now, 'view_count': (o.get('view_count') or 0) + 1}
        if not o.get('first_viewed_at'):
            upd['first_viewed_at'] = now
            if o.get('status') in ('sent', 'draft'):
                upd['status'] = 'viewed'
            with contextlib.suppress(Exception):
                _notify_employee(o['agent_id'],
                                 'العميل فتح العرض 👀',
                                 f"{o.get('client_name') or 'العميل'} فتح العرض: {o.get('title') or ''}")
        with contextlib.suppress(Exception):
            db.table('offers').update(upd).eq('id', o['id']).execute()

        return success_response({
            'offer': {
                'title': o.get('title'), 'note': o.get('note'),
                'client_name': o.get('client_name'),
                'discount_pct': o.get('discount_pct'), 'discount_note': o.get('discount_note'),
                'payment_plan': o.get('payment_plan') or [],
                'valid_until': o.get('valid_until'), 'expired': expired,
                'created_at': o.get('created_at'),
            },
            'items': [{
                'id': it['id'], 'snapshot': it.get('snapshot') or {},
                'custom_price': it.get('custom_price'),
                'client_response': it.get('client_response'),
                'is_offplan': bool(it.get('offplan_id')),
            } for it in items],
            'agent': agent,
            'company': _company_info(),
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/public/offer/<token>/respond', methods=['POST'])
def public_offer_respond(token):
    """رد العميل على عقار معيّن داخل العرض (مهتم / مش مهتم)."""
    if not _ip_rate_ok('offer_respond', max_per_min=30):
        return error_response('طلبات كتير — استنى شوية', 429)
    try:
        body = request.get_json() or {}
        item_id = body.get('item_id')
        resp = body.get('response')
        if resp not in ('interested', 'rejected'):
            return error_response('رد غير صالح', 400)
        o = db.table('offers').select('id, agent_id, client_name, title').eq(
            'token', token).single().execute().data
        if not o:
            return error_response('العرض غير موجود', 404)

        db.table('offer_items').update({
            'client_response': resp,
            'responded_at': datetime.utcnow().isoformat(),
            'client_comment': (body.get('comment') or None),
        }).eq('id', item_id).eq('offer_id', o['id']).execute()

        db.table('offers').update({
            'status': 'responded', 'updated_at': datetime.utcnow().isoformat(),
        }).eq('id', o['id']).execute()

        with contextlib.suppress(Exception):
            label = 'مهتم ✅' if resp == 'interested' else 'مش مهتم ❌'
            _notify_employee(o['agent_id'], f'رد العميل على العرض: {label}',
                             f"{o.get('client_name') or 'العميل'} — {o.get('title') or ''}")
        return success_response({'ok': True}, 'تم تسجيل ردك')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/external-sales', methods=['GET'])
@require_auth
def get_external_sales():
    try:
        search = request.args.get('search', '').strip()
        q = db.table('external_sales').select('*').order('created_at', desc=True).limit(200)
        if search:
            q = q.or_(f"name.ilike.%{search}%,phone.ilike.%{search}%,company_name.ilike.%{search}%")
        data = q.execute()
        return success_response({'external_sales': data.data or []})
    except Exception:
        return success_response({'external_sales': []})


@bp.route('/api/external-sales', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_external_sales():
    try:
        body = request.get_json() or {}
        if not body.get('name'):
            return error_response('الاسم مطلوب')
        row = {
            'name': body['name'], 'phone': body.get('phone'), 'email': body.get('email'),
            'nationality': body.get('nationality'), 'id_number': body.get('id_number'),
            'company_name': body.get('company_name'), 'company_details': body.get('company_details'),
            'alsaeb_pct': body.get('alsaeb_pct'), 'sales_pct': body.get('sales_pct'),
            'notes': body.get('notes'), 'agent_id': request.user_id,
        }
        row = {k: v for k, v in row.items() if v is not None}
        data = db.table('external_sales').insert(row).execute()
        return success_response({'external_sales': data.data[0] if data.data else {}}, 'created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/external-sales/<es_id>', methods=['GET'])
@require_auth
def get_external_sales_one(es_id):
    try:
        data = db.table('external_sales').select('*').eq('id', es_id).single().execute()
        return success_response({'external_sales': data.data or {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 404)


@bp.route('/api/external-sales/<es_id>', methods=['PATCH'])
@check_role(['admin', 'manager', 'sales_agent'])
def update_external_sales(es_id):
    try:
        body = request.get_json() or {}
        allowed = ['name', 'phone', 'email', 'nationality', 'id_number', 'company_name', 'company_details', 'alsaeb_pct', 'sales_pct', 'notes']
        updates = {k: v for k, v in body.items() if k in allowed}
        updates['updated_at'] = datetime.utcnow().isoformat()
        data = db.table('external_sales').update(updates).eq('id', es_id).execute()
        return success_response({'external_sales': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/external-sales/<es_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
def delete_external_sales(es_id):
    try:
        db.table('external_sales').delete().eq('id', es_id).execute()
        return success_response({}, 'تم الحذف')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/owners', methods=['GET'])
@require_auth
def get_owners():
    try:
        search = request.args.get('search', '').strip()
        otype = request.args.get('type')
        agent_id = request.args.get('agent_id')
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 50))
        q = db.table('owners').select('*, listings(count)', count='exact').order('created_at', desc=True)
        if search:
            q = q.or_(f"name.ilike.%{search}%,phone.ilike.%{search}%,email.ilike.%{search}%,company_name.ilike.%{search}%")
        if otype in ('individual', 'company'):
            q = q.eq('type', otype)
        if agent_id:
            q = q.eq('agent_id', agent_id)
        q = q.range((page - 1) * per_page, page * per_page - 1)
        data = q.execute()
        owners = data.data or []
        for o in owners:
            o['listings_count'] = o.get('listings', [{}])[0].get('count', 0) if o.get('listings') else 0
        return success_response({'owners': owners, 'total': getattr(data, 'count', None), 'page': page, 'per_page': per_page})
    except Exception:
        return success_response({'owners': [], 'total': 0})


@bp.route('/api/owners', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_owner():
    try:
        body = request.get_json()
        if not body or not body.get('name'):
            return error_response('Name is required')
        row = {
            'name':         body['name'],
            'phone':        body.get('phone'),
            'email':        body.get('email'),
            'type':         body.get('type', 'individual'),
            'company_name': body.get('company_name'),
            'notes':        body.get('notes'),
            'agent_id':     request.user_id,
        }
        data = db.table('owners').insert(row).execute()
        return success_response({'owner': data.data[0] if data.data else {}}, 'Owner created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/owners/<owner_id>', methods=['GET'])
@require_auth
def get_owner(owner_id):
    try:
        data = db.table('owners').select('*, listings(count)').eq('id', owner_id).single().execute()
        owner = data.data or {}
        if owner:
            owner['listings_count'] = owner.get('listings', [{}])[0].get('count', 0) if owner.get('listings') else 0
            try:
                _props = db.table('listings').select('id, title, price, currency, city, status, listing_type, property_type').eq('owner_id', owner_id).order('created_at', desc=True).limit(50).execute()
                owner['properties'] = _props.data or []
            except Exception:
                owner['properties'] = []
            try:
                _txns = db.table('transactions').select('*').eq('owner_id', owner_id).order('created_at', desc=True).limit(50).execute()
                owner['transactions'] = _txns.data or []
            except Exception:
                owner['transactions'] = []
        return success_response({'owner': owner})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 404)


@bp.route('/api/owners/<owner_id>', methods=['PATCH'])
@check_role(['admin', 'manager', 'sales_agent'])
def update_owner(owner_id):
    try:
        body = request.get_json()
        allowed = ['name', 'phone', 'email', 'type', 'company_name', 'nationality', 'notes', 'agent_id']
        updates = {k: v for k, v in body.items() if k in allowed}
        data = db.table('owners').update(updates).eq('id', owner_id).execute()
        return success_response({'owner': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/owners/<owner_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('delete_owner', 'owner')
def delete_owner(owner_id):
    try:
        db.table('owners').delete().eq('id', owner_id).execute()
        return success_response({}, 'تم حذف المالك')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)

@bp.route('/api/owners/import', methods=['POST'])
@check_role(['admin', 'manager'])
def import_owners():
    """استيراد ملاك من ملف Excel (.xlsx)
    الأعمدة المتوقعة: الاسم | الموبايل | الإيميل | النوع (فرد/شركة) | الجنسية | اسم الشركة | نوع العقار | ملاحظات
    """
    import openpyxl

    f = request.files.get('file')
    if not f or not f.filename.endswith(('.xlsx', '.xls')):
        return error_response('يرجى رفع ملف Excel (.xlsx)', 400)

    try:
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), read_only=True, data_only=True)
        ws = wb.active

        rows_list = list(ws.iter_rows(min_row=1, values_only=True))
        if len(rows_list) < 2:
            return error_response('الملف فاضي — لازم يكون فيه صف عناوين + بيانات', 400)

        # Map Arabic/English header names to DB fields
        header_map = {
            'الاسم': 'name', 'name': 'name', 'اسم المالك': 'name', 'owner name': 'name',
            'الموبايل': 'phone', 'phone': 'phone', 'رقم الموبايل': 'phone', 'الهاتف': 'phone', 'mobile': 'phone',
            'الإيميل': 'email', 'email': 'email', 'البريد': 'email', 'الايميل': 'email',
            'النوع': 'type', 'type': 'type', 'نوع المالك': 'type',
            'الجنسية': 'nationality', 'nationality': 'nationality',
            'اسم الشركة': 'company_name', 'company': 'company_name', 'company name': 'company_name', 'الشركة': 'company_name',
            'نوع العقار': 'property_type', 'property type': 'property_type', 'نوع الملكية': 'property_type',
            'ملاحظات': 'notes', 'notes': 'notes',
        }

        # Parse header row
        raw_headers = [str(h).strip().lower() if h else '' for h in rows_list[0]]
        col_map = {}
        for i, h in enumerate(raw_headers):
            if h in header_map:
                col_map[i] = header_map[h]

        if 'name' not in col_map.values():
            return error_response('الملف لازم يحتوي على عمود "الاسم" أو "name"', 400)

        # Type value normalization
        type_map = {
            'فرد': 'individual', 'individual': 'individual', 'شخص': 'individual',
            'شركة': 'company', 'company': 'company',
        }

        created = 0
        skipped = 0
        errors = []

        for row_idx, row in enumerate(rows_list[1:], start=2):
            parsed = {}
            for col_idx, field in col_map.items():
                val = row[col_idx] if col_idx < len(row) else None
                if val is not None:
                    parsed[field] = str(val).strip()

            name = parsed.get('name', '').strip()
            if not name:
                skipped += 1
                continue

            # Normalize type
            raw_type = parsed.get('type', '').strip().lower()
            owner_type = type_map.get(raw_type, 'individual')

            # Build notes — include property_type in notes if provided
            notes_parts = []
            if parsed.get('property_type'):
                notes_parts.append(f"نوع العقار: {parsed['property_type']}")
            if parsed.get('notes'):
                notes_parts.append(parsed['notes'])

            owner_row = {
                'name':         name,
                'phone':        parsed.get('phone', ''),
                'email':        parsed.get('email', ''),
                'type':         owner_type,
                'nationality':  parsed.get('nationality', ''),
                'company_name': parsed.get('company_name', ''),
                'notes':        ' | '.join(notes_parts) if notes_parts else '',
                'agent_id':     request.user_id,
            }

            try:
                db.table('owners').insert(owner_row).execute()
                created += 1
            except Exception as e:
                errors.append(f'صف {row_idx}: {str(e)[:80]}')

        wb.close()
        msg = f'تم استيراد {created} مالك'
        if skipped:
            msg += f'، تم تخطي {skipped} صف فاضي'
        if errors:
            msg += f'، {len(errors)} خطأ'

        return success_response({
            'created': created,
            'skipped': skipped,
            'errors': errors[:10],
        }, msg)

    except Exception as e:
        return error_response(f'خطأ في قراءة الملف: {str(e)}', 400)


@bp.route('/api/owners/template')
@require_auth
def owners_template():
    """تحميل نموذج Excel لاستيراد الملاك"""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'الملاك'
    ws.sheet_view.rightToLeft = True

    headers = ['الاسم', 'الموبايل', 'الإيميل', 'النوع', 'الجنسية', 'اسم الشركة', 'نوع العقار', 'ملاحظات']
    header_font = Font(bold=True, color='FFFFFF', size=11)
    header_fill = PatternFill(start_color='3B82F6', end_color='3B82F6', fill_type='solid')
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin'),
    )

    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='right')
        cell.border = thin_border

    # Sample rows
    samples = [
        ['أحمد محمد', '0501234567', 'ahmed@email.com', 'فرد', 'إماراتي', '', 'فيلا', 'عميل VIP'],
        ['شركة النخيل', '0441234567', 'info@nakheel.ae', 'شركة', '', 'شركة النخيل العقارية', 'برج سكني', ''],
        ['سارة أحمد', '0551234567', '', 'فرد', 'مصري', '', 'استوديو', ''],
    ]
    for r_idx, sample in enumerate(samples, 2):
        for c_idx, val in enumerate(sample, 1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.alignment = Alignment(horizontal='right')
            cell.border = thin_border

    # Column widths
    widths = [20, 16, 25, 10, 12, 22, 15, 25]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

    # Notes row
    ws.cell(row=6, column=1, value='ملاحظات:').font = Font(bold=True, color='EF4444')
    ws.cell(row=7, column=1, value='• عمود "الاسم" مطلوب — الباقي اختياري')
    ws.cell(row=8, column=1, value='• النوع: فرد أو شركة')
    ws.cell(row=9, column=1, value='• نوع العقار: فيلا، شقة، استوديو، مكتب، أرض، بنتهاوس، تاون هاوس، برج سكني')
    ws.cell(row=10, column=1, value='• امسح الصفوف التجريبية قبل الاستيراد')

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    wb.close()

    return send_file(
        buf,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='owners_template.xlsx',
    )
