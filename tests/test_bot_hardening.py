"""Robustness tests — the bot must never crash on malformed AI output."""

import ai_client
import bot_agents

# ── _extract_json must only accept dicts (reject list/scalar JSON) ──

def test_extract_json_rejects_list():
    assert bot_agents._extract_json('[1, 2, 3]') is None


def test_extract_json_rejects_scalar_string():
    assert bot_agents._extract_json('"hello"') is None


def test_extract_json_rejects_number():
    assert bot_agents._extract_json('42') is None


def test_extract_json_still_accepts_dict():
    assert bot_agents._extract_json('{"a": 1}') == {'a': 1}


# ── call_bot stays a dict even when the model returns junk JSON ──

def test_call_bot_nondict_json_falls_back(monkeypatch):
    monkeypatch.setattr(bot_agents, 'generate_text', lambda *a, **k: '[1, 2, 3]')
    res = bot_agents.call_bot('yusuf', 'عايز شقة')
    assert isinstance(res, dict) and 'reply' in res


# ── orchestrator never crashes on null reply / wrong-typed fields ──

def _conv(bot='khaled'):
    return [{'id': 'c1', 'current_bot': bot, 'state': 'active',
             'customer_data': {}, 'whatsapp_number': '201000'}]


def test_handle_null_reply_no_crash(fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv('khaled'))
    fake_supabase.set_table_default('bot_messages', [])
    monkeypatch.setattr(bot_agents, 'generate_text', lambda *a, **k: '{"route":"khaled","reply":null}')
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'مرحبا')
    assert res['reply'] == ''            # null reply → empty string, no exception


def test_handle_collected_as_list_no_crash(fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv('yusuf'))
    fake_supabase.set_table_default('bot_messages', [])
    # collected is a list (wrong type) — must be ignored, not crash
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"handoff":false,"collected":[1,2],"reply":"تمام"}')
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'شقة')
    assert res['reply'] == 'تمام'


def test_handle_garbage_ai_no_crash(fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv('sara'))
    fake_supabase.set_table_default('bot_messages', [])
    monkeypatch.setattr(bot_agents, 'generate_text', lambda *a, **k: 'لا يوجد JSON هنا إطلاقاً')
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'وظيفة')
    assert isinstance(res.get('reply'), str)   # fallback reply, no exception


def test_transcribe_and_cv_safe_on_empty():
    assert ai_client.transcribe_audio(b'') == ''
    assert ai_client.read_cv_image(b'') == ''
