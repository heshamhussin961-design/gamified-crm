"""عميل Tap Payments (goSell) — بوابة الدفع الإماراتية.

نقطة دخول واحدة: create_charge / retrieve_charge / webhook_charge_id.
الهوستد تشيك آوت (src_all) بيعرض الكروت + Apple Pay + تابي + تمارا
تلقائي حسب اللي مفعّل في حساب التاجر — من غير تكامل منفصل لكل طريقة.

الأمان: الويبهوك مش بنثق في جسمه؛ بناخد الـcharge id ونعيد جلبه من Tap
بمفتاحنا السري (retrieve_charge) — الرد ده هو المصدر الموثوق للحالة.

كل الدوال بتفشل بلطف لو المفتاح مش متظبط (بترجّع ok=False) عشان النظام
يفضل شغّال في التطوير من غير دفع.
"""
import logging
import os

import requests

log = logging.getLogger('tap_client')
_BASE = 'https://api.tap.company/v2'
_TIMEOUT = 20


def _secret():
    return os.getenv('TAP_SECRET_KEY', '').strip()


def enabled() -> bool:
    return bool(_secret())


def _headers():
    return {'Authorization': f'Bearer {_secret()}', 'Content-Type': 'application/json'}


def create_charge(amount, currency, customer, redirect_url, description='',
                  metadata=None, post_url=None):
    """بينشئ عملية دفع ويرجّع {ok, url, id, raw}. url = صفحة الدفع للعميل."""
    if not enabled():
        return {'ok': False, 'skipped': True, 'error': 'TAP_SECRET_KEY مش متظبط'}
    body = {
        'amount': round(float(amount), 2),
        'currency': currency,
        'customer': customer,                 # {first_name, email, phone?}
        'source': {'id': 'src_all'},          # كل الطرق المفعّلة (كروت/تابي/تمارا)
        'redirect': {'url': redirect_url},
        'description': description or 'دفعة',
        'metadata': metadata or {},
    }
    if post_url:
        body['post'] = {'url': post_url}      # ويبهوك سيرفر-لسيرفر
    try:
        r = requests.post(f'{_BASE}/charges', json=body, headers=_headers(), timeout=_TIMEOUT)
        d = r.json()
        url = ((d.get('transaction') or {}).get('url'))
        if r.status_code == 200 and url:
            return {'ok': True, 'url': url, 'id': d.get('id'), 'status': d.get('status'), 'raw': d}
        return {'ok': False, 'error': d.get('errors') or d.get('message') or d, 'raw': d}
    except Exception as e:
        log.warning('Tap create_charge فشل: %s', e)
        return {'ok': False, 'error': str(e)}


def retrieve_charge(charge_id):
    """بيجيب حالة عملية من Tap — المصدر الموثوق (بيتنده بعد الويبهوك)."""
    if not enabled() or not charge_id:
        return {'ok': False, 'skipped': not enabled()}
    try:
        r = requests.get(f'{_BASE}/charges/{charge_id}', headers=_headers(), timeout=_TIMEOUT)
        d = r.json()
        if r.status_code == 200:
            return {'ok': True, 'id': d.get('id'), 'status': d.get('status'),
                    'amount': d.get('amount'), 'currency': d.get('currency'),
                    'metadata': d.get('metadata') or {}, 'raw': d}
        return {'ok': False, 'error': d, 'raw': d}
    except Exception as e:
        log.warning('Tap retrieve_charge فشل: %s', e)
        return {'ok': False, 'error': str(e)}


def webhook_charge_id(payload: dict):
    """بيطلّع الـcharge id من جسم الويبهوك (عشان نعيد جلبه ونتأكد)."""
    if not isinstance(payload, dict):
        return None
    return payload.get('id') or ((payload.get('charge') or {}).get('id'))
