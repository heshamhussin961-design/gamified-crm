"""Read Reelly project facts for the authorized internal Salma assistant."""
import json
import os
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

RESOURCE = 'https://mcp.reelly.ai/mcp/'
TOKEN_URL = 'https://auth-reelly.up.railway.app/oauth/token'
TOOL = 'read_reelly_project'
LIMIT = 2_000_000


class SourceUnavailable(RuntimeError):
    pass


def credential_path(org):
    directory = os.getenv('SALMA_REELLY_DIR')
    if not directory:
        return None
    if not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',str(org)):
        return None
    return Path(directory) / (str(org) + '.json')


def enabled(session):
    path = credential_path(session.get('crm_org'))
    return bool(session.get('crm_persona') == 'salma' and session.get('enable_crm') is True
                and session.get('catalog_audience') != 'customer' and path and path.is_file())


def tool():
    fields = {'mode': {'type': 'string', 'enum': ['name', 'project', 'recent']},
              'name': {'type': ['string', 'null'], 'description': 'Public project, district or developer name only, or null.'},
              'project_id': {'type': ['integer', 'null'], 'description': 'Numeric Reelly ID for project mode, otherwise null.'}}
    return {'type': 'function', 'name': TOOL, 'strict': True,
            'description': 'Read project facts live from Reelly. Use name to search, project for one exact card, recent for five most recently updated listings. One lookup per call. Never send private CRM/customer information. Cite the returned URL and distinguish read time from source update time.',
            'parameters': {'type': 'object', 'properties': fields, 'additionalProperties': False, 'required': list(fields)}}


def arguments(args):
    name, project = args.get('name'), args.get('project_id')
    base = {'language': 'en-us', 'currency': 'AED'}
    if args.get('mode') == 'name' and project is None and isinstance(name, str):
        term = name.strip()
        if 2 <= len(term) <= 80 and re.fullmatch(r"[\w '&.,’\-]+", term) and not re.search(r'\d[\d\s.\-]{6,}\d', term):
            return 'search_projects', {**base, 'search': term, 'limit': 5}
    if args.get('mode') == 'recent' and name is None and project is None:
        return 'search_projects', {**base, 'ordering': '-updated_at', 'limit': 5}
    if args.get('mode') == 'project' and name is None and type(project) is int and 0 < project < 2**31:
        return 'get_project', {**base, 'project_id': project, 'response_format': 'detailed', 'include_units': False}
    raise ValueError('Supply only the public project name or its numeric Reelly ID')


def read_body(response, limit):
    data = bytearray()
    for chunk in response.iter_content(16384):
        data.extend(chunk)
        if len(data) > limit:
            raise SourceUnavailable('Reelly response exceeded the supported size')
    return bytes(data)


def status(response):
    if response.status_code in (401, 403):
        raise SourceUnavailable('Reelly authorization is unavailable')
    if response.status_code in (402, 429):
        raise SourceUnavailable('Reelly quota or rate limit reached')
    if not 200 <= response.status_code < 300:
        raise SourceUnavailable('Reelly returned an unsuccessful response')


def bearer(path, org):
    # This directory is private and persistent. Gunicorn workers share the lock.
    import fcntl
    with (path.parent / (path.stem + '.lock')).open('a+b') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        record = json.loads(path.read_bytes())
        if record.get('scope') != 'mcp:read' or record.get('organization') != str(org):
            raise PermissionError('Reelly grant does not match this company')
        if record.get('access_token') and record.get('expires_at', 0) > time.time() + 60:
            return record['access_token']
        if not record.get('refresh_token'):
            raise SourceUnavailable('Reconnect Salma in Reelly settings')
        params = {'grant_type': 'refresh_token', 'refresh_token': record['refresh_token'],
                  'client_id': record['client_id'], 'resource': RESOURCE}
        with requests.post(TOKEN_URL, data=params, timeout=(5, 15), allow_redirects=False, stream=True) as response:
            status(response)
            renewed = json.loads(read_body(response, 32768))
        if not renewed.get('access_token') or renewed.get('token_type','').lower() != 'bearer' or renewed.get('scope','mcp:read') != 'mcp:read':
            raise SourceUnavailable('Reelly returned an invalid grant')
        record.update(access_token=renewed['access_token'], expires_at=time.time()+int(renewed['expires_in']),
                      refresh_token=renewed.get('refresh_token') or record['refresh_token'])
        with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as out:
            try:
                json.dump(record, out)
                out.flush()
                os.fsync(out.fileno())
                os.replace(out.name, path)
            finally:
                Path(out.name).unlink(missing_ok=True)
        return record['access_token']


def rpc(session, method, params, sequence):
    packet = {'jsonrpc': '2.0', 'method': method, 'params': params}
    if sequence is not None:
        packet['id'] = sequence
    with session.post(RESOURCE, json=packet, timeout=(5, 20), stream=True, allow_redirects=False) as response:
        status(response)
        if method == 'initialize' and response.headers.get('Mcp-Session-Id'):
            session.headers['Mcp-Session-Id'] = response.headers['Mcp-Session-Id']
        if sequence is None:
            return None
        if response.headers.get('Content-Type','').startswith('text/event-stream'):
            size = 0
            for line in response.iter_lines(chunk_size=1024):
                size += len(line)
                if size > LIMIT:
                    raise SourceUnavailable('Reelly response exceeded the supported size')
                if line.startswith(b'data:'):
                    message = json.loads(line[5:])
                    if message.get('id') == sequence:
                        break
            else:
                raise SourceUnavailable('Incomplete Reelly response')
        else:
            message = json.loads(read_body(response, LIMIT))
    if message.get('id') != sequence or not isinstance(message.get('result'), dict):
        raise SourceUnavailable('Unconfirmed Reelly response')
    return message['result']


def project_card(row, detailed):
    if type(row.get('id')) is not int or not row.get('name'):
        raise SourceUnavailable('Reelly project identity is missing')
    keys = ('id','name','developer','construction_status_display','sale_status_display','completion_date',
            'min_price','max_price','price_currency','min_bedrooms','max_bedrooms','updated_at')
    card = {k: row[k] for k in keys if row.get(k) is not None and isinstance(row[k], (str, int, float))}
    for key in ('min_price','max_price'):
        if card.get(key) in (0, '0'):
            card.pop(key)
    card['url'] = 'https://app.reelly.ai/projects/' + str(row['id'])
    if detailed:
        plans = row.get('payment_plans') or []
        card['payment_plans'] = [{'name': x.get('name'), 'months_after_handover': x.get('months_after_handover')}
                                 for x in plans[:6] if isinstance(x, dict)]
        card['payment_plan_count'] = len(plans)
        card['overview_excerpt'] = str(row.get('short_description') or row.get('overview') or '')[:1400]
        card['unit_types'] = (row.get('available_unit_types_display') or [])[:12]
    return card


def read(org, args):
    method, params = arguments(args)
    path = credential_path(org)
    if not path or not path.is_file():
        raise PermissionError('Reelly is not connected for this company')
    try:
        with requests.Session() as session:
            session.headers.update({'Authorization': 'Bearer ' + bearer(path, org), 'Accept': 'application/json, text/event-stream'})
            init = rpc(session, 'initialize', {'protocolVersion':'2025-06-18','capabilities':{},
                       'clientInfo':{'name':'Al Saeb CRM - Salma','version':'1.0'}}, 1)
            session.headers['MCP-Protocol-Version'] = init['protocolVersion']
            rpc(session, 'notifications/initialized', {}, None)
            result = rpc(session, 'tools/call', {'name':method,'arguments':params}, 2)
        if result.get('isError'):
            raise SourceUnavailable('Reelly could not complete this lookup')
        data = json.loads(next(x['text'] for x in result['content'] if x.get('type') == 'text'))
        detail = method == 'get_project'
        if detail and data.get('id') != params['project_id']:
            raise SourceUnavailable('Reelly returned a different project')
        rows = [data] if detail else data['results']
        return {'source':'Reelly', 'captured_at':datetime.now(timezone.utc).isoformat(),
                'projects':[project_card(row, detail) for row in rows[:5]], 'total_matches':1 if detail else data.get('count'),
                'match': 'id' if detail else data.get('match'), 'relaxed': [] if detail else data.get('relaxed') or []}
    except (requests.RequestException, OSError, ValueError, TypeError, IndexError, KeyError, StopIteration) as exc:
        if isinstance(exc, PermissionError):
            raise
        raise SourceUnavailable('Reelly lookup was not confirmed') from exc



def direct_query(text):
    """Recognize only deliberate source lookups. Other questions use the normal assistant."""
    value = text.strip().rstrip('؟?').strip()
    source_name = r'(?:reelly|ريلل?ي|ريلّ?ي)'
    recent = r'(?:أحدث\s+(?:ال)?مشاريع|احدث\s+(?:ال)?مشاريع|آخر\s+(?:ال)?مشاريع|latest(?:\s+projects)?|recent(?:\s+projects)?)'
    if re.fullmatch(rf'{recent}\s+(?:(?:من|from)\s+)?{source_name}', value, re.I):
        return {'mode':'recent','name':None,'project_id':None}
    match = re.fullmatch(rf'{source_name}\s*[:：]\s*(.{{1,80}})', value, re.I)
    if not match:
        return None
    term = match.group(1).strip()
    if re.fullmatch(recent, term, re.I):
        return {'mode':'recent','name':None,'project_id':None}
    if re.fullmatch(r'\d{1,9}', term) and int(term):
        return {'mode':'project','name':None,'project_id':int(term)}
    args = {'mode':'name','name':term,'project_id':None}
    arguments(args)
    return args


def direct_reply(org, actor, args, language):
    from company_crm_tools import execute
    from company_workflows import WorkflowError
    from rental_access import enforced, status as license_status
    if enforced() and not license_status(org)['active']:
        raise WorkflowError('اشتراك الشركة لا يسمح بطلب جديد', 409)
    session = {'crm_org':org,'crm_actor':actor,'crm_persona':'salma','enable_crm':True}
    if not enabled(session):
        raise WorkflowError('اتصال سلمى بريللي غير مفعّل لهذه الشركة', 503)
    try:
        data = execute(TOOL, args, session)
    except SourceUnavailable as exc:
        raise WorkflowError('تعذر السحب المباشر من ريللي. ' + str(exc), 503) from exc
    except PermissionError as exc:
        raise WorkflowError('حسابك لا يملك صلاحية قراءة ريللي مع سلمى', 403) from exc
    en = language == 'en'
    when = datetime.fromisoformat(data['captured_at']).astimezone(ZoneInfo('Asia/Dubai')).strftime('%Y-%m-%d %H:%M')
    rows = data['projects']
    header = f'Reelly · {when} Dubai time' if en else f'ريللي · {when} بتوقيت دبي'
    if data['match'] in ('approximate','relaxed'):
        header += '\n' + ('Closest results' if en else 'أقرب نتائج للاسم المطلوب')
    if not rows:
        header += '\n' + ('No matching projects returned.' if en else 'ريللي ما رجّعتش مشاريع مطابقة للبحث.')
    if isinstance(data['total_matches'], int) and args['mode'] != 'project':
        count = data['total_matches']
        header += '\n' + (f'Showing {len(rows)} of {count} projects.' if en else f'المعروض {len(rows)} من {count} مشروع.')
    blocks = [header]
    for row in rows:
        facts = [row['name']]
        for field, label in [('developer','Developer' if en else 'المطوّر'),('sale_status_display','Sale status' if en else 'حالة البيع'),
                             ('updated_at','Updated by Reelly' if en else 'آخر تحديث في ريللي')]:
            if row.get(field):
                facts.append(f'{label}: {row[field]}')
        if row.get('min_price') and row.get('price_currency'):
            price = row['min_price']
            amount = format(price, ',') if isinstance(price, (int,float)) else str(price)
            facts.append(('From ' if en else 'السعر من ') + amount + ' ' + row['price_currency'])
        facts.append(row['url'])
        blocks.append('\n'.join(facts))
    return {'reply':'\n\n'.join(blocks), 'cost_usd':0, 'provider':'reelly',
            'source':'Reelly', 'captured_at':data['captured_at'], 'project_ids':[r['id'] for r in rows]}

