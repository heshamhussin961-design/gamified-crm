"""Tests for the WhatsApp-via-QR (Baileys gateway) endpoints."""


def _auth():
    return {'Authorization': 'Bearer fake-token'}


# ── account management (admin) ────────────────────────────────────────

def test_create_account_requires_admin(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent'})
    res = client.post('/api/wa/accounts', headers=_auth(), json={'label': 'مبيعات دبي'})
    assert res.status_code == 403


def test_create_account_validation(client, admin_supabase):
    res = client.post('/api/wa/accounts', headers=_auth(), json={})
    assert res.status_code == 400


def test_create_account_success(client, admin_supabase):
    admin_supabase.set_table_default('wa_accounts', [{'id': 'acc-1', 'label': 'مبيعات دبي', 'status': 'connecting'}])
    res = client.post('/api/wa/accounts', headers=_auth(), json={'label': 'مبيعات دبي'})
    assert res.status_code == 200
    assert res.get_json()['data']['id'] == 'acc-1'


def test_list_accounts(client, admin_supabase):
    admin_supabase.set_table_default('wa_accounts', [{'id': 'acc-1', 'label': 'A', 'status': 'connected'}])
    res = client.get('/api/wa/accounts', headers=_auth())
    assert res.status_code == 200
    assert res.get_json()['data']['accounts']


def test_get_qr_returns_gateway_payload(client, admin_supabase, monkeypatch):
    """
    الجيتواي مش متظبّط → رد «متخطّى» مهذّب، ولسه 200.

    ⚠️ الاختبار كان بيفترض إن الجيتواي مش متظبّط في البيئة. على
    السيرفر هو **متظبّط**، فالاختبار كان بيبعت طلب حقيقي للجيتواي
    ويرجع `{'error': 'invalid account id'}` ويقع. دلوقتي بنطفّي
    العنوان صراحةً — بنقيس سلوك الكود مش إعداد السيرفر.
    """
    import wa_gateway
    monkeypatch.setattr(wa_gateway, 'GATEWAY_URL', '')
    res = client.get('/api/wa/accounts/acc-1/qr', headers=_auth())
    assert res.status_code == 200
    assert res.get_json()['data'].get('skipped') is True


def test_logout_account(client, admin_supabase):
    res = client.post('/api/wa/accounts/acc-1/logout', headers=_auth())
    assert res.status_code == 200


def test_delete_account(client, admin_supabase):
    res = client.delete('/api/wa/accounts/acc-1', headers=_auth())
    assert res.status_code == 200


def test_account_chats(client, admin_supabase):
    admin_supabase.set_table_default('wa_chats', [{'id': 'c1', 'name': 'أحمد'}])
    res = client.get('/api/wa/accounts/acc-1/chats', headers=_auth())
    assert res.status_code == 200
    assert res.get_json()['data']['chats']


def test_all_conversations(client, admin_supabase):
    admin_supabase.set_table_default('wa_chats', [{'id': 'c1', 'name': 'أحمد'}])
    res = client.get('/api/wa/conversations', headers=_auth())
    assert res.status_code == 200
    assert 'conversations' in res.get_json()['data']


def test_send_validation(client, admin_supabase):
    res = client.post('/api/wa/send', headers=_auth(), json={'account_id': 'acc-1'})
    assert res.status_code == 400


def test_send_message_graceful(client, admin_supabase, monkeypatch):
    import wa_gateway
    monkeypatch.delenv('WA_INBOUND_ONLY_ACCOUNT_ID', raising=False)
    monkeypatch.setattr(wa_gateway, 'send_message', lambda *a, **k: {'ok': True, 'message_id': 'fake-id'})
    res = client.post('/api/wa/send', headers=_auth(),
                      json={'account_id': 'acc-1', 'to': '201000', 'text': 'مرحبا'})
    assert res.status_code == 200


# ── internal gateway endpoints (secret-protected) ─────────────────────

def test_gateway_status_requires_secret(client, fake_supabase):
    res = client.post('/api/wa/gateway/status',
                      headers={'X-Requested-With': 'x'}, json={'account_id': 'acc-1'})
    assert res.status_code == 401


def test_gateway_status_with_secret(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('WA_GATEWAY_SECRET', 's3cr3t')
    res = client.post('/api/wa/gateway/status',
                      headers={'X-Gateway-Secret': 's3cr3t'},
                      json={'account_id': 'acc-1', 'status': 'connected', 'phone': '201000'})
    assert res.status_code == 200


def test_gateway_inbound_stores_and_routes(client, fake_supabase, monkeypatch):
    # التوجيه للبوت بقى مشروط بـ wa_accounts.bot_enabled — الحساب
    # المطفي بيسجّل بس. الاختبار ده بيغطي الحساب **المشغّل**؛
    # وضع المراقبة له اختباراته في test_wa_observe_mode.py.
    import modules.messaging as messaging
    monkeypatch.setattr(messaging, '_wa_bot_enabled', lambda *_a, **_k: True)
    monkeypatch.setenv('WA_GATEWAY_SECRET', 's3cr3t')
    fake_supabase.set_table_default('wa_chats', [])
    fake_supabase.set_table_default('bot_conversations', [{
        'id': 'conv-1', 'current_bot': 'khaled', 'state': 'active',
        'customer_data': {}, 'whatsapp_number': '201000'}])
    fake_supabase.set_table_default('bot_messages', [])
    # ⚠️ بوت التأهيل (طلب حسين — ٦ أسئلة للعملاء الجداد) بيقف قبل
    # البوت الذكي ويقصر الرد على {'qual': …}. الاختبار ده بيختبر
    # **توجيه البوت**، فبنطفّي التأهيل عشان نوصل للمسار اللي بنقيسه.
    monkeypatch.setenv('WA_QUAL_ENABLED', '0')
    res = client.post('/api/wa/gateway/inbound',
                      headers={'X-Gateway-Secret': 's3cr3t'},
                      json={'account_id': 'acc-1', 'chat_jid': '201000@s.whatsapp.net',
                            'from': '201000', 'name': 'أحمد', 'body': 'عايز شقة'})
    assert res.status_code == 200
    assert 'replied' in res.get_json()['data']


def test_brand_new_number_that_is_not_an_ad_lead_gets_nothing(
        client, fake_supabase, monkeypatch):
    """
    ⚠️ الاختبار ده كان بيقول العكس، ولما القاعدة اتصحّحت وقع —
    وده الصح.

    كان: أي رقم جديد ياخد الـ٦ أسئلة.
    بقى: **بس** اللي جاي من إعلان. الرقم اللي لقى الرقم من صاحبه
    مالوش دعوة برسالة آلية عن ميزانيته.
    """
    monkeypatch.setenv('WA_GATEWAY_SECRET', 's3cr3t')
    monkeypatch.setenv('WA_QUAL_ENABLED', '1')
    fake_supabase.set_table_default('wa_chats', [])
    fake_supabase.set_table_default('leads', [])      # مش ليد إعلان
    res = client.post('/api/wa/gateway/inbound',
                      headers={'X-Gateway-Secret': 's3cr3t'},
                      json={'account_id': 'acc-1', 'chat_jid': '201999@s.whatsapp.net',
                            'from': '201999', 'name': 'زائر', 'body': 'السلام عليكم'})
    assert res.status_code == 200
    assert res.get_json()['data'].get('qual') is None, (
        'البوت كلّم رقم مالوش أي علاقة بإعلان'
    )


def test_gateway_history_stores_chats(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('WA_GATEWAY_SECRET', 's3cr3t')
    fake_supabase.set_table_default('wa_chats', [])
    fake_supabase.set_table_default('leads', [])
    res = client.post('/api/wa/gateway/history',
                      headers={'X-Gateway-Secret': 's3cr3t'},
                      json={'account_id': 'acc-1', 'chats': [
                          {'jid': '201000@s.whatsapp.net', 'name': 'أحمد', 'phone': '201000',
                           'messages': [{'direction': 'inbound', 'body': 'مرحبا'}]},
                          {'jid': '201111@s.whatsapp.net', 'name': 'سارة', 'phone': '201111',
                           'messages': []},
                      ]})
    assert res.status_code == 200
    assert res.get_json()['data']['total'] == 2
