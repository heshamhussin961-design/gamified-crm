"""Tests for WhatsApp bot routing and exit mechanisms."""

import json
import bot_agents


def _conv(bot='khaled', state='active', customer_data=None):
    if customer_data is None:
        customer_data = {}
    return [{'id': 'conv-1', 'current_bot': bot, 'state': state,
             'customer_data': customer_data, 'whatsapp_number': '201000'}]


def test_menu_keyword_resets_bot(fake_supabase, monkeypatch):
    # Set up a conversation that is handed off and has custom data
    fake_supabase.set_table_default('bot_conversations', _conv('sara', 'handed_off', {'position': 'sales'}))
    fake_supabase.set_table_default('bot_messages', [])
    
    # When Khaled is run, he will reply with a menu
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"route":"khaled","reply":"أهلاً بك في القائمة"}')

    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'الرجوع للقائمة الرئيسية')
    
    assert 'القائمة' in res['reply']
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    
    # Assert database state has been reset to active, khaled, and empty customer data
    assert any(
        (c.get('data') or {}).get('current_bot') == 'khaled' and
        (c.get('data') or {}).get('state') == 'active' and
        (c.get('data') or {}).get('customer_data') == {}
        for c in updates
    )


def test_sara_routes_to_khaled_on_out_of_scope(fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv('sara', 'active', {'position': 'sales'}))
    fake_supabase.set_table_default('bot_messages', [])
    
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"route":"khaled","reply":"أنا متخصصة في التوظيف فقط، هحولك لخالد"}')
    
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'عايز شقة عقار')
    
    assert 'خالد' in res['reply']
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    
    # Assert bot has been changed to khaled and customer data cleared
    assert any(
        (c.get('data') or {}).get('current_bot') == 'khaled' and
        (c.get('data') or {}).get('customer_data') == {}
        for c in updates
    )


def test_sara_rejection_auto_resets_to_khaled(fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv('sara', 'active', {'experience_years': '0'}))
    fake_supabase.set_table_default('bot_messages', [])
    
    # Mock Sara evaluating candidate as unqualified
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"qualified":false,"score":20,"summary":"غير مناسب","reply":"شكراً لاهتمامك"}')
    
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'ليس لدي خبرة')
    
    assert 'شكراً' in res['reply']
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    
    # Assert bot is reset to khaled and state to active so next message goes to khaled
    assert any(
        (c.get('data') or {}).get('current_bot') == 'khaled' and
        (c.get('data') or {}).get('state') == 'active' and
        (c.get('data') or {}).get('customer_data') == {}
        for c in updates
    )
