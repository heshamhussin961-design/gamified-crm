"""Tests for the AI bot orchestrator (bot_agents.py)."""

import json

import bot_agents
import whatsapp_client
import pytest

# كل الاختبارات هنا بتفترض التوجيه بين تلات شخصيات شغّال —
# يعني BOT_SINGLE مطفي. شوف الفكسچر في conftest.py.
pytestmark = pytest.mark.usefixtures("multi_bot")


# ── helpers ───────────────────────────────────────────────────────────

def test_extract_json_direct():
    assert bot_agents._extract_json('{"a": 1}') == {'a': 1}


def test_extract_json_embedded_in_prose():
    raw = 'تمام، ده ردي: {"route": "yusuf", "reply": "hi"} خلاص'
    assert bot_agents._extract_json(raw) == {'route': 'yusuf', 'reply': 'hi'}


def test_extract_json_invalid_returns_none():
    assert bot_agents._extract_json('no json here') is None


def test_detect_lang_arabic():
    assert bot_agents._detect_lang('عايز شقة في دبي') == 'ar'


def test_detect_lang_english():
    assert bot_agents._detect_lang('I want an apartment in Dubai') == 'en'


def test_detect_lang_empty_defaults_arabic():
    assert bot_agents._detect_lang('') == 'ar'


def test_build_summary():
    out = bot_agents._build_summary({'name': 'أحمد', 'budget': '2M'})
    assert 'الاسم: أحمد' in out and 'الميزانية: 2M' in out


# ── call_bot ──────────────────────────────────────────────────────────

def test_call_bot_parses_ai_json(monkeypatch):
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"route": "sara", "reply": "تحويل"}')
    res = bot_agents.call_bot('khaled', 'عايز اشتغل عندكم')
    assert res['route'] == 'sara'


def test_call_bot_fallback_arabic(monkeypatch):
    """
    ⚠️ كوميت c4d6e44 (٢٠٢٦-٠٨-٣٠) بدّل الرد الاحتياطي من عبارة عامة
    ثابتة («يا فندم») لسؤال توضيحي حقيقي. مبنعتمدش على نص الرسالة —
    ده بيتغيّر مع كل تحسين — بنعتمد على العلامة `_fallback` اللي
    قياس جودة البوت بيقرا منها.
    """
    monkeypatch.setattr(bot_agents, 'generate_text', lambda *a, **k: 'not json')
    res = bot_agents.call_bot('yusuf', 'عايز شقة')
    assert res['handoff'] is False
    assert res.get('_fallback') is True
    assert res['reply'].strip()   # مش رد فاضي


def test_call_bot_fallback_english(monkeypatch):
    monkeypatch.setattr(bot_agents, 'generate_text', lambda *a, **k: 'garbage')
    res = bot_agents.call_bot('yusuf', 'I want an apartment please')
    assert res['handoff'] is False
    assert res.get('_fallback') is True
    assert res['reply'].strip()


# ── orchestrator ──────────────────────────────────────────────────────

def _conv(bot='khaled', state='active'):
    return [{'id': 'conv-1', 'current_bot': bot, 'state': state,
             'customer_data': {}, 'whatsapp_number': '201000'}]


def test_handle_routes_khaled_to_yusuf(fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv('khaled'))
    fake_supabase.set_table_default('bot_messages', [])
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"route":"yusuf","reply":"هحولك ليوسف"}')
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'عايز شقة')
    assert 'يوسف' in res['reply']
    updates = [c for c in fake_supabase.calls() if c.get('op') == 'update']
    assert any((c.get('data') or {}).get('current_bot') == 'yusuf' for c in updates)


def test_handle_yusuf_handoff_creates_lead(fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv('yusuf'))
    fake_supabase.set_table_default('bot_messages', [])
    fake_supabase.set_table_default('employees', [{'id': 'agent-1'}])
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"handoff":true,"summary":"اسم: احمد | منطقة: مارينا","reply":"تمام"}')
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'مارينا تمام')
    assert res['handoff_to'] == 'agent-1'
    assert res['notify'] and res['notify']['type'] == 'sales_handoff'
    inserts = [c for c in fake_supabase.calls() if c.get('op') == 'insert']
    assert inserts, 'expected lead/message inserts'


def test_handle_sara_qualified(fake_supabase, monkeypatch):
    # كل الخانات اتجمعت ما عدا التوافر -> رد العميل يكمّلها، وخبرة 3 سنين تأهّله -> hr_handoff
    _c = _conv('sara', 'active')
    _c[0]['customer_data'] = {'experience_years': '3', 'expected_salary': '9000', '_await': 'availability'}
    fake_supabase.set_table_default('bot_conversations', _c)
    fake_supabase.set_table_default('bot_messages', [])
    fake_supabase.set_table_default('employees', [{'id': 'omar-1'}])
    monkeypatch.setattr(bot_agents, 'generate_text', lambda *a, **k: '{}')
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', 'أقدر أبدأ حالاً')
    assert res['notify'] and res['notify']['type'] == 'hr_handoff'


def test_handle_empty_message_noop(fake_supabase):
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', '')
    assert res['reply'] == ''


# ── media helpers ─────────────────────────────────────────────────────

def test_send_document_skips_without_credentials(monkeypatch):
    monkeypatch.setattr(whatsapp_client, '_configured', lambda: False)
    res = whatsapp_client.send_document('201000', 'https://x/doc.pdf')
    assert res.get('skipped') is True


def test_download_media_none_without_credentials():
    assert whatsapp_client.download_media('media-123') is None


def test_read_cv_image_empty_bytes():
    import ai_client
    assert ai_client.read_cv_image(b'') == ''
