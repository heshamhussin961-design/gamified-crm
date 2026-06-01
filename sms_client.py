"""
📨 SMS client — reach numbers that aren't on WhatsApp.

Provider: Twilio REST API (no SDK dependency — plain HTTPS via requests).
Fails gracefully when credentials are missing, returning
{"ok": False, "skipped": True} so the CRM stays usable without SMS.

Env vars:
  TWILIO_ACCOUNT_SID
  TWILIO_AUTH_TOKEN
  TWILIO_FROM          -- sender number / alphanumeric sender id
"""

import os

import requests

ACCOUNT_SID = os.getenv('TWILIO_ACCOUNT_SID', '')
AUTH_TOKEN  = os.getenv('TWILIO_AUTH_TOKEN', '')
FROM_NUMBER = os.getenv('TWILIO_FROM', '')
_TIMEOUT = 10


def _configured() -> bool:
    return bool(ACCOUNT_SID and AUTH_TOKEN and FROM_NUMBER)


def send_sms(to_phone: str, body: str) -> dict:
    """إرسال رسالة SMS قصيرة. يفشل بأمان لو مفيش إعدادات."""
    if not _configured():
        return {'ok': False, 'skipped': True, 'reason': 'sms_not_configured'}
    if not to_phone or not body:
        return {'ok': False, 'error': 'missing_to_or_body'}
    try:
        r = requests.post(
            f'https://api.twilio.com/2010-04-01/Accounts/{ACCOUNT_SID}/Messages.json',
            data={'From': FROM_NUMBER, 'To': to_phone, 'Body': body[:1600]},
            auth=(ACCOUNT_SID, AUTH_TOKEN),
            timeout=_TIMEOUT,
        )
        data = r.json() if r.content else {}
        if r.ok:
            return {'ok': True, 'sid': data.get('sid'), 'status': data.get('status')}
        return {'ok': False, 'status': r.status_code, 'error': data}
    except requests.RequestException as e:
        return {'ok': False, 'error': str(e)}
