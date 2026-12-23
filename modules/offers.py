"""
modules/offers.py — اتفصلت من app.py.

الأقسام المنقولة:
  • SALES OFFERS (عروض العقارات)

مفيش أي تغيير في السلوك — نفس المسارات ونفس الردود.
"""

from datetime import datetime
from html import escape
import io
import os
import re
import secrets

import wa_gateway
import whatsapp_client
from offer_inventory import amount, availability, evidence, expired, quote_evidence

from flask import Blueprint, jsonify, render_template, request, send_file

from core import (
    send_email,
    send_push_to_employee,
    _ip_rate_ok,
    _my_role,
    logger,
    db,
    success_response,
    error_response,
    require_auth,
    check_role,
    audit_log,
    quiet,
    or_ilike,
)

bp = Blueprint('offers', __name__)


@bp.after_request
def _private_quotation(response):
    if request.path.startswith(('/offer/', '/api/public/offer/', '/api/offers')):
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['Referrer-Policy'] = 'no-referrer'
    return response

# ==================== SALES OFFERS (عروض العقارات) ====================

def _notify_employee(employee_id, title, message='', icon='🔔', metadata=None):
    """إشعار عام للموظف: صف في activity_feed + Web Push."""
    if not employee_id:
        return
    with quiet():
        db.table('activity_feed').insert({
            'employee_id': employee_id,
            'event_type': 'offer',
            'title': title,
            'message': message or '',
            'icon': icon,
            'is_public': False,
            'metadata': metadata or {},
        }).execute()
    with quiet():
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
            'images', 'project_id', 'permit_number', 'reference_number', 'floor_number',
            'parking_spots', 'furnished', 'view_type', 'lat', 'lng')
    return {k: row.get(k) for k in keys if row.get(k) is not None}


def _offplan_snapshot(row):
    keys = ('id', 'name', 'developer', 'location', 'city', 'handover_date', 'price_from',
            'price_to', 'description', 'images')
    return {k: row.get(k) for k in keys if row.get(k) is not None}


def _one(query):
    data = query.limit(1).execute().data
    if isinstance(data, list):
        return data[0] if data else None
    return data


def _mine(query, role):
    if role not in ('owner', 'admin', 'manager'):
        return query.eq('agent_id', request.user_id)
    return query


def _private_offer(offer_id):
    role = _my_role()
    row = _one(_mine(db.table('offers').select('*').eq('id', offer_id), role))
    if not row or (role not in ('owner', 'admin', 'manager') and row.get('agent_id') != request.user_id):
        return None
    return row


def _unavailable():
    return error_response('راجع التوفر والسعر قبل الإرسال', 409)


def _failure():
    # Exception bodies can include customer fields or the bearer link.
    return jsonify(status='error', message='تعذر التحقق من بيانات العرض', timestamp=datetime.utcnow().isoformat()), 503


def _inventory(ids, project, *, full=False):
    refs = sorted(set(ids))
    table = 'offplan_projects' if project else 'listings'
    keys = ('id,status,price_from,total_units,sold_units,source,source_sale_status' if project else
            'id,status,price,currency,reference_number,listing_type,project_id')
    index = {}
    for offset in range(0, len(refs), 70):
        part = refs[offset:offset + 70]
        records = db.table(table).select('*' if full else keys).in_('id', part).execute().data or []
        index.update({r['id']: r for r in records if r['id'] in part})
    return index


def _offer_items(rows):
    """Page by offer IDs then resolve live inventory in batches, without modifying any snapshot."""
    grouped = {o['id']: [] for o in rows}
    ids = list(grouped)
    items = []
    for offset in range(0, len(ids), 60):
        part = ids[offset:offset + 60]
        first = 0
        while True:
            batch = (db.table('offer_items').select('*').in_('offer_id', part)
                     .order('offer_id').order('sort_order').order('id')
                     .range(first, first + 499).execute().data or [])
            items.extend(it for it in batch if it['offer_id'] in part)
            if len(batch) < 500:
                break
            first += len(batch)
    units = _inventory([it['listing_id'] for it in items if it.get('listing_id')], False)
    projects = _inventory([it['offplan_id'] for it in items if it.get('offplan_id')], True)
    dates = {o['id']: o.get('created_at') for o in rows}
    for it in items:
        saved = it.get('snapshot')
        saved = saved if isinstance(saved, dict) else {}
        unit_id, project_id = it.get('listing_id'), it.get('offplan_id')
        project = bool(project_id or (not unit_id and 'price_from' in saved))
        current = projects.get(project_id) if project else units.get(unit_id)
        state = 'unverified' if unit_id and project_id else availability(current, project, saved)
        stamp = it.get('created_at') or dates[it['offer_id']]
        snapshot = {**saved, **quote_evidence(saved, project, stamp)}
        grouped[it['offer_id']].append({**it, 'snapshot': snapshot, 'is_offplan': project,
                                       'availability': state, 'available': state == 'available'})
    return grouped


def _details(row, items):
    removed = sum(not i['available'] for i in items)
    interested = [it['snapshot'] for it in items if it.get('client_response') == 'interested']
    return {
        **row, 'public_url': _offer_public_url(row['token']),
        'items_count': len(items), 'unavailable_count': removed,
        'expired': expired(row), 'can_share': bool(items) and not removed and not expired(row),
        'interested_count': len(interested),
        'interested_titles': [s.get('title') or s.get('name') or 'عقار' for s in interested[:4]],
        'rejected_count': sum(it.get('client_response') == 'rejected' for it in items),
    }


@bp.route('/api/offers', methods=['GET'])
@require_auth
def list_offers():
    try:
        role = _my_role()
        q = _mine(db.table('offers').select(
            '*, leads(name, phone), agents:employees!offers_agent_id_fkey(full_name)'
        ).order('created_at', desc=True).limit(300), role)
        for key in ('status', 'lead_id'):
            if request.args.get(key):
                q = q.eq(key, request.args[key])
        rows = q.execute().data or []
        items = _offer_items(rows)
        return success_response({'offers': [_details(o, items[o['id']]) for o in rows]})
    except Exception as exc:
        logger.error('Could not list offers (%s)', type(exc).__name__)
        return _failure()


def _valid_ids(ids):
    return (isinstance(ids, list)
            and all(isinstance(k, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,64}', k) for k in ids)
            and len(ids) == len(set(ids)))


@bp.route('/api/offers', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('create_offer', 'offer')
def create_offer():
    """Resolve the entire selection before the atomic insert. Never trust a posted snapshot."""
    from modules.leads import lead_guard

    try:
        body = request.get_json() or {}
        listing_ids, offplan_ids = body.get('listing_ids', []), body.get('offplan_ids', [])
        versions = body.get('expected_versions', {})
        discount = amount(body.get('discount_pct') or 0)
        if (not _valid_ids(listing_ids) or not _valid_ids(offplan_ids) or not isinstance(versions, dict)
                or not 1 <= len(listing_ids) + len(offplan_ids) <= 100
                or discount is None or not 0 <= discount <= 100):
            return error_response('اختيار العقارات غير صالح', 400)
        if expired({'valid_until': body.get('valid_until')}):
            return error_response('العرض منتهي', 409)
        lead_id = body.get('lead_id')
        lead = {}
        if lead_id:
            blocked = lead_guard(lead_id)
            if blocked:
                return blocked
            lead = _one(db.table('leads').select('name, phone, email').eq('id', lead_id))
            if not lead:
                return error_response('الليد غير موجود', 404)
        items = []
        for ids, project in ((listing_ids, False), (offplan_ids, True)):
            records = _inventory(ids, project, full=True)
            for key in ids:
                record = records.get(key)
                if availability(record, project) != 'available':
                    return error_response('اختر عقار أو مشروع متاح بسعر محدد', 409)
                if key in versions and versions[key] != record.get('updated_at'):
                    return _unavailable()
                snapshot = _offplan_snapshot(record) if project else _listing_snapshot(record)
                snapshot.update(evidence(record, project))
                items.append({
                    'offplan_id' if project else 'listing_id': key,
                    'snapshot': snapshot, 'version': record.get('updated_at'),
                })
        payment_plan = body.get('payment_plan') or []
        if isinstance(payment_plan, str):
            payment_plan = [{'label': payment_plan}]
        if not isinstance(payment_plan, list) or any(not isinstance(p, dict) for p in payment_plan):
            return error_response('اختيار العقارات غير صالح', 400)
        token = secrets.token_urlsafe(18)
        row = {
            'token': token, 'title': body.get('title') or 'عرض عقاري',
            'lead_id': lead_id or None, 'agent_id': request.user_id,
            'client_name': body.get('client_name') or lead.get('name'),
            'client_phone': body.get('client_phone') or lead.get('phone'),
            'client_email': body.get('client_email') or lead.get('email'),
            'note': body.get('note'), 'discount_pct': str(discount),
            'discount_note': body.get('discount_note'), 'payment_plan': payment_plan,
            'valid_until': body.get('valid_until') or None,
        }
        offer = db.rpc('create_inventory_offer', {'p_offer': row, 'p_items': items}).execute().data
        if isinstance(offer, dict) and offer.get('error') == 'inventory_changed':
            return _unavailable()
        if not isinstance(offer, dict) or not offer.get('id'):
            raise ValueError('Missing offer receipt')
        offer['public_url'] = _offer_public_url(token)
        return success_response({'offer': offer}, 'تم إنشاء العرض', 201)
    except Exception as exc:
        logger.error('Could not create offer (%s)', type(exc).__name__)
        return _failure()


@bp.route('/api/offers/<offer_id>', methods=['GET'])
@require_auth
def get_offer(offer_id):
    try:
        o = _private_offer(offer_id)
        if not o:
            return error_response('العرض غير موجود', 404)
        items = _offer_items([o])[o['id']]
        return success_response({'offer': {**_details(o, items), 'items': items}})
    except Exception as exc:
        logger.error('Could not open offer (%s)', type(exc).__name__)
        return _failure()


@bp.route('/api/offers/<offer_id>', methods=['DELETE'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('delete_offer', 'offer')
def delete_offer(offer_id):
    try:
        if not _private_offer(offer_id):
            return error_response('العرض غير موجود', 404)
        _mine(db.table('offers').delete().eq('id', offer_id), _my_role()).execute()
        return success_response({}, 'تم حذف العرض')
    except Exception as exc:
        logger.error('Could not delete offer (%s)', type(exc).__name__)
        return _failure()


@bp.route('/api/offers/<offer_id>/send', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('send_offer', 'offer')
def send_offer(offer_id):
    """إرسال العرض للعميل — واتساب و/أو إيميل. الرد بيرجّع اللينك للنسخ."""
    try:
        body = request.get_json() or {}
        channels = body.get('channels') or ['link']
        o = _private_offer(offer_id)
        if not o:
            return error_response('العرض غير موجود', 404)
        if expired(o):
            return error_response('العرض منتهي', 409)
        items = _offer_items([o])[o['id']]
        if not items or not all(it['available'] for it in items):
            return _unavailable()
        url = _offer_public_url(o['token'])
        title = o.get('title') or 'عرض عقاري'
        name = o.get('client_name') or ''
        msg = f"مرحباً {name}\n\n{title}\n\nتقدر تشوف العرض من هنا:\n{url}"
        if o.get('valid_until'):
            msg += f"\n\n⏳ العرض ساري حتى {o['valid_until']}"

        sent = []
        if 'whatsapp' in channels and o.get('client_phone'):
            phone = re.sub(r'\D', '', o['client_phone'])
            acc = _one(db.table('wa_accounts').select('id').eq('status', 'connected'))
            # A timeout can follow successful delivery. Never retry on the other channel.
            receipt = (wa_gateway.send_message(acc['id'], phone, msg, reason='offer') if acc
                       else whatsapp_client.send_text(phone, msg))
            if receipt and receipt.get('ok') is True:
                sent.append('whatsapp')

        if 'email' in channels and o.get('client_email'):
            html = (f"<div dir='rtl' style='font-family:Tahoma,Arial'>"
                    f"<p>مرحباً {escape(name)}</p><p>{escape(title)}</p>"
                    f"<p><a href='{escape(url)}' style='background:#2563EB;color:#fff;padding:10px 18px;"
                    f"border-radius:8px;text-decoration:none'>اعرض العقارات</a></p>"
                    f"<p style='color:#666;font-size:12px'>{escape(url)}</p></div>")
            import core
            if core.SMTP_HOST and core.SMTP_USER:
                send_email(o['client_email'], title, html)
                sent.append('email')

        if not sent:
            if 'whatsapp' in channels or 'email' in channels:
                return error_response('تعذر تأكيد إرسال العرض', 409)
            return success_response({'sent': [], 'public_url': url})
        db.table('offers').update({
            'status': 'sent',
            'sent_at': datetime.utcnow().isoformat(),
            'sent_via': ','.join(sent),
            'updated_at': datetime.utcnow().isoformat(),
        }).eq('id', offer_id).execute()

        return success_response({'sent': sent, 'public_url': url}, 'تم إرسال العرض')
    except Exception as exc:
        logger.error('Could not share offer (%s)', type(exc).__name__)
        return _failure()


# ── العام: صفحة العرض + بياناتها + رد العميل (بدون تسجيل دخول) ──
@bp.route('/offer/<token>')
def public_offer_page(token):
    return render_template('offer.html', token=token)


def _public_item(item):
    # Project old snapshots through the same allowlist as new ones. Do not
    # expose raw source JSON, internal IDs, owner details or staff comments.
    snapshot = item['snapshot']
    safe = _offplan_snapshot(snapshot) if item['is_offplan'] else _listing_snapshot(snapshot)
    safe.pop('id', None)
    safe.pop('project_id', None)
    if 'images' in safe:
        images = safe.pop('images')
        safe['images'] = []
        for image in images if isinstance(images, list) else []:
            url = image.get('url') if isinstance(image, dict) else image
            if isinstance(url, str) and url.startswith(('https://', '/files/listings/')):
                safe['images'].append(url)
    for key in ('price_source', 'price_as_of', 'price_date_kind'):
        safe[key] = snapshot[key]
    return {**{k: item.get(k) for k in ('id', 'custom_price', 'client_response', 'is_offplan',
                                         'available', 'availability')}, 'snapshot': safe}


@bp.route('/api/public/offer/<token>', methods=['GET'])
def public_offer_data(token):
    """بيانات العرض للعميل — بدون توثيق، بالتوكن السري فقط."""
    try:
        o = _one(db.table('offers').select('*').eq('token', token))
        if not o:
            return error_response('العرض غير موجود', 404)

        is_expired = expired(o)
        items = _offer_items([o])[o['id']]

        agent = {}
        if o.get('agent_id'):
            try:
                agent = db.table('employees').select(
                    'full_name, work_email, job_title, brn_number, avatar_url'
                ).eq('id', o['agent_id']).single().execute().data or {}
            except Exception:
                # fallback لو الأعمدة الجديدة لسه مش مترحّلة
                with quiet():
                    agent = db.table('employees').select(
                        'full_name, avatar_url').eq(
                        'id', o['agent_id']).single().execute().data or {}
            agent = {key: agent[key] for key in ('full_name', 'work_email', 'job_title', 'brn_number', 'avatar_url')
                     if agent.get(key)}

        # تتبّع الفتح — أول فتح يبعت إشعار للموظف
        now = datetime.utcnow().isoformat()
        upd = {'last_viewed_at': now, 'view_count': (o.get('view_count') or 0) + 1}
        if request.args.get('verify') != '1' and not o.get('first_viewed_at'):
            upd['first_viewed_at'] = now
            if not is_expired and o.get('status') in ('sent', 'draft'):
                upd['status'] = 'viewed'
            with quiet():
                _notify_employee(o['agent_id'],
                                 'العميل فتح العرض 👀',
                                 f"{o.get('client_name') or 'العميل'} فتح العرض: {o.get('title') or ''}")
        if request.args.get('verify') != '1':
            with quiet():
                db.table('offers').update(upd).eq('id', o['id']).execute()

        return success_response({
            'offer': {
                'title': o.get('title'), 'note': o.get('note'),
                'client_name': o.get('client_name'),
                'discount_pct': o.get('discount_pct'), 'discount_note': o.get('discount_note'),
                'payment_plan': o.get('payment_plan') or [],
                'valid_until': o.get('valid_until'), 'expired': is_expired,
                'created_at': o.get('created_at'),
            },
            'items': [_public_item(it) for it in items],
            'agent': agent,
            'company': _company_info(),
        })
    except Exception as exc:
        logger.error('Could not load public quotation (%s)', type(exc).__name__)
        return _failure()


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
        o = _one(db.table('offers').select('id, agent_id, client_name, title, valid_until, status').eq(
            'token', token))
        if not o:
            return error_response('العرض غير موجود', 404)
        if expired(o):
            return error_response('العرض منتهي', 409)
        item = next((i for i in _offer_items([o])[o['id']] if i['id'] == item_id), None)
        if not item:
            return error_response('العرض غير موجود', 404)
        if not item['available']:
            return _unavailable()

        updated = db.table('offer_items').update({
            'client_response': resp,
            'responded_at': datetime.utcnow().isoformat(),
            'client_comment': (body.get('comment') or None),
        }).eq('id', item_id).eq('offer_id', o['id']).execute()
        if not updated.data:
            return _unavailable()

        db.table('offers').update({
            'status': 'responded', 'updated_at': datetime.utcnow().isoformat(),
        }).eq('id', o['id']).execute()

        with quiet():
            label = 'مهتم ✅' if resp == 'interested' else 'مش مهتم ❌'
            _notify_employee(o['agent_id'], f'رد العميل على العرض: {label}',
                             f"{o.get('client_name') or 'العميل'} — {o.get('title') or ''}")
        return success_response({'ok': True}, 'تم تسجيل ردك')
    except Exception as exc:
        logger.error('Could not record offer response (%s)', type(exc).__name__)
        return _failure()


@bp.route('/api/external-sales', methods=['GET'])
@require_auth
def get_external_sales():
    try:
        search = request.args.get('search', '').strip()
        q = db.table('external_sales').select('*').order('created_at', desc=True).limit(200)
        if search:
            q = q.or_(or_ilike(('name', 'phone', 'company_name'), search))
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
            q = q.or_(or_ilike(
                ('name', 'phone', 'email', 'company_name'), search))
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
