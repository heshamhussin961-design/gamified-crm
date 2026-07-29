"""
وضع المراقبة: الحساب اللي بوته مطفي بيسجّل ومايردّش.

ليه ده مهم: ربط رقم مندوب بيدّي البوت قدرة الرد على كل اللي
بيكلّموا الرقم — بما فيهم عملاء المندوب نفسه اللي بيتابعهم بإيده.
بوت بيرد بدل المندوب في نص محادثة بيضيّع الصفقة ويحرق الثقة.

الافتراضي **مطفي** عن قصد: رقم جديد بيتفرّج لحد ما تقرر تشغّله.
"""

import pytest

SECRET = 'test-gateway-secret'
CUSTOMER = '971500000001'


@pytest.fixture(autouse=True)
def _gateway_secret(monkeypatch):
    monkeypatch.setenv('WA_GATEWAY_SECRET', SECRET)


def _hdr():
    return {'X-Gateway-Secret': SECRET}


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def _msg(phone=CUSTOMER, body='عايز شقة'):
    return {
        'account_id': 'acc-1', 'chat_jid': f'{phone}@s.whatsapp.net',
        'from': phone, 'direction': 'inbound', 'body': body,
        'type': 'text', 'wa_msg_id': f'm-{phone}',
    }


def _bot(fake, enabled):
    """التحكم في رد _wa_bot_enabled من غير ما نعتمد على شكل الفيك."""
    import modules.messaging as messaging
    messaging._TEST_BOT = enabled


@pytest.fixture(autouse=True)
def _patch_bot_flag(monkeypatch):
    import modules.messaging as messaging
    messaging._TEST_BOT = False
    monkeypatch.setattr(messaging, '_wa_bot_enabled',
                        lambda *_a, **_k: messaging._TEST_BOT)
    monkeypatch.setattr(messaging, '_wa_is_customer', lambda *_a, **_k: True)


# ══════════════════════════════════════════════════════════════
#  سلوك المراقبة
# ══════════════════════════════════════════════════════════════

def test_observe_only_stores_but_does_not_reply(client, fake_supabase):
    _bot(fake_supabase, False)
    res = client.post('/api/wa/gateway/inbound', json=_msg(), headers=_hdr())
    assert res.status_code == 200
    d = res.get_json()['data']
    assert d['bot'] == 'observe_only'
    assert d['stored'] is True          # التسجيل شغّال
    assert 'replied' not in d           # مفيش رد


def test_bot_enabled_runs_normal_pipeline(client, fake_supabase):
    _bot(fake_supabase, True)
    res = client.post('/api/wa/gateway/inbound', json=_msg(), headers=_hdr())
    assert res.status_code == 200
    d = res.get_json()['data']
    assert d.get('bot') != 'observe_only'
    assert 'replied' in d


# ══════════════════════════════════════════════════════════════
#  مفتاح التشغيل
# ══════════════════════════════════════════════════════════════

def test_toggle_requires_admin(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent'})
    res = client.post('/api/wa/accounts/acc-1/bot', json={'enabled': True},
                      headers=_auth())
    assert res.status_code == 403


def test_toggle_requires_enabled_field(client, admin_supabase):
    res = client.post('/api/wa/accounts/acc-1/bot', json={}, headers=_auth())
    assert res.status_code == 400


def test_toggle_off(client, admin_supabase):
    admin_supabase.set_table_default('wa_accounts', [{'id': 'acc-1'}])
    res = client.post('/api/wa/accounts/acc-1/bot', json={'enabled': False},
                      headers=_auth())
    assert res.status_code == 200
    assert res.get_json()['data']['bot_enabled'] is False
    upd = [c for c in admin_supabase.calls()
           if c.get('op') == 'update' and 'bot_enabled' in (c.get('data') or {})]
    assert upd and upd[0]['data']['bot_enabled'] is False


def test_toggle_on(client, admin_supabase):
    admin_supabase.set_table_default('wa_accounts', [{'id': 'acc-1'}])
    res = client.post('/api/wa/accounts/acc-1/bot', json={'enabled': True},
                      headers=_auth())
    assert res.status_code == 200
    assert res.get_json()['data']['bot_enabled'] is True


def test_toggle_unknown_account(client, admin_supabase):
    admin_supabase.set_table_default('wa_accounts', [])
    res = client.post('/api/wa/accounts/acc-x/bot', json={'enabled': True},
                      headers=_auth())
    assert res.status_code == 404
