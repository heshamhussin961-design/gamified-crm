"""
📲 WhatsApp-via-QR gateway client (Baileys).

Thin HTTP wrapper around the Node gateway service that holds the live
WhatsApp Web sockets (one per linked account). Every method fails
gracefully when the gateway isn't configured/reachable, returning
{"ok": False, "skipped": True} so the CRM stays usable without it.

Env vars:
  WA_GATEWAY_URL     -- e.g. http://localhost:8088
  WA_GATEWAY_SECRET  -- shared secret sent as X-Gateway-Secret
"""

import logging
import os

import requests

log = logging.getLogger('alsaeb')

GATEWAY_URL    = os.getenv('WA_GATEWAY_URL', '').rstrip('/')
GATEWAY_SECRET = os.getenv('WA_GATEWAY_SECRET', '')
_TIMEOUT = 10


def _configured() -> bool:
    return bool(GATEWAY_URL)


def _headers() -> dict:
    return {'X-Gateway-Secret': GATEWAY_SECRET, 'Content-Type': 'application/json'}


def _post(path: str, payload: dict | None = None) -> dict:
    if not _configured():
        return {'ok': False, 'skipped': True, 'reason': 'gateway_not_configured'}
    try:
        r = requests.post(f"{GATEWAY_URL}{path}", json=payload or {},
                          headers=_headers(), timeout=_TIMEOUT)
        data = r.json() if r.content else {}
        return {'ok': r.ok, **(data if isinstance(data, dict) else {'data': data})}
    except requests.RequestException as e:
        return {'ok': False, 'error': str(e)}


def _get(path: str) -> dict:
    if not _configured():
        return {'ok': False, 'skipped': True, 'reason': 'gateway_not_configured'}
    try:
        r = requests.get(f"{GATEWAY_URL}{path}", headers=_headers(), timeout=_TIMEOUT)
        data = r.json() if r.content else {}
        return {'ok': r.ok, **(data if isinstance(data, dict) else {'data': data})}
    except requests.RequestException as e:
        return {'ok': False, 'error': str(e)}


def start_session(account_id: str) -> dict:
    """يبدأ جلسة جديدة لحساب — الـ gateway هيطلّع QR."""
    return _post(f"/accounts/{account_id}/start")


def get_qr(account_id: str) -> dict:
    """يجيب الـ QR الحالي + حالة الاتصال."""
    return _get(f"/accounts/{account_id}/qr")


def get_status(account_id: str) -> dict:
    return _get(f"/accounts/{account_id}/status")


def send_message(account_id: str, to: str, text: str | None = None,
                 media: dict | None = None) -> dict:
    """إرسال رسالة عبر الحساب المربوط."""
    payload = {'to': to}
    if text:
        payload['text'] = text
    if media:
        payload['media'] = media
    return _post(f"/accounts/{account_id}/send", payload)


def logout(account_id: str) -> dict:
    """فصل الحساب من الواتساب."""
    return _post(f"/accounts/{account_id}/logout")


# ─────────────────────────────────────────────────────────────
#  الوسائط
# ─────────────────────────────────────────────────────────────
#  الجيتواي بيبعت مسار **نسبي** (`/media/<file>`) لأنه مايعرفش
#  اسمه من بره. إحنا العارفين (`WA_GATEWAY_URL`)، فإحنا اللي
#  بنركّب العنوان.
#
#  و`/media` بقى تحت حارس السر في الجيتواي (كان مكشوف قبله)، فأي
#  سحب لازم يبعت `X-Gateway-Secret` — وده اللي `_headers()` بتعمله.

def fetch_media(rel_path: str) -> bytes | None:
    """
    ينزّل ملف وسائط من الجيتواي. `None` لو مش متاح.

    `rel_path` زي `/media/ABC123.ogg` — اللي بيرجع في `media_url`.
    """
    if not _configured() or not rel_path:
        return None
    if not rel_path.startswith('/'):
        rel_path = '/' + rel_path
    try:
        r = requests.get(f"{GATEWAY_URL}{rel_path}",
                         headers={'X-Gateway-Secret': GATEWAY_SECRET},
                         timeout=20)
        if not r.ok:
            # ⚠️ `return None` صامت هنا هو **نفس العطل** اللي خلّى
            # تفريغ الصوت وقراءة الـCV يفشلوا شهور من غير ما حد
            # يعرف. الرد الفاضي بيتقرا كـ«مفيش ميديا» مش كـ«فشل».
            # ٤٠١ هنا معناها سر الجيتواي مش متطابق بين الطرفين.
            log.warning('wa gateway media %s رجّع %s', rel_path, r.status_code)
            return None
        return r.content
    except requests.RequestException as e:
        log.warning('تعذّر سحب الوسائط %s من الجيتواي: %s', rel_path, e)
        return None
