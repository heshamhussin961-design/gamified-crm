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
from contextlib import contextmanager
from contextvars import ContextVar

import requests

log = logging.getLogger('alsaeb')

GATEWAY_URL    = os.getenv('WA_GATEWAY_URL', '').rstrip('/')
GATEWAY_SECRET = os.getenv('WA_GATEWAY_SECRET', '')
_TIMEOUT = 10
_inbound_permit = ContextVar('wa_inbound_reply_permit', default=None)


@contextmanager
def inbound_reply_permit(account_id, to, text, job_id):
    """Only the durable inbound worker grants a one-recipient, one-body capability."""
    token = _inbound_permit.set((account_id, to, text, job_id))
    try:
        yield
    finally:
        _inbound_permit.reset(token)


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


# ══════════════════════════════════════════════════════════════
#  قفل الإرسال — «الرسايل دي بس، مش أكتر»
# ══════════════════════════════════════════════════════════════
#
# فيه **٧ حاجات** في السيستم تقدر تبعت من نفس البوابة: بوت التأهيل،
# البوت الذكي، تذكيرات التصعيد، رسالة استلام الموظف، تسليم التصعيد،
# إرسال العروض، والإرسال اليدوي من الواجهة.
#
# الرقم المربوط رقم شخصي/شركة بيشتغل بواتساب عادي — أي رسالة آلية
# غير متوقعة بتروح لعميل حقيقي، ومفيش «تراجع». وطلب حسين واضح:
# البوت يبعت الـ٦ أسئلة **وبس**.
#
# القفل هنا مش عند كل نداء عشان سبب واحد: مكان واحد يتقفل أضمن من
# ٧ أماكن حد لازم يفتكرها. أي مسار إرسال جديد يتضاف بكرة بيتقفل
# تلقائيًا من غير ما حد يعمل حاجة.
#
#   WA_SEND_ONLY_QUAL=1  → التأهيل + الإرسال اليدوي بس (الافتراضي)
#   WA_SEND_ONLY_QUAL=0  → كله مفتوح (السلوك القديم)
#
# «الإرسال اليدوي» مسموح لأنه **مش آلي** — موظف قاعد بيضغط زرار.
# الأسباب المسموح لها بالإرسال وقت القفل
_ALLOWED_WHEN_LOCKED = frozenset({'qual', 'manual'})


def _send_locked() -> bool:
    return os.getenv('WA_SEND_ONLY_QUAL', '1').strip().lower() in ('1', 'true', 'yes', 'on')


def send_message(account_id: str, to: str, text: str | None = None,
                 media: dict | None = None, reason: str = 'other') -> dict:
    """
    إرسال رسالة عبر الحساب المربوط.

    `reason` بيقول **مين** بيبعت. وقت القفل، اللي مش في
    `_ALLOWED_WHEN_LOCKED` بيترفض ويتسجّل — مايفشلش في صمت،
    عشان لو حاجة اتقفلت بالغلط تبان في اللوج.
    """
    dedicated = os.getenv('WA_INBOUND_ONLY_ACCOUNT_ID', '').strip()
    permit = _inbound_permit.get()
    authorized_reply = bool(dedicated and account_id == dedicated and reason == 'inbound_reply'
                            and permit and permit[:3] == (account_id, to, text) and permit[3] and not media)
    if dedicated and reason != 'manual' and not authorized_reply:
        return {'ok': False, 'skipped': True, 'reason': 'inbound_only'}
    if _send_locked() and reason not in _ALLOWED_WHEN_LOCKED and not authorized_reply:
        log.warning(
            'wa: إرسال متوقّف (WA_SEND_ONLY_QUAL=1) — السبب "%s" مش مسموح. '
            'المستقبِل %s، أول ٤٠ حرف: %s', reason, to, (text or '')[:40])
        return {'ok': False, 'skipped': True, 'reason': 'send_locked'}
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
