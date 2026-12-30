"""
شاشة «صحة النظام» — `/admin/health`.

⚠️ ليه: لحد ١٥ سبتمبر ٢٠٢٦ الطريقة الوحيدة لمعرفة حالة النظام كانت قناة
ديسكورد. ويومها اتضح إن نصها كان كداب (اختبار بعت «النسخة الاحتياطية
فاضية»، وزاحف بحث بعت «الواجهة وقعت عند موظف»)، والعطل الحقيقي (صفحة
الأدمن وقفت عند موظف) وصل كـ٤ إنذارات بالنتيجة ومفيش ولا واحد بالسبب.
ولا حد يقدر يجاوب بسرعة: آخر نسخة احتياطية امتى؟ الواتساب متصل؟ البوت
رد على حد النهارده؟

الشاشة بتقرا من حاجات موجودة بالفعل — مفيش جدول جديد ولا migration:
  • `_system/alerts.jsonl`      ← alerting.py بيكتب فيه كل إنذار خرج
  • `clienterr.log`             ← /api/_clientlog (أعطال المتصفح)
  • `_system/backup_status.json`← scripts/backup.sh آخر كل تشغيل
  • `system_error_logs`         ← أخطاء السيرفر
  • `wa_accounts` / `wa_messages` / `bot_messages` / `bot_conversations`
"""
import json
import os
from datetime import datetime, timedelta, timezone

from flask import Blueprint, render_template, request

import core
from source_health import source_summary, timestamp as _parse_iso
from core import check_role, db, logger, success_response

bp = Blueprint('system_health', __name__)

_CRAWLERS = ('bot/', 'bot.htm', 'crawler', 'spider', 'googlebot', 'bingbot',
             'headlesschrome', 'lighthouse')


def _uploads():
    return os.getenv('FILE_STORAGE_PATH', '/app/uploads')


def _tail_lines(path, max_bytes=2_000_000):
    """آخر جزء من ملف كبير — السجل ممكن يوصل ٢٠ ميجا."""
    try:
        with open(path, 'rb') as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            return f.read().decode('utf-8', 'replace').splitlines()
    except OSError as e:
        logger.debug('صحة النظام: الملف مش متاح %s: %s', path, e)
        return []


def _alerts(now):
    out = []
    for ln in _tail_lines(os.path.join(_uploads(), '_system', 'alerts.jsonl'), 300_000):
        try:
            d = json.loads(ln)
        except ValueError:
            logger.debug('صحة النظام: سطر إنذار مش JSON')
            continue
        if not isinstance(d, dict):
            continue
        at = _parse_iso(d.get('at'))
        if at and timedelta(0) <= now - at <= timedelta(days=7):
            out.append({'at': d.get('at'), 'title': d.get('title'), 'body': d.get('body')})
    day = sum(1 for a in out if now - _parse_iso(a['at']) <= timedelta(days=1))
    return {'last_24h': day, 'last_7d': len(out), 'recent': out[-15:][::-1]}


def _client_errors(now):
    """أعطال المتصفح الحقيقية: من غير تسجيل الإشعارات، الزواحف، والنتائج (cascade)."""
    counts = {'errors': 0, 'page_dead': 0, 'resource': 0}
    recent = []
    for ln in _tail_lines(os.path.join(_uploads(), 'clienterr.log')):
        head, _, payload = ln.rpartition(' | ')
        if not payload.startswith('{'):
            continue
        try:
            d = json.loads(payload)
        except ValueError:
            logger.debug('صحة النظام: سطر clienterr مش JSON')
            continue
        if not isinstance(d, dict):
            continue
        kind = d.get('kind')
        if kind not in ('error', 'promise', 'page-dead', 'resource'):
            continue
        at = _parse_iso(d.get('at'))
        if not at or not timedelta(0) <= now - at <= timedelta(days=1):
            continue
        ua = str(d.get('ua') or '').lower()
        if d.get('cascade') or any(c in ua for c in _CRAWLERS):
            continue
        if kind == 'page-dead':
            counts['page_dead'] += 1
        elif kind == 'resource':
            counts['resource'] += 1
        else:
            counts['errors'] += 1
        who = head.split(' | ', 1)[1] if ' | ' in head else ''
        recent.append({'at': d.get('at'), 'kind': kind, 'who': who,
                       'message': str(d.get('message') or '')[:160],
                       'source': str(d.get('source') or '').split('/')[-1][:80],
                       'page': d.get('page')})
    counts['recent'] = recent[-10:][::-1]
    return counts


def _backup(now):
    try:
        with open(os.path.join(_uploads(), '_system', 'backup_status.json'), encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        logger.info('صحة النظام: حالة النسخة الاحتياطية مش متاحة: %s', e)
        return {'known': False}
    if not isinstance(d, dict):
        return {'known': False}
    at = _parse_iso(d.get('at'))
    age_h = round((now - at).total_seconds() / 3600, 1) if at else None
    uploaded = d.get('remote_uploaded')
    return {'known': True, 'at': at.isoformat() if at else None, 'ok': d.get('ok') is True,
            'age_hours': age_h, 'stale': not at or not timedelta(0) <= now - at <= timedelta(hours=26),
            'db_bytes': d.get('db_bytes'), 'remote': d.get('remote') is True,
            'remote_uploaded': uploaded if isinstance(uploaded, bool) else None,
            'copies': d.get('copies')}


def _server_errors(now):
    since = (now - timedelta(days=1)).isoformat()
    try:
        r = db.table('system_error_logs').select('created_at, error_message, endpoint', count='exact').gte(
            'created_at', since).order('created_at', desc=True).limit(8).execute()
        rows = r.data or []
        count = getattr(r, 'count', None)
    except Exception:
        logger.warning('صحة النظام: تعذّر قراءة system_error_logs', exc_info=True)
        return {'known': False}
    return {'known': True, 'last_24h': count if count is not None else len(rows),
            'recent': [{'at': x.get('created_at'), 'endpoint': x.get('endpoint'),
                        'message': str(x.get('error_message') or '')[:160]} for x in rows[:8]]}


def _last(table, filters, col):
    q = db.table(table).select(col)
    for k, v in filters:
        q = q.eq(k, v)
    r = q.order(col, desc=True).limit(1).execute()
    return (r.data or [{}])[0].get(col)


def _whatsapp(now):
    out = {'known': True}
    try:
        accs = db.table('wa_accounts').select('label, status, bot_enabled').execute().data or []
        out['accounts'] = [{'label': a.get('label'), 'status': a.get('status'),
                            'bot_enabled': bool(a.get('bot_enabled'))} for a in accs]
        out['last_inbound'] = _last('wa_messages', [('direction', 'inbound')], 'ts')
        out['cloud_configured'] = bool(os.getenv('WHATSAPP_PHONE_ID') and os.getenv('WHATSAPP_TOKEN'))
        sent = (db.table('whatsapp_messages').select('created_at').eq('direction', 'outbound')
                .in_('wa_status', ['sent', 'delivered', 'read']).order('created_at', desc=True)
                .limit(1).execute())
        out['last_timeline_outbound'] = (sent.data or [{}])[0].get('created_at')
        out['last_bot_reply'] = _last('bot_messages', [('role', 'bot')], 'created_at')
        since = (now - timedelta(days=1)).isoformat()
        convs = db.table('bot_conversations').select('state').gte(
            'last_message_at', since).execute().data or []
        out['conversations_24h'] = len(convs)
        out['silenced_24h'] = sum(1 for c in convs if c.get('state') in ('closed', 'rejected'))
        out['bot_env_enabled'] = os.getenv('WA_BOT_ENABLED', '').strip().lower() in (
            '1', 'true', 'yes', 'on')
    except Exception:
        logger.warning('صحة النظام: تعذّر قراءة حالة الواتساب', exc_info=True)
        return {'known': False}
    return out


def _funnel(now):
    """
    المسار كامل آخر ٣٠ يوم: محادثات عملاء ← ليدز ← مواعيد ← صفقات،
    ووقت أول رد بشري بعد التحويل.

    ⚠️ من غير الأرقام دي أي تعديل في البوت كان مبني على مراجعة بالعين —
    مانعرفش لو التعديل خلّى محادثات أكتر تبقى ليدز ولا أقل.
    """
    since = (now - timedelta(days=30)).isoformat()
    out = {'known': True}
    try:
        convs = db.table('bot_conversations').select(
            'customer_data, handed_off_at').gte('created_at', since).limit(2000).execute().data or []
        customers = [c for c in convs if (c.get('customer_data') or {}).get('_sender') == 'customer'
                     or (c.get('customer_data') or {}).get('_human')]
        out['conversations'] = len(customers)
        out['handoffs'] = sum(1 for c in convs if c.get('handed_off_at'))
        waits = []
        for c in convs:
            cd = c.get('customer_data') or {}
            a, b = _parse_iso(c.get('handed_off_at')), _parse_iso(cd.get('_human_at'))
            if a and b and b >= a.replace(tzinfo=a.tzinfo or timezone.utc):
                waits.append((b - a.replace(tzinfo=a.tzinfo or timezone.utc)).total_seconds() / 60)
        waits.sort()
        out['agent_reply_median_min'] = round(waits[len(waits) // 2]) if waits else None
        out['agent_reply_samples'] = len(waits)
        leads = db.table('leads').select('status').eq('source_detail', 'بوت يوسف').gte(
            'created_at', since).limit(2000).execute().data or []
        out['leads'] = len(leads)
        out['won'] = sum(1 for x in leads if x.get('status') == 'closed_won')
        try:
            appts = db.table('appointments').select('id').gte('created_at', since).limit(2000).execute().data or []
            out['appointments'] = len(appts)
        except Exception:
            logger.info('صحة النظام: جدول المواعيد مش متاح لسه')
            out['appointments'] = None
    except Exception:
        logger.warning('صحة النظام: تعذّر حساب المسار', exc_info=True)
        return {'known': False}
    return out


def _now():
    return datetime.now(timezone.utc)


def _operations(now):
    org = core.get_tenant() or core._org_for_user(request.user_id)
    snapshot = core.get_setting("source_refresh_server:" + str(org), None, fresh=True) if org else None
    agents = {"known": False}
    if org:
        import company_workflow_store
        try:
            agents = {"known": True, **company_workflow_store.operations(org, request.user_id)}
        except Exception:
            logger.warning("Could not read agent operation counters", exc_info=True)
    return {"sources": source_summary(snapshot, now), "agents": agents}


@bp.route('/admin/health')
def system_health_page():
    # الصفحة نفسها مابتعرضش بيانات — البيانات من الـAPI تحت بتوكن الأدمن.
    return render_template('system-health.html')


@bp.route('/api/admin/system-health', methods=['GET'])
@check_role(['owner', 'admin'])
def system_health_api():
    now = _now()
    return success_response({
        'generated_at': now.isoformat(),
        'operations': _operations(now),
        'alerts': _alerts(now),
        'client_errors': _client_errors(now),
        'server_errors': _server_errors(now),
        'backup': _backup(now),
        'whatsapp': _whatsapp(now),
        'funnel': _funnel(now),
    })
