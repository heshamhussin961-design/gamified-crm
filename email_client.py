"""
✉️ Email client — send + track email correspondence with leads.

Plain SMTP (uses the same SMTP_* env vars the app already defines for
notifications). Fails gracefully when SMTP isn't configured, returning
{"ok": False, "skipped": True} so the CRM stays usable without email.

Env vars:
  SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, SMTP_FROM
"""

import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

SMTP_HOST = os.getenv('SMTP_HOST', '')
SMTP_PORT = int(os.getenv('SMTP_PORT', '587') or 587)
SMTP_USER = os.getenv('SMTP_USER', '')
SMTP_PASS = os.getenv('SMTP_PASS', '')
SMTP_FROM = os.getenv('SMTP_FROM', '') or SMTP_USER


def _configured() -> bool:
    return bool(SMTP_HOST and SMTP_USER and SMTP_PASS)


def send_email(to_email: str, subject: str, body: str, html: str | None = None) -> dict:
    """إرسال إيميل (نص أو HTML). يفشل بأمان لو SMTP مش متظبّط."""
    if not _configured():
        return {'ok': False, 'skipped': True, 'reason': 'smtp_not_configured'}
    if not to_email or not subject:
        return {'ok': False, 'error': 'missing_to_or_subject'}
    try:
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = SMTP_FROM
        msg['To'] = to_email
        msg.attach(MIMEText(body or '', 'plain', 'utf-8'))
        if html:
            msg.attach(MIMEText(html, 'html', 'utf-8'))
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.sendmail(SMTP_FROM, [to_email], msg.as_string())
        return {'ok': True, 'to': to_email}
    except Exception as e:
        return {'ok': False, 'error': str(e)}
