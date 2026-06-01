"""
📅 Google Calendar client — create meeting events for the CRM.

Uses a Google OAuth access token (env GOOGLE_CALENDAR_TOKEN) against the
Calendar v3 REST API — no SDK dependency. Fails gracefully when not
configured, returning {"ok": False, "skipped": True}.

Env vars:
  GOOGLE_CALENDAR_TOKEN   -- OAuth access token (Bearer)
  GOOGLE_CALENDAR_ID      -- calendar id (default: 'primary')

Note: token refresh is out of scope here — supply a valid token (e.g. from a
service account or a refresh-token exchange handled upstream).
"""

import os

import requests

CAL_TOKEN = os.getenv('GOOGLE_CALENDAR_TOKEN', '')
CAL_ID = os.getenv('GOOGLE_CALENDAR_ID', 'primary')
_TIMEOUT = 12


def _configured() -> bool:
    return bool(CAL_TOKEN)


def create_event(summary: str, start_iso: str, end_iso: str,
                 description: str | None = None,
                 attendees: list | None = None,
                 timezone: str = 'Asia/Dubai') -> dict:
    """إنشاء حدث/اجتماع في Google Calendar. يفشل بأمان لو مش متظبّط."""
    if not _configured():
        return {'ok': False, 'skipped': True, 'reason': 'calendar_not_configured'}
    if not summary or not start_iso or not end_iso:
        return {'ok': False, 'error': 'missing_summary_or_times'}
    body = {
        'summary': summary,
        'description': description or '',
        'start': {'dateTime': start_iso, 'timeZone': timezone},
        'end': {'dateTime': end_iso, 'timeZone': timezone},
    }
    if attendees:
        body['attendees'] = [{'email': a} for a in attendees if a]
    try:
        r = requests.post(
            f'https://www.googleapis.com/calendar/v3/calendars/{CAL_ID}/events',
            json=body,
            headers={'Authorization': f'Bearer {CAL_TOKEN}', 'Content-Type': 'application/json'},
            timeout=_TIMEOUT,
        )
        data = r.json() if r.content else {}
        if r.ok:
            return {'ok': True, 'event_id': data.get('id'), 'html_link': data.get('htmlLink')}
        return {'ok': False, 'status': r.status_code, 'error': data}
    except requests.RequestException as e:
        return {'ok': False, 'error': str(e)}
