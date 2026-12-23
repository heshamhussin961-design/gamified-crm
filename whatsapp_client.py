"""
📱 WhatsApp Business API client.
Wraps Meta Graph API for send/receive operations.

Required env vars (all in .env):
  WHATSAPP_API_URL   -- e.g. https://graph.facebook.com/v18.0
  WHATSAPP_PHONE_ID  -- Business phone number ID
  WHATSAPP_TOKEN     -- Permanent access token
  WHATSAPP_APP_SECRET -- for HMAC signature verification on webhooks

All methods fail gracefully if credentials are missing — they return
{"ok": False, "skipped": True} so the CRM stays usable in dev.
"""

import logging
import os

import requests

logger = logging.getLogger('alsaeb.whatsapp')

API_URL   = os.getenv('WHATSAPP_API_URL', 'https://graph.facebook.com/v18.0')
PHONE_ID  = os.getenv('WHATSAPP_PHONE_ID', '')
TOKEN     = os.getenv('WHATSAPP_TOKEN', '')

_TIMEOUT = 10


def _configured() -> bool:
    return bool(PHONE_ID and TOKEN)


def _headers():
    return {
        'Authorization': f'Bearer {TOKEN}',
        'Content-Type':  'application/json',
    }


def _endpoint(path: str) -> str:
    return f"{API_URL}/{PHONE_ID}/{path}"


def _clean(phone: str) -> str:
    """Normalize to international format without + (Meta requirement)."""
    return (phone or '').lstrip('+').replace(' ', '').replace('-', '')


def is_contact(row: dict) -> bool:
    """Count inbound messages and accepted sends, including legacy sends without a status."""
    direction = row.get('direction')
    return direction == 'inbound' or (
        direction == 'outbound' and row.get('wa_status') in (None, 'sent', 'delivered', 'read')
    )


# ============================================================
# SEND
# ============================================================

def _post_message(operation: str, payload: dict) -> dict:
    """Only log internal operation names and safe diagnostics, never request details."""
    try:
        response = requests.post(
            _endpoint('messages'),
            json={'messaging_product': 'whatsapp', **payload},
            headers=_headers(),
            timeout=_TIMEOUT,
        )
        return _parse_send(response, operation)
    except requests.RequestException as exc:
        # The exception text may include an access token, URL or customer number.
        logger.warning('WhatsApp %s request failed (%s)', operation, type(exc).__name__)
        return {'ok': False, 'error': 'request_failed'}


def send_text(to_phone: str, body: str) -> dict:
    """إرسال رسالة نص حرة."""
    if not _configured():
        return {'ok': False, 'skipped': True, 'reason': 'credentials_missing'}
    if not body:
        return {'ok': False, 'error': 'empty_body'}
    return _post_message('send_text', {
        'to': _clean(to_phone),
        'type': 'text',
        'text': {'preview_url': False, 'body': body[:4096]},
    })


def send_template(to_phone: str, template_name: str,
                  language: str = 'ar', variables: list | None = None) -> dict:
    """
    إرسال قالب مُعتمد من Meta Business Manager.
    variables: قيم للـ {{1}}, {{2}}, ... بالترتيب.
    """
    if not _configured():
        return {'ok': False, 'skipped': True, 'reason': 'credentials_missing'}
    components = []
    if variables:
        components.append({
            'type': 'body',
            'parameters': [{'type': 'text', 'text': str(v)} for v in variables],
        })
    return _post_message('send_template', {
        'to': _clean(to_phone),
        'type': 'template',
        'template': {
            'name': template_name,
            'language': {'code': language},
            'components': components,
        },
    })


def send_media(to_phone: str, media_type: str, media_url: str,
               caption: str | None = None) -> dict:
    """media_type: image | document | audio | video."""
    if not _configured():
        return {'ok': False, 'skipped': True, 'reason': 'credentials_missing'}
    body = {media_type: {'link': media_url}}
    if caption and media_type in ('image', 'video', 'document'):
        body[media_type]['caption'] = caption
    return _post_message('send_media', {
        'to': _clean(to_phone),
        'type': media_type,
        **body,
    })


def mark_as_read(wa_message_id: str) -> dict:
    """فعّل المؤشر الأزرق (read receipt)."""
    if not _configured() or not wa_message_id:
        return {'ok': False, 'skipped': True}
    return _post_message('mark_as_read', {
        'status': 'read',
        'message_id': wa_message_id,
    })


def download_media(media_id: str) -> bytes | None:
    """تحميل وسائط من Meta عبر media_id (خطوتين: URL ثم تنزيل). Returns bytes or None."""
    if not _configured() or not media_id:
        return None
    stage = 'metadata'
    try:
        meta = requests.get(
            f"{API_URL}/{media_id}",
            headers={'Authorization': f'Bearer {TOKEN}'},
            timeout=_TIMEOUT,
        )
        if not 200 <= meta.status_code < 300:
            logger.warning('WhatsApp download_media metadata HTTP %s', meta.status_code)
            return None
        data = meta.json()
        media_url = data.get('url') if isinstance(data, dict) else None
        if not isinstance(media_url, str) or not media_url.strip():
            logger.warning('WhatsApp download_media missing URL in metadata')
            return None
        stage = 'content'
        r = requests.get(
            media_url,
            headers={'Authorization': f'Bearer {TOKEN}'},
            timeout=_TIMEOUT * 3,
        )
        if not 200 <= r.status_code < 300:
            logger.warning('WhatsApp download_media content HTTP %s', r.status_code)
            return None
        return r.content
    except (requests.RequestException, ValueError) as exc:
        logger.warning('WhatsApp download_media %s failed (%s)', stage, type(exc).__name__)
        return None


def send_document(to_phone: str, document_url: str,
                  filename: str | None = None, caption: str | None = None) -> dict:
    """إرسال مستند/برشور (PDF مثلاً) للعميل عبر رابط."""
    if not _configured():
        return {'ok': False, 'skipped': True, 'reason': 'credentials_missing'}
    if not document_url:
        return {'ok': False, 'error': 'empty_url'}
    doc = {'link': document_url}
    if caption:
        doc['caption'] = caption
    if filename:
        doc['filename'] = filename
    return _post_message('send_document', {
        'to': _clean(to_phone),
        'type': 'document',
        'document': doc,
    })


# ============================================================
# RECEIVE (webhook payload parser)
# ============================================================

def parse_webhook(payload: dict) -> list[dict]:
    """
    Parse Meta webhook payload → list of normalized message dicts:
    { from, text, message_id, type, media_url, timestamp, profile_name, referral }
    Meta nests everything under entry[].changes[].value — flatten it.

    referral (from Click-to-WhatsApp ads) contains:
    { source_url, source_type, source_id, headline, body }
    """
    out = []
    for entry in (payload or {}).get('entry', []):
        for change in entry.get('changes', []):
            value = change.get('value') or {}

            # Extract contact name from contacts array
            contacts_map = {}
            for contact in value.get('contacts', []) or []:
                wa_id = contact.get('wa_id')
                profile = contact.get('profile', {})
                if wa_id:
                    contacts_map[wa_id] = profile.get('name', '')

            for msg in value.get('messages', []) or []:
                item = {
                    'from':         msg.get('from'),
                    'message_id':   msg.get('id'),
                    'timestamp':    msg.get('timestamp'),
                    'type':         msg.get('type'),
                    'text':         None,
                    'media_id':     None,
                    'profile_name': contacts_map.get(msg.get('from'), ''),
                    'referral':     msg.get('referral'),  # Click-to-WhatsApp ad data
                    'context':      msg.get('context'),   # reply context
                }
                mtype = msg.get('type')
                if mtype == 'text':
                    item['text'] = (msg.get('text') or {}).get('body')
                elif mtype in ('image', 'audio', 'video', 'document'):
                    item['media_id'] = (msg.get(mtype) or {}).get('id')
                    item['text'] = (msg.get(mtype) or {}).get('caption')
                elif mtype == 'button':
                    item['text'] = (msg.get('button') or {}).get('text')
                out.append(item)
    return out


def _parse_send(r: requests.Response, operation: str = 'send') -> dict:
    """Confirm the requested action and never forward raw error bodies to callers."""
    status = r.status_code
    try:
        data = r.json()
    except ValueError:
        logger.warning('WhatsApp %s invalid JSON (HTTP %s)', operation, status)
        return {'ok': False, 'status': status, 'error': {'raw': 'invalid_json'}}

    if not isinstance(data, dict):
        data = {}
    if not 200 <= status < 300 or 'error' in data:
        error = data.get('error')
        code = error.get('code') if isinstance(error, dict) else None
        safe = {'message': 'provider_error'}
        if type(code) is int and 0 <= code <= 999999:
            safe['code'] = code
        logger.warning('WhatsApp %s failed (HTTP %s, code %s)', operation, status, safe.get('code'))
        return {'ok': False, 'status': status, 'error': {'error': safe}}

    if operation == 'mark_as_read':
        if data.get('success') is True:
            return {'ok': True, 'message_id': None, 'data': data}
    else:
        messages = data.get('messages')
        if isinstance(messages, list) and messages and isinstance(messages[0], dict):
            msg_id = messages[0].get('id')
            if isinstance(msg_id, str) and msg_id.strip():
                return {'ok': True, 'message_id': msg_id, 'data': data}

    logger.warning('WhatsApp %s missing acknowledgement (HTTP %s)', operation, status)
    return {'ok': False, 'status': status, 'error': {'message': 'missing_acknowledgement'}}
