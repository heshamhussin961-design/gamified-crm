"""Tests for email, calendar, invoicing, and voice-note transcription."""

import ai_client
import bot_agents
import calendar_client
import email_client


def _auth():
    return {'Authorization': 'Bearer fake-token'}


# ── email ─────────────────────────────────────────────────────────────

def test_email_client_skips_without_smtp():
    assert email_client.send_email('a@b.com', 'hi', 'body').get('skipped') is True


def test_email_endpoint_validation(client, admin_supabase):
    res = client.post('/api/notifications/email', headers=_auth(), json={'to': 'a@b.com'})
    assert res.status_code == 400


def test_email_endpoint_not_configured(client, admin_supabase):
    res = client.post('/api/notifications/email', headers=_auth(),
                      json={'to': 'a@b.com', 'subject': 'مرحبا', 'body': 'أهلا'})
    assert res.status_code == 503


def test_lead_emails_list(client, admin_supabase):
    admin_supabase.set_table_default('email_log', [{'id': 'e1', 'subject': 's'}])
    res = client.get('/api/leads/lead-1/emails', headers=_auth())
    assert res.status_code == 200
    assert res.get_json()['data']['emails']


# ── calendar ──────────────────────────────────────────────────────────

def test_calendar_client_skips_without_token():
    res = calendar_client.create_event('Meeting', '2026-07-01T10:00:00', '2026-07-01T11:00:00')
    assert res.get('skipped') is True


def test_calendar_endpoint_validation(client, admin_supabase):
    res = client.post('/api/calendar/events', headers=_auth(), json={'summary': 'x'})
    assert res.status_code == 400


def test_calendar_endpoint_not_configured(client, admin_supabase):
    res = client.post('/api/calendar/events', headers=_auth(),
                      json={'summary': 'اجتماع', 'start': '2026-07-01T10:00:00', 'end': '2026-07-01T11:00:00'})
    assert res.status_code == 503


# ── invoicing ─────────────────────────────────────────────────────────

def test_invoice_create_validation(client, admin_supabase):
    res = client.post('/api/invoices', headers=_auth(), json={})
    assert res.status_code == 400


def test_invoice_create_success(client, admin_supabase):
    admin_supabase.set_table_default('invoices', [{'id': 'inv-1', 'invoice_no': 'INV-1', 'total': 110.0}])
    res = client.post('/api/invoices', headers=_auth(), json={
        'client_name': 'أحمد', 'items': [{'desc': 'عمولة', 'qty': 1, 'price': 100}], 'tax_rate': 10,
    })
    assert res.status_code == 200
    assert res.get_json()['data']['id'] == 'inv-1'


def test_invoice_list(client, admin_supabase):
    admin_supabase.set_table_default('invoices', [{'id': 'inv-1'}])
    res = client.get('/api/invoices', headers=_auth())
    assert res.status_code == 200
    assert res.get_json()['data']['invoices']


def test_invoice_status_validation(client, admin_supabase):
    res = client.patch('/api/invoices/inv-1/status', headers=_auth(), json={'status': 'bogus'})
    assert res.status_code == 400


def test_invoice_html_renders(client, admin_supabase):
    admin_supabase.set_table_default('invoices', {
        'id': 'inv-1', 'invoice_no': 'INV-1', 'client_name': 'أحمد',
        'items': [{'desc': 'عمولة', 'qty': 1, 'price': 100}],
        'subtotal': 100, 'tax': 10, 'total': 110, 'currency': 'AED', 'created_at': '2026-06-01',
    })
    res = client.get('/api/invoices/inv-1/html', headers=_auth())
    assert res.status_code == 200
    assert 'فاتورة' in res.get_data(as_text=True)


# ── voice transcription ───────────────────────────────────────────────

def test_transcribe_audio_empty():
    assert ai_client.transcribe_audio(b'') == ''


def test_transcribe_media_no_media():
    assert bot_agents._transcribe_media({})['text'] == ''
    assert bot_agents._transcribe_media({'media_id': None})['text'] == ''
