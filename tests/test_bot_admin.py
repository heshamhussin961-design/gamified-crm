"""/admin/bot — البوت سكت مع مين، معلومات الشركة، ومواعيد الحجز. شوف modules/bot_admin.py."""
H = {'Authorization': 'Bearer test-token'}


def test_page_renders_without_inline_script(client):
    res = client.get('/admin/bot')
    body = res.get_data(as_text=True)
    assert res.status_code == 200 and 'إدارة بوت الواتساب' in body and '<script>' not in body


def test_apis_are_admin_only(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent', 'id': 'test-user-id'})
    for m, url in (('get', '/api/admin/bot/silenced'), ('get', '/api/admin/bot/knowledge'),
                   ('put', '/api/admin/bot/knowledge'), ('post', '/api/admin/bot/silenced/c1/restore'),
                   ('get', '/api/admin/bot/booking'), ('put', '/api/admin/bot/booking')):
        assert getattr(client, m)(url, headers=H, json={}).status_code == 403, url


def test_silenced_list_shows_every_kind_with_reason(client, admin_supabase):
    admin_supabase.set_table_default('bot_conversations', [
        {'id': 'a', 'whatsapp_number': '1', 'state': 'rejected', 'customer_data': {'_gate': 'ok', '_sender': 'vendor'}},
        {'id': 'b', 'whatsapp_number': '2', 'state': 'closed', 'customer_data': {'_sender': 'prior_chat'}},
        {'id': 'c', 'whatsapp_number': '3', 'state': 'closed', 'customer_data': {'_optout': True, '_sender': 'opt_out'}},
        {'id': 'd', 'whatsapp_number': '4', 'state': 'active', 'customer_data': {}},
        {'id': 'e', 'whatsapp_number': '5', 'state': 'active', 'customer_data': {'_gate': 'ok', '_sender': 'customer'}},
    ])
    admin_supabase.set_table_default('bot_messages', [])
    items = client.get('/api/admin/bot/silenced', headers=H).get_json()['data']['items']
    reasons = {i['phone']: i['reason'] for i in items}
    assert reasons == {'1': 'vendor', '2': 'prior_chat', '3': 'opt_out', '4': 'legacy'}


def test_restore_reopens_conversation_for_the_bot(client, admin_supabase):
    admin_supabase.set_table_default('bot_conversations', [
        {'id': 'c1', 'customer_data': {'_optout': True, '_human': True, '_sender': 'opt_out', 'name': 'أحمد'}}])
    res = client.post('/api/admin/bot/silenced/c1/restore', headers=H)
    assert res.status_code == 200
    up = [c['data'] for c in admin_supabase.calls() if c.get('op') == 'update' and 'state' in (c.get('data') or {})]
    assert up[-1]['state'] == 'active'
    cd = up[-1]['customer_data']
    assert cd['_gate'] == 'ok' and cd['_sender'] == 'customer' and cd['name'] == 'أحمد'
    assert '_optout' not in cd and '_human' not in cd


def test_knowledge_save_and_limit(client, admin_supabase):
    ok = client.put('/api/admin/bot/knowledge', headers=H, json={'text': 'بنبيع في دبي وأبوظبي'})
    assert ok.status_code == 200
    ups = [c['data'] for c in admin_supabase.calls() if c.get('op') == 'upsert']
    assert any(u.get('key') == 'bot_company_knowledge' and 'دبي' in u.get('value') for u in ups)
    assert client.put('/api/admin/bot/knowledge', headers=H, json={'text': 'x' * 9000}).status_code == 400


def test_booking_settings_validation(client, admin_supabase):
    assert client.put('/api/admin/bot/booking', headers=H,
                      json={'start_hour': 20, 'end_hour': 10, 'weekdays': [0]}).status_code == 400
    assert client.put('/api/admin/bot/booking', headers=H,
                      json={'weekdays': [], 'start_hour': 9, 'end_hour': 17}).status_code == 400
    res = client.put('/api/admin/bot/booking', headers=H, json={
        'enabled': True, 'weekdays': [0, 1, 2], 'start_hour': 9, 'end_hour': 17,
        'slot_minutes': 30, 'min_lead_hours': 2, 'days_ahead': 3})
    assert res.status_code == 200 and res.get_json()['data']['settings']['slot_minutes'] == 30


def test_health_funnel_counts_and_agent_reply_time(client, admin_supabase, monkeypatch, tmp_path):
    monkeypatch.setenv('FILE_STORAGE_PATH', str(tmp_path))
    admin_supabase.set_table_default('bot_conversations', [
        {'customer_data': {'_sender': 'customer'}, 'handed_off_at': '2026-09-15T10:00:00',
         'state': 'active'},
        {'customer_data': {'_human': True, '_human_at': '2026-09-15T10:12:00+00:00'},
         'handed_off_at': '2026-09-15T10:00:00', 'state': 'closed'},
        {'customer_data': {'_sender': 'vendor'}, 'handed_off_at': None, 'state': 'rejected'},
    ])
    admin_supabase.set_table_default('leads', [{'status': 'closed_won'}, {'status': 'new'}])
    admin_supabase.set_table_default('appointments', [{'id': 'x'}])
    f = client.get('/api/admin/system-health', headers=H).get_json()['data']['funnel']
    assert f['conversations'] == 2 and f['handoffs'] == 2 and f['leads'] == 2 and f['won'] == 1
    assert f['appointments'] == 1 and f['agent_reply_median_min'] == 12
