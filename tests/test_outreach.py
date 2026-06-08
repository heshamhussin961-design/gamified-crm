"""Tests for the bulk WhatsApp outreach engine."""

import outreach


def test_harvest_inserts_missing_numbers(fake_supabase):
    # leads default returned for both the 'existing' select AND inserts;
    # set existing leads to empty so harvested numbers get inserted.
    calls_table = {'n': 0}

    # bot_conversations has two numbers, leads has none -> both harvested
    fake_supabase.set_table_default('leads', [])
    fake_supabase.set_table_default('bot_conversations',
                                    [{'whatsapp_number': '201000'}, {'whatsapp_number': '201111'}])
    res = outreach.harvest_numbers(fake_supabase)
    assert res['harvested_new'] == 2
    inserts = [c for c in fake_supabase.calls() if c.get('op') == 'insert']
    assert len(inserts) == 2


def test_harvest_skips_existing(fake_supabase):
    fake_supabase.set_table_default('leads', [{'phone_clean': '201000'}])
    fake_supabase.set_table_default('bot_conversations', [{'whatsapp_number': '201000'}])
    res = outreach.harvest_numbers(fake_supabase)
    assert res['harvested_new'] == 0


def test_run_bulk_outreach_requires_template(fake_supabase):
    res = outreach.run_bulk_outreach(fake_supabase, lambda *a: {'ok': True}, '')
    assert res['sent'] == 0 and 'error' in res


def test_run_bulk_outreach_sends_and_records(fake_supabase):
    fake_supabase.set_table_default('bot_outreach', [])  # nothing sent yet
    fake_supabase.set_table_default('leads', [
        {'id': 'l1', 'phone': '201000', 'phone_clean': '201000', 'name': 'أحمد'},
        {'id': 'l2', 'phone': '201111', 'phone_clean': '201111', 'name': 'سارة'},
    ])
    sent_to = []

    def send_fn(phone, tpl, lang, variables):
        sent_to.append(phone)
        return {'ok': True, 'message_id': 'm1'}

    res = outreach.run_bulk_outreach(fake_supabase, send_fn, 'welcome_ar', daily_cap=10)
    assert res['sent'] == 2
    assert set(sent_to) == {'201000', '201111'}
    # each send recorded in bot_outreach
    inserts = [c for c in fake_supabase.calls()
               if c.get('op') == 'insert' and (c.get('data') or {}).get('template') == 'welcome_ar']
    assert len(inserts) == 2


def test_run_bulk_outreach_respects_daily_cap(fake_supabase):
    fake_supabase.set_table_default('bot_outreach', [])
    fake_supabase.set_table_default('leads', [
        {'id': f'l{i}', 'phone': f'2010{i:04d}', 'phone_clean': f'2010{i:04d}'} for i in range(10)
    ])
    res = outreach.run_bulk_outreach(fake_supabase, lambda *a: {'ok': True}, 'tpl', daily_cap=3)
    assert res['sent'] == 3


def test_run_bulk_outreach_skips_already_sent(fake_supabase):
    # All leads already in bot_outreach for this template -> nothing to send
    fake_supabase.set_table_default('bot_outreach', [{'phone': '201000'}])
    fake_supabase.set_table_default('leads', [
        {'id': 'l1', 'phone': '201000', 'phone_clean': '201000'},
    ])
    res = outreach.run_bulk_outreach(fake_supabase, lambda *a: {'ok': True}, 'tpl', daily_cap=10)
    assert res['sent'] == 0
