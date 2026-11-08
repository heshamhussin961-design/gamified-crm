"""modules/billing_tap.py — الدفع عبر Tap Payments (كروت + تابي + تمارا).

مسارات:
  POST /api/billing/tap/checkout   ← ينشئ عملية دفع ويرجّع لينك صفحة الدفع
  POST /api/billing/webhooks/tap   ← Tap بتنده عليه؛ بنعيد جلب العملية ونتأكد
  GET  /billing/return             ← صفحة رجوع العميل بعد الدفع

الأمان: مابنثقش في جسم الويبهوك — بناخد الـcharge id ونعيد جلبه من Tap
بمفتاحنا السري (المصدر الموثوق). التسجيل idempotent في جدول tap_charges.
"""
import re
from html import escape

from flask import Blueprint, request

import tap_client
import rental_billing as rental
import rental_access
import core
from core import (db, error_response, logger, quiet, 
                  success_response, check_role, require_auth)

bp = Blueprint('billing_tap', __name__)

def _organization():
    org = core.get_tenant() or core._org_for_user(request.user_id)
    if not org: raise rental.RentalError('الشركة غير محددة', 403)
    return str(org)


@bp.route('/api/billing/rental', methods=['GET'])
@check_role(['owner'])
def rental_settings():
    try:
        org = _organization()
        return success_response({'plans': rental.plans(org, request.user_id),
            'can_manage': rental.operator(request.user_id), 'gateway_ready': tap_client.enabled(),
            'subscription': rental.subscription(org),'access':rental_access.status(org)})
    except rental.RentalError as exc: return error_response(str(exc), exc.status)
    except Exception:
        logger.exception('Rental settings unavailable')
        return error_response('تعذر قراءة إعدادات الاشتراك', 503)


@bp.route('/api/access',methods=['GET'])
@require_auth
def installation_access_status():
    try:return success_response(rental_access.status(_organization()))
    except Exception:return error_response('تعذر تأكيد حالة الاشتراك',503)


@bp.route('/api/billing/rental/access',methods=['PUT'])
@check_role(['owner'])
def installation_access_save():
    try:return success_response(rental_access.save(_organization(),request.user_id,request.get_json(silent=True)))
    except rental.RentalError as exc:return error_response(str(exc),exc.status)
    except Exception:
        logger.exception('Installation entitlement update failed')
        return error_response('تعذر حفظ حالة الترخيص؛ حدّث الصفحة قبل المحاولة',503)


@bp.route('/api/billing/rental/plans', methods=['POST'])
@bp.route('/api/billing/rental/plans/<uuid:plan_id>', methods=['PUT'])
@check_role(['owner'])
def rental_plan_save(plan_id=None):
    try: return success_response(rental.save_plan(_organization(), request.user_id, request.get_json(silent=True), plan_id))
    except rental.RentalError as exc: return error_response(str(exc), exc.status)
    except Exception:
        logger.exception('Rental plan save failed')
        return error_response('تعذر حفظ الخطة؛ حدّث الصفحة قبل المحاولة', 503)


def _record_charge(charge_id, status, amount, currency, metadata):
    """تسجيل/تحديث عملية (idempotent). بيرجّع True لو دي أول مرة تتسجّل CAPTURED."""
    row = {'id': charge_id, 'status': status, 'amount': amount,
           'currency': currency, 'metadata': metadata or {}}
    with quiet('تسجيل عملية Tap'):
        existing = db.table('tap_charges').select('status').eq('id', charge_id).execute().data
        if existing:
            db.table('tap_charges').update({'status': status}).eq('id', charge_id).execute()
            return existing[0].get('status') != 'CAPTURED' and status == 'CAPTURED'
        db.table('tap_charges').insert(row).execute()
        return status == 'CAPTURED'
    return False


@bp.route('/api/billing/tap/checkout', methods=['POST'])
@check_role(['owner'])
def tap_checkout():
    """Price comes only from the operator's active plan, never from the browser."""
    user = getattr(request, 'user', None)
    email = user.get('email') if isinstance(user, dict) else getattr(user, 'email', None)
    if not email: return error_response('الحساب محتاج بريد مؤكد قبل الدفع', 409)
    try:
        row = rental.checkout(_organization(), request.user_id, request.get_json(silent=True),
                              {'first_name': 'Customer', 'email': email}, tap_client)
        return success_response({'url': row.get('checkout_url'), 'charge_id': row.get('provider_charge'),
                                 'order_id': str(row['id']), 'state': row['state']})
    except rental.RentalError as exc: return error_response(str(exc), exc.status)
    except Exception:
        logger.exception('Rental checkout failed')
        return error_response('تعذر تأكيد طلب الدفع؛ لا تكرره قبل مراجعة حالته', 503)


@bp.route('/api/billing/webhooks/tap', methods=['POST'])
def tap_webhook():
    """Tap بتنده هنا. مابنثقش في الجسم — بنعيد جلب العملية ونتأكد."""
    payload = request.get_json(silent=True) or {}
    cid = tap_client.webhook_charge_id(payload)
    # ما بنثقش في الجسم: صيغة صارمة للـid (رفض القمامة بدري) + إعادة الجلب للتأكد
    if not cid or not re.fullmatch(r'chg_[A-Za-z0-9_]{1,64}', cid):
        return error_response('charge id غير صالح', 400)
    chg = tap_client.retrieve_charge(cid)          # المصدر الموثوق (مفتاحنا السري)
    if not chg.get('ok'):
        logger.warning('Tap webhook: ماقدرناش نجيب العملية %s', cid)
        return error_response('تعذّر التأكيد', 502)
    if chg.get('id') != cid: return error_response('مرجع الدفع لا يطابق رد البوابة', 409)
    if (chg.get('metadata') or {}).get('purpose') == 'crm_rental':
        try: return success_response(rental.apply_receipt(chg))
        except rental.RentalError as exc: return error_response(str(exc), exc.status)
    newly_paid = _record_charge(cid, chg['status'], chg.get('amount'),
                                chg.get('currency'), chg.get('metadata'))
    if newly_paid:
        logger.info('Tap: دفعة ناجحة %s — %s %s (%s)', cid, chg.get('amount'),
                    chg.get('currency'), (chg.get('metadata') or {}).get('purpose'))
        # TODO(تفعيل): هنا بنفعّل الاشتراك/نسجّل الإيصال حسب purpose.
    return success_response({'status': chg['status']})


@bp.route('/billing/return', methods=['GET'])
def billing_return():
    """صفحة رجوع العميل بعد الدفع — بتعرض النتيجة."""
    cid = request.args.get('tap_id') or request.args.get('charge_id') or ''
    # معرّف Tap حروف وأرقام وشرطة سفلية بس — أي حاجة غير كده نرفضها (ضد XSS)
    if not re.fullmatch(r'chg_[A-Za-z0-9_]{1,64}', cid):
        cid = ''
    status = 'UNKNOWN'
    if cid:
        chg = tap_client.retrieve_charge(cid)
        if chg.get('ok'):
            status = chg['status']
            if (chg.get('metadata') or {}).get('purpose') == 'crm_rental':
                try:
                    if chg.get('id') != cid: raise rental.RentalError('مرجع الدفع غير مطابق')
                    rental.apply_receipt(chg)
                except rental.RentalError:
                    logger.warning('Rental payment needs reconciliation: %s', cid)
                    status = 'REVIEW_REQUIRED'
    ok = status == 'CAPTURED'
    msg = '✅ تم الدفع بنجاح' if ok else ('⏳ الدفع قيد المعالجة' if status in ('INITIATED', 'IN_PROGRESS') else '❌ لم يكتمل الدفع')
    color = '#16a34a' if ok else ('#d97706' if not ok and status != 'UNKNOWN' else '#dc2626')
    return (f'<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>نتيجة الدفع</title></head>'
            f'<body style="font-family:system-ui,Segoe UI,sans-serif;background:#0b1220;color:#fff;'
            f'display:flex;align-items:center;justify-content:center;height:100vh;margin:0;text-align:center">'
            f'<div><div style="font-size:48px;margin-bottom:12px">{"✅" if ok else "⏳" if status in ("INITIATED","IN_PROGRESS") else "❌"}</div>'
            f'<h1 style="color:{color};font-size:22px;margin:0 0 8px">{msg}</h1>'
            f'<p style="color:#94a3b8">رقم العملية: {escape(cid) if cid else "—"}</p>'
            f'<a href="/admin" style="color:#2563EB">الرجوع للنظام</a></div></body></html>')
