"""Authenticated store-review workspace, entirely outside CRM employee/customer tables.

Supabase admin app_metadata is the authority, never editable user_metadata.
Review requests are intercepted before every production handler and denied by
default. core.require_auth also rejects them as defense in depth. No demo login,
embedded credential, employee row, assignment job, email or customer message.
"""
import os
import re
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from flask import Blueprint, jsonify, render_template, request
from psycopg2.extras import Json, RealDictCursor

import core
from company_workflow_store import connection

bp = Blueprint('mobile_review', __name__)
SCOPE = 'com.alsaeb.crm'
EMAIL = 'app-review@al-saeb-crm.online'
STATUS = {'new', 'contacted', 'no_answer', 'interested', 'meeting_set',
          'negotiation', 'hot', 'closed_won', 'closed_lost', 'rejected'}


def is_review_user(user):
    metadata = user.get('app_metadata', {}) if isinstance(user, dict) else getattr(user, 'app_metadata', {})
    return isinstance(metadata, dict) and bool(metadata.get('crm_review_scope'))


def now():
    return datetime.now(timezone.utc).isoformat()


def seed(user_id, email):
    stamp = now()
    leads = []
    for n, (name, place, status) in enumerate([
        ('Sample — Sara Morgan', 'Dubai Marina', 'new'),
        ('Sample — Adam Khalil', 'Business Bay', 'interested'),
        ('Sample — Lina Hassan', 'Yas Island', 'no_answer'),
    ]):
        leads.append({'id': str(uuid.uuid4()), 'name': name, 'phone': '+1202555010' + str(n),
                      'source': 'review_sample', 'status': status, 'budget': 1200000 + n * 500000,
                      'preferred_location': place, 'created_at': stamp,
                      'assigned_to': user_id, 'notes': [], 'batch': True})
    return {'employee': {'id': user_id, 'email': email, 'full_name': 'App Review — Sample Account',
                        'role': 'sales_agent', 'job_title': 'Isolated app review', 'language': 'en',
                        'phone': '', 'level': 1, 'total_xp': 0},
            'leads': leads, 'devices': {}, 'last_push_test': 0,
            'events': [{'id': str(uuid.uuid4()), 'title': 'ليد تجريبي جديد',
                        'message': 'بيانات تجريبية للمراجعة فقط', 'event_type': 'lead_assigned',
                        'created_at': stamp, 'metadata': {'employee_id': user_id,
                        'lead_id': leads[0]['id'], 'url': '/admin#lead-' + leads[0]['id']}}]}


@contextmanager
def workspace(user_id):
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute('SELECT active,state FROM mobile_review_accounts WHERE user_id=%s FOR UPDATE', (user_id,))
        row = cur.fetchone()
        if not row or not row['active']:
            raise PermissionError('Review account is not active')
        state = row['state']
        yield state
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            cur.execute('UPDATE mobile_review_accounts SET state=%s,updated_at=now() WHERE user_id=%s',
                        (Json(state), user_id))


def _ok(data):
    response = jsonify({'status': 'success', 'data': data})
    response.headers['Cache-Control'] = 'private, no-store'
    return response


def _error(message, code):
    return jsonify({'status': 'error', 'message': message}), code


def guard():
    """Every authenticated review request terminates here, including unknown routes."""
    token = core.request_token()
    if not token:
        return None
    try:
        verified = core._verify_token_cached(token)
    except core.AuthVerificationUnavailable as exc:
        return core.error_response(str(exc), 503)
    if not verified or not is_review_user(verified[1]):
        return None
    if core.mfa_incomplete(token, verified[1]):
        return _error('Complete two-factor authentication', 401)
    # These endpoints only manage the caller's authentication session.
    if request.path in ('/api/auth/logout', '/api/auth/refresh', '/api/config'):
        return None
    # Images/documents use the existing independently verified signed URL handler.
    if request.method == 'GET' and re.fullmatch(r'/api/offplan/catalog-assets/[0-9a-f-]{36}/[0-9a-f]{64}', request.path):
        return None
    if request.method == 'OPTIONS':
        return '', 204
    try:
        with workspace(verified[0]) as state:
            return dispatch(state, verified[0])
    except PermissionError:
        core.logger.info('Inactive review account request denied')
        return _error('Review account is not active', 403)
    except (ValueError, TypeError, KeyError):
        core.logger.info('Invalid review request rejected')
        return _error('Invalid review request', 400)
    except Exception:
        # Never fall through to the real CRM on a fixture/database outage.
        core.logger.error('Isolated review request unavailable')
        return _error('Review workspace temporarily unavailable', 503)


def _page(rows, key, offset=False):
    limit = min(50, max(1, int(request.args.get('limit' if offset else 'per_page', 20))))
    start = max(0, int(request.args.get('offset', 0))) if offset else max(0, int(request.args.get('page', 1)) - 1) * limit
    return _ok({key: rows[start:start + limit], 'total': len(rows), 'has_more': start + limit < len(rows)})


def catalog_read():
    """Public developer project catalogue only; no employees, customers or CRM properties.

    The same public project data/photos/files used by staff are permitted in review.
    The organization is server-owned, never supplied by the reviewer.
    """
    import offplan_catalog as catalog
    from offplan_assets import replace_urls, file_manifest
    org = os.environ['DEFAULT_ORG_ID']
    path = request.path
    if path == '/api/offplan/catalog/developers':
        return _ok(catalog.developer_choices(org))
    if path == '/api/offplan/catalog':
        args = request.args
        data = catalog.search(org, args.get('q', ''), args.get('region', ''), '',
                              None, args.get('offset', 0), min(50, int(args.get('limit', 20))),
                              args.get('developer_id', ''), sale_status=args.get('sale_status', ''),
                              date_field='construction_start', sort_order='desc')
        data, _ = replace_urls(org, data)
        return _ok(data)
    project_id = path.rsplit('/', 1)[-1]
    row = catalog.details(org, project_id)
    if not row:
        return _error('Project not found', 404)
    row['download_files'] = file_manifest(org, row.get('original') or {}, None)
    row, _ = replace_urls(org, row)
    return _ok({'project': row})


def dispatch(state, uid):
    path, method = request.path, request.method
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return _error('Expected an object', 400)
    if path == '/api/me' and method == 'GET':
        return _ok({'employee': state['employee'], 'review_workspace': True})
    if path == '/api/me/profile' and method == 'PATCH':
        if set(body) - {'full_name', 'phone', 'avatar'}:
            return _error('Only your review profile can be edited', 403)
        for key, value in body.items():
            if not isinstance(value, str):
                return _error('Invalid profile field', 400)
            if key == 'avatar':
                if len(value) > 350100 or not re.fullmatch(r'data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+', value):
                    return _error('Invalid profile image', 400)
            elif len(value) > 100 or (key == 'full_name' and len(value.strip()) < 2):
                return _error('Invalid profile field', 400)
        state['employee'].update({('avatar_url' if k == 'avatar' else k): v for k, v in body.items()})
        return _ok({'updated': list(body)})
    if path == '/api/me/language' and method == 'POST':
        if body.get('lang') not in ('en', 'ar'):
            return _error('Invalid language', 400)
        state['employee']['language'] = body['lang']
        return _ok({'lang': body['lang']})
    if path == '/api/lead-batches' and method == 'GET':
        batch = [x for x in state['leads'] if x.get('batch')]
        return _ok({'enabled': True, 'runtime': {'healthy': True}, 'batches': [{
            'id': 'review-batch', 'employee_id': uid, 'total': len(batch),
            'recorded': sum(x['status'] != 'new' for x in batch)}]})
    if path == '/api/my/notifications' and method == 'GET':
        return _ok({'events': state['events'][-50:]})
    if path == '/api/leads' and method == 'GET':
        rows = state['leads']
        q = request.args.get('search', '').casefold()
        status, group = request.args.get('status'), request.args.get('group')
        rows = [x for x in rows if q in (x['name'] + x['phone']).casefold()
                and (not status or status == x['status'])
                and (group != 'batch' or x.get('batch'))
                and (group != 'batch_followups' or x['status'] in ('interested', 'meeting_set', 'negotiation', 'hot'))]
        return _page([{k: v for k, v in x.items() if k != 'notes'} for x in rows], 'leads')
    if path == '/api/leads' and method == 'POST':
        name, phone = str(body.get('name', '')).strip(), str(body.get('phone', ''))
        if not 1 <= len(name) <= 100 or not re.fullmatch(r'\+?\d{7,15}', phone):
            return _error('Enter a name and sample phone number', 400)
        if len(state['leads']) >= 100:
            return _error('Review workspace limit reached', 409)
        lead = {'id': str(uuid.uuid4()), 'name': name, 'phone': phone, 'status': 'new',
                'source': 'review_sample', 'assigned_to': uid, 'created_at': now(), 'notes': []}
        state['leads'].insert(0, lead)
        return _ok({'lead': lead})
    match = re.fullmatch(r'/api/leads/([0-9a-f-]{36})(?:/(notes|status))?', path)
    if match:
        lead = next((x for x in state['leads'] if x['id'] == match[1]), None)
        if not lead:
            return _error('Lead not found', 404)
        if not match[2] and method == 'GET':
            return _ok({'lead': {k: v for k, v in lead.items() if k != 'notes'},
                        'notes': lead['notes'], 'actions': []})
        if match[2] == 'notes' and method == 'POST':
            note = body.get('note_text', '')
            if not isinstance(note, str) or not 1 <= len(note.strip()) <= 4000:
                return _error('Invalid note', 400)
            if len(lead['notes']) >= 100:
                return _error('Review note limit reached', 409)
            lead['notes'].append({'id': str(uuid.uuid4()), 'note_text': note.strip(), 'created_at': now()})
            return _ok({'ok': True})
        if match[2] == 'status' and method == 'PATCH':
            if body.get('status') not in STATUS:
                return _error('Invalid contact outcome', 400)
            lead['status'] = body['status']
            return _ok({'status': lead['status']})
    if path in ('/api/me/push-token', '/api/me/push-test') and method in ('POST', 'DELETE'):
        import time
        token = body.get('token')
        if not isinstance(token, str) or not 10 <= len(token) <= 4096 or re.search(r'\s', token):
            return _error('Invalid device token', 400)
        if path.endswith('push-test'):
            if method != 'POST' or token not in state['devices']:
                return _error('Device does not belong to this review account', 403)
            if time.time() - state['last_push_test'] < 30:
                return _error('Wait before another notification test', 429)
            state['last_push_test'] = time.time()
            import firebase_client
            accepted = firebase_client.send_push(token, 'Al Saeb', 'Review notification test. Tap to open your inbox.',
                        {'employee_id': uid, 'url': '/notifications', 'kind': 'self_test'}).get('ok', False)
            return _ok({'accepted': bool(accepted), 'delivery_confirmed': False,
                        'provider_status': 'accepted' if accepted else 'failed'})
        if method == 'DELETE':
            state['devices'].pop(token, None)
        else:
            if body.get('platform') not in ('ios', 'android'):
                return _error('Invalid platform', 400)
            if len(state['devices']) >= 10 and token not in state['devices']:
                return _error('Review device limit reached', 409)
            state['devices'][token] = body['platform']
        return _ok({'ok': True})
    if method == 'GET' and (path in ('/api/offplan/catalog', '/api/offplan/catalog/developers')
                           or re.fullmatch(r'/api/offplan/catalog/[0-9a-f-]{36}', path)):
        return catalog_read()
    return _error('This account is limited to the isolated app review workspace', 403)


def _owner():
    return core.is_accounts_owner(request.user_id)


@bp.route('/app/mobile-review-setup')
@bp.route('/api/admin/mobile-review/setup')
@core.require_auth
def setup_page():
    if not _owner():
        return _error('Owner access required', 403)
    return render_template('mobile-review-setup.html', review_email=EMAIL)


@bp.route('/api/admin/mobile-review', methods=['GET', 'POST', 'PATCH'])
@core.require_auth
def setup_account():
    if not _owner():
        return _error('Owner access required', 403)
    import db_client
    try:
        with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('mobile-review-setup'))")
            cur.execute('SELECT user_id,email,active FROM mobile_review_accounts WHERE email=%s', (EMAIL,))
            existing = cur.fetchone()
            if request.method == 'GET':
                return _ok({'account': {**existing, 'user_id': str(existing['user_id'])} if existing else None})
            if request.method == 'POST':
                if existing:
                    return _ok({'email': EMAIL, 'active': existing['active'], 'created': False})
                # No password is generated, printed or sent. Owner activates in this page.
                auth = db_client.supabase_auth.auth.admin.create_user({
                    'email': EMAIL, 'email_confirm': True,
                    'app_metadata': {'crm_review_scope': SCOPE},
                    'user_metadata': {'full_name': 'App Review — Sample Account'}})
                uid = str(auth.user.id)
                cur.execute('INSERT INTO mobile_review_accounts(user_id,email,state) VALUES(%s,%s,%s)',
                            (uid, EMAIL, Json(seed(uid, EMAIL))))
                return _ok({'email': EMAIL, 'active': False, 'created': True})
            if not existing:
                return _error('Prepare the review account first', 409)
            password = (request.get_json(silent=True) or {}).get('password')
            if not isinstance(password, str) or not 12 <= len(password) <= 128:
                return _error('Use a password between 12 and 128 characters', 400)
            # Never recover or take over an unrelated identity with the same email.
            user = db_client.supabase_auth.auth.admin.get_user_by_id(str(existing['user_id'])).user
            if not is_review_user(user) or user.email != EMAIL:
                return _error('Review identity verification failed', 409)
            db_client.supabase_auth.auth.admin.update_user_by_id(str(existing['user_id']), {'password': password})
            cur.execute('UPDATE mobile_review_accounts SET active=true,updated_at=now() WHERE user_id=%s', (existing['user_id'],))
            return _ok({'email': EMAIL, 'active': True})
    except Exception:
        # Provider errors can contain secrets. Do not echo or log the raw exception.
        core.logger.error('Review account setup could not be confirmed; provider details withheld')
        return _error('Account setup could not be confirmed. Check its status before retrying.', 503)
