"""
ربط رسايل الجيتواي بالليد.

الانفصال اللي الاختبارات دي بتقفله: الجيتواي كان بيكتب في
`wa_messages` (مربوطة بـ`wa_chats`) والـCRM بيقرا من
`whatsapp_messages` (مربوطة بـ`leads`). الجدولين مش بيتكلموا،
فأربع حاجات كانت واقفة في نفس الوقت:

  • صفحة الليد مابتوريش محادثته
  • `analyze_lead(lead, messages)` بيحلّل قايمة فاضية
  • خصيصة «الرسائل الواردة» في موديل التقييم وزنها 0.000
  • كاشف «العميل رد ومحدش ردّ عليه» في الحارس أعمى

الكود بقى بيكتب في الاتنين من نقطة واحدة.
"""

import pytest

SECRET = 'test-gateway-secret'
CUSTOMER = '971500000001'
STRANGER = '971555555555'


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv('WA_GATEWAY_SECRET', SECRET)


def _hdr():
    return {'X-Gateway-Secret': SECRET}


def _payload(direction=  'inbound', phone=CUSTOMER, body='عايز شقة في التجمع'):
    return {
        'account_id': 'acc-1', 'chat_jid': f'{phone}@s.whatsapp.net',
        'from': phone, 'direction': direction, 'body': body,
        'type': 'text', 'wa_msg_id': f'm-{direction}-{phone}',
    }


def _lead_msg_inserts(fake):
    """الإدخالات اللي شكلها صف whatsapp_messages (فيها lead_id + message_text)."""
    return [c['data'] for c in fake.calls()
            if c.get('op') == 'insert' and isinstance(c.get('data'), dict)
            and 'message_text' in c['data']]


def _inbox_inserts(fake):
    """الإدخالات اللي شكلها صف wa_messages (فيها row_hash)."""
    return [c['data'] for c in fake.calls()
            if c.get('op') == 'insert' and isinstance(c.get('data'), dict)
            and 'row_hash' in c['data']]


# ══════════════════════════════════════════════════════════════
#  الكتابة في الجدولين
# ══════════════════════════════════════════════════════════════

def test_customer_message_written_to_both_tables(client, fake_supabase, monkeypatch):
    import modules.messaging as m
    monkeypatch.setattr(m, '_wa_is_customer', lambda *_a, **_k: True)
    monkeypatch.setattr(m, '_wa_lead_id', lambda *_a, **_k: 'lead-1')
    monkeypatch.setattr(m, '_wa_bot_enabled', lambda *_a, **_k: False)

    res = client.post('/api/wa/gateway/inbound', json=_payload(), headers=_hdr())
    assert res.status_code == 200
    assert _inbox_inserts(fake_supabase), 'wa_messages لازم تتكتب'
    linked = _lead_msg_inserts(fake_supabase)
    assert linked, 'whatsapp_messages لازم تتكتب كمان'
    assert linked[0]['lead_id'] == 'lead-1'
    assert linked[0]['direction'] == 'inbound'
    assert 'التجمع' in linked[0]['message_text']


def test_outbound_reply_also_linked(client, fake_supabase, monkeypatch):
    """رد الموظف لازم يوصل لتايملاين الليد — من غيره الكاشف مايعرفش
    مين آخر واحد اتكلم."""
    import modules.messaging as m
    monkeypatch.setattr(m, '_wa_is_customer', lambda *_a, **_k: True)
    monkeypatch.setattr(m, '_wa_lead_id', lambda *_a, **_k: 'lead-1')

    client.post('/api/wa/gateway/inbound',
                json=_payload(direction='outbound', body='تمام يا فندم'),
                headers=_hdr())
    linked = _lead_msg_inserts(fake_supabase)
    assert linked and linked[0]['direction'] == 'outbound'


def test_no_lead_means_no_crm_row(client, fake_supabase, monkeypatch):
    """
    رقم عميل بس ملوش صف في leads (حالة نادرة) → صندوق المحادثات بس.
    مانخترعش lead_id من عندنا.
    """
    import modules.messaging as m
    monkeypatch.setattr(m, '_wa_is_customer', lambda *_a, **_k: True)
    monkeypatch.setattr(m, '_wa_lead_id', lambda *_a, **_k: None)
    monkeypatch.setattr(m, '_wa_bot_enabled', lambda *_a, **_k: False)

    client.post('/api/wa/gateway/inbound', json=_payload(), headers=_hdr())
    assert _inbox_inserts(fake_supabase)
    assert not _lead_msg_inserts(fake_supabase)


def test_stranger_writes_nothing(client, fake_supabase, monkeypatch):
    """قاعدة الخصوصية لسه فوق كل حاجة — الغريب مايتخزّنش في أي جدول."""
    import modules.messaging as m
    monkeypatch.setattr(m, '_wa_is_customer', lambda *_a, **_k: False)
    monkeypatch.setattr(m, '_wa_account_on_hold', lambda *_a, **_k: False)

    client.post('/api/wa/gateway/inbound',
                json=_payload(direction='outbound', phone=STRANGER), headers=_hdr())
    assert not _inbox_inserts(fake_supabase)
    assert not _lead_msg_inserts(fake_supabase)


def test_chat_gets_linked_to_lead(client, fake_supabase, monkeypatch):
    """المحادثة نفسها لازم تتربط بالليد عشان صفحة الليد تلاقيها."""
    import modules.messaging as m
    monkeypatch.setattr(m, '_wa_is_customer', lambda *_a, **_k: True)
    monkeypatch.setattr(m, '_wa_lead_id', lambda *_a, **_k: 'lead-1')
    monkeypatch.setattr(m, '_wa_bot_enabled', lambda *_a, **_k: False)

    client.post('/api/wa/gateway/inbound', json=_payload(), headers=_hdr())
    updates = [c['data'] for c in fake_supabase.calls()
               if c.get('op') == 'update' and isinstance(c.get('data'), dict)]
    assert any(u.get('lead_id') == 'lead-1' for u in updates)


# ══════════════════════════════════════════════════════════════
#  الحارس بقى شايف
# ══════════════════════════════════════════════════════════════

def test_watchdog_detects_unanswered_customer(fake_supabase):
    """
    الاختبار اللي بيثبت إن الحلقة اتقفلت: العميل آخر واحد اتكلم
    ومحدش ردّ عليه → الحارس لازم يشوفه. قبل الربط كان بيرجّع صفر
    دايماً لأن الجدول كان فاضي.
    """
    from datetime import datetime, timedelta

    import lead_watchdog as wd
    old = (datetime.utcnow() - timedelta(hours=12)).isoformat()
    fake_supabase.set_table_default('whatsapp_messages', [
        {'lead_id': 'L1', 'direction': 'inbound', 'created_at': old},
    ])
    fake_supabase.set_table_default('leads', [
        {'id': 'L1', 'name': 'عميل', 'phone': CUSTOMER,
         'status': 'contacted', 'assigned_to': 'e1'},
    ])
    out = wd.find_unanswered_customers(fake_supabase, hours=6)
    assert out and out[0]['lead_id'] == 'L1'


def test_watchdog_ignores_answered_customer(fake_supabase):
    """الموظف ردّ بعد العميل → مفيش تنبيه."""
    from datetime import datetime, timedelta

    import lead_watchdog as wd
    now = datetime.utcnow()
    fake_supabase.set_table_default('whatsapp_messages', [
        # الأحدث الأول — نفس ترتيب الاستعلام
        {'lead_id': 'L1', 'direction': 'outbound',
         'created_at': (now - timedelta(hours=1)).isoformat()},
        {'lead_id': 'L1', 'direction': 'inbound',
         'created_at': (now - timedelta(hours=12)).isoformat()},
    ])
    fake_supabase.set_table_default('leads', [
        {'id': 'L1', 'status': 'contacted', 'assigned_to': 'e1'},
    ])
    assert wd.find_unanswered_customers(fake_supabase, hours=6) == []
