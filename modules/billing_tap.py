"""modules/billing_tap.py — الدفع عبر Tap Payments (كروت + تابي + تمارا).

مسارات:
  POST /api/billing/tap/checkout   ← ينشئ عملية دفع ويرجّع لينك صفحة الدفع
  POST /api/billing/webhooks/tap   ← Tap بتنده عليه؛ بنعيد جلب العملية ونتأكد
  GET  /billing/return             ← صفحة رجوع العميل بعد الدفع

الأمان: مابنثقش في جسم الويبهوك — بناخد الـcharge id ونعيد جلبه من Tap
بمفتاحنا السري (المصدر الموثوق). التسجيل idempotent في جدول tap_charges.
"""
import os
import re
from html import escape

from flask import Blueprint, request

import tap_client
from core import (db, error_response, logger, quiet, require_auth,
                  success_response)

bp = Blueprint('billing_tap', __name__)

_CURRENCY = os.getenv('BILLING_CURRENCY', 'AED')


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
@require_auth
def tap_checkout():
    """ينشئ عملية دفع ويرجّع لينك الدفع. body: {amount, description?, purpose?}."""
    if not tap_client.enabled():
        return error_response('بوابة الدفع مش متظبطة (TAP_SECRET_KEY)', 503)
    body = request.get_json(silent=True) or {}
    try:
        amount = float(body.get('amount') or 0)
    except (TypeError, ValueError):
        return error_response('قيمة الدفع غير صحيحة', 400)
    # ⚠️ لمّا يتوصّل زرار الاشتراك: السعر لازم يتحسب في السيرفر من pricing_tiers
    #    حسب عدد الموظفين — مش من جسم الطلب (عشان العميل مايدفعش أقل).
    if amount <= 0 or amount > 1_000_000:
        return error_response('قيمة الدفع غير صحيحة', 400)

    # ⚠️ لازم رابط موثوق مش من هيدر Host (قابل للتزوير → تحويل الدفع/الويبهوك
    #    لدومين المهاجم). provision بيحط PUBLIC_URL لكل شركة.
    base = (os.getenv('PUBLIC_URL') or '').rstrip('/')
    if not base:
        base = request.host_url.rstrip('/')
        if base.startswith('http://') and not request.host.startswith(('localhost', '127.')):
            base = 'https://' + base[7:]
    user = getattr(request, 'user', None)

    def _u(obj, name, default=None):
        if obj is None:
            return default
        if isinstance(obj, dict):
            return obj.get(name, default)
        return getattr(obj, name, default)

    meta_u = _u(user, 'user_metadata') or {}
    full_name = (meta_u.get('full_name') if isinstance(meta_u, dict) else None) or 'عميل'
    email = _u(user, 'email') or 'billing@barq360.ae'
    customer = {'first_name': str(full_name)[:40], 'email': email}
    meta = {'purpose': body.get('purpose') or 'subscription',
            'user_id': getattr(request, 'user_id', None)}

    res = tap_client.create_charge(
        amount=amount, currency=body.get('currency') or _CURRENCY,
        customer=customer, redirect_url=f'{base}/billing/return',
        post_url=f'{base}/api/billing/webhooks/tap',
        description=body.get('description') or 'اشتراك برق', metadata=meta)
    if not res.get('ok'):
        logger.error('Tap checkout فشل: %s', res.get('error'))
        return error_response('ماقدرناش نبدأ الدفع — حاول تاني', 502)
    with quiet('تسجيل عملية مبدئية'):
        _record_charge(res['id'], res.get('status') or 'INITIATED', amount,
                       body.get('currency') or _CURRENCY, meta)
    return success_response({'url': res['url'], 'charge_id': res['id']}, 'اتفتح الدفع')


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
