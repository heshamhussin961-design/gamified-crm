"""
إدارة بوت الواتساب — `/admin/bot`.

⚠️ ليه (مراجعة ١٥ سبتمبر ٢٠٢٦):

  • **البوت بيسكت في وش عميل حقيقي ومحدش بيعرف.** لما الموديل يصنّف
    حد غلط (بيّاع/شخصي) أو الرقم ليه كلام قديم مع الشركة، المحادثة
    بتتقفل في صمت. الغلطة في الاتجاه ده بتخسّر عميل من غير أي أثر.
    هنا القايمة كلها بسبب كل واحدة وزرار «رجّع البوت».
  • **البوت مايعرفش الشركة.** «معلومات الشركة» بتتكتب هنا وبتتحقن في
    برومبت يوسف (bot_agents.company_knowledge).
  • **مواعيد الحجز** (bot_booking.py): أيام وساعات الشغل + المواعيد الجاية.
"""
from datetime import datetime, timedelta, timezone

from flask import Blueprint, render_template, request

from core import (audit_log, check_role, db, error_response, get_setting, logger,
                  set_setting, success_response)

bp = Blueprint('bot_admin', __name__)

_REASONS = {
    'vendor': 'بيّاع / عرض خدمة', 'developer_sales': 'مندوب مطوّر', 'broadcast': 'رسالة جماعية',
    'personal': 'رسالة شخصية', 'opt_out': 'طلب مايتبعتلوش', 'human': 'موظف رد بنفسه',
    'prior_chat': 'رقم ليه كلام قديم مع الشركة', 'legacy': 'محادثة قديمة قبل حارس البوت',
}
_MAX_KNOWLEDGE = 8000


@bp.route('/admin/bot')
def bot_admin_page():
    return render_template('bot-admin.html')


@bp.route('/api/admin/bot/knowledge', methods=['GET'])
@check_role(['owner', 'admin'])
def get_knowledge():
    return success_response({'text': get_setting('bot_company_knowledge', '') or '',
                             'max': _MAX_KNOWLEDGE})


@bp.route('/api/admin/bot/knowledge', methods=['PUT'])
@check_role(['owner', 'admin'])
@audit_log('bot_knowledge_update', 'app_settings')
def put_knowledge():
    text = str((request.json or {}).get('text') or '')
    if len(text) > _MAX_KNOWLEDGE:
        return error_response(f'النص أطول من {_MAX_KNOWLEDGE} حرف', 400)
    set_setting('bot_company_knowledge', text.strip(), getattr(request, 'user_id', None))
    return success_response({'saved': True})


def _reason(conv):
    cd = conv.get('customer_data') or {}
    if conv.get('state') == 'active' and not cd.get('_gate'):
        return 'legacy'
    if cd.get('_optout'):
        return 'opt_out'
    return cd.get('_sender') or 'unknown'


@bp.route('/api/admin/bot/silenced', methods=['GET'])
@check_role(['owner', 'admin'])
def silenced_list():
    days = min(int(request.args.get('days', 30)), 180)
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    try:
        rows = db.table('bot_conversations').select(
            'id, whatsapp_number, state, customer_data, last_message_at, created_at'
        ).gte('last_message_at', since).order('last_message_at', desc=True).limit(300).execute().data or []
    except Exception:
        logger.error('قايمة السكوت: تعذّر القراءة', exc_info=True)
        return error_response('تعذّر قراءة المحادثات', 503)
    out = []
    for c in rows:
        cd = c.get('customer_data') or {}
        silenced = c.get('state') in ('closed', 'rejected') or (
            c.get('state') == 'active' and not cd.get('_gate'))
        if not silenced:
            continue
        r = _reason(c)
        last_msg = ''
        try:
            m = db.table('bot_messages').select('content').eq('conversation_id', c['id']).eq(
                'role', 'user').order('created_at', desc=True).limit(1).execute().data or []
            last_msg = (m[0].get('content') or '')[:200] if m else ''
        except Exception:
            logger.debug('قايمة السكوت: آخر رسالة مش متاحة لـ%s', c['id'], exc_info=True)
        out.append({'id': c['id'], 'phone': c.get('whatsapp_number'), 'reason': r,
                    'reason_ar': _REASONS.get(r, r), 'last_message': last_msg,
                    'at': c.get('last_message_at') or c.get('created_at')})
    return success_response({'items': out})


@bp.route('/api/admin/bot/silenced/<conv_id>/restore', methods=['POST'])
@check_role(['owner', 'admin'])
@audit_log('bot_conversation_restore', 'bot_conversations')
def silenced_restore(conv_id):
    """يرجّع البوت يرد على المحادثة — عكس السكوت بكل أنواعه."""
    try:
        r = db.table('bot_conversations').select('id, customer_data').eq('id', conv_id).limit(1).execute()
    except Exception:
        logger.error('رجوع البوت: تعذّر القراءة', exc_info=True)
        return error_response('تعذّر القراءة', 503)
    if not r.data:
        return error_response('المحادثة مش موجودة', 404)
    cd = dict(r.data[0].get('customer_data') or {})
    for k in ('_optout', '_human'):
        cd.pop(k, None)
    cd['_gate'] = 'ok'
    cd['_sender'] = 'customer'
    cd['_restored_by'] = getattr(request, 'user_id', None)
    db.table('bot_conversations').update({'state': 'active', 'customer_data': cd}).eq('id', conv_id).execute()
    return success_response({'restored': True})


@bp.route('/api/admin/bot/booking', methods=['GET'])
@check_role(['owner', 'admin'])
def booking_get():
    import bot_booking
    now = datetime.now(timezone.utc).isoformat()
    upcoming = []
    try:
        upcoming = db.table('appointments').select(
            'id, starts_at, customer_phone, employee_id, status, reminded_at'
        ).eq('status', 'booked').gte('starts_at', now).order('starts_at').limit(50).execute().data or []
    except Exception:
        logger.warning('المواعيد: تعذّر القراءة (المايجريشن اتشغّل؟)', exc_info=True)
    names = {}
    ids = sorted({a['employee_id'] for a in upcoming if a.get('employee_id')})
    if ids:
        try:
            for e in db.table('employees').select('id, full_name').in_('id', ids).execute().data or []:
                names[e['id']] = e.get('full_name')
        except Exception:
            logger.debug('المواعيد: أسماء الموظفين مش متاحة', exc_info=True)
    for a in upcoming:
        a['employee_name'] = names.get(a.get('employee_id'), '')
        a['when'] = bot_booking.fmt_slot(a['starts_at'])
    return success_response({'settings': bot_booking.settings(), 'upcoming': upcoming})


@bp.route('/api/admin/bot/booking', methods=['PUT'])
@check_role(['owner', 'admin'])
@audit_log('bot_booking_settings', 'app_settings')
def booking_put():
    import bot_booking
    d = request.json or {}
    cfg = dict(bot_booking.DEFAULT_SETTINGS)
    try:
        cfg['enabled'] = bool(d.get('enabled', True))
        cfg['weekdays'] = sorted({int(x) for x in d.get('weekdays', cfg['weekdays']) if 0 <= int(x) <= 6})
        cfg['start_hour'] = int(d.get('start_hour', cfg['start_hour']))
        cfg['end_hour'] = int(d.get('end_hour', cfg['end_hour']))
        cfg['slot_minutes'] = int(d.get('slot_minutes', cfg['slot_minutes']))
        cfg['min_lead_hours'] = int(d.get('min_lead_hours', cfg['min_lead_hours']))
        cfg['days_ahead'] = int(d.get('days_ahead', cfg['days_ahead']))
    except (TypeError, ValueError):
        return error_response('قيم غير صالحة', 400)
    if not (0 <= cfg['start_hour'] < cfg['end_hour'] <= 24) or not cfg['weekdays']:
        return error_response('الساعات أو الأيام غير صالحة', 400)
    if cfg['slot_minutes'] not in (15, 30, 45, 60, 90, 120) or not (1 <= cfg['days_ahead'] <= 14):
        return error_response('مدة الميعاد أو عدد الأيام غير صالح', 400)
    set_setting('bot_booking', cfg, getattr(request, 'user_id', None))
    return success_response({'settings': cfg})
