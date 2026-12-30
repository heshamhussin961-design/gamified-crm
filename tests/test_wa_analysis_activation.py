"""A newly linked channel must not start unapproved background provider calls."""
import pytest


@pytest.mark.parametrize('disabled', ['0', 'false', 'off'])
def test_disabled_channel_analysis_does_not_call_provider(client, monkeypatch, disabled):
    from modules import messaging
    calls = []
    monkeypatch.setenv('WA_AUTO_ANALYZE', disabled)
    monkeypatch.setattr(messaging.ai_client, 'analyze_chat', lambda *a: calls.append(a))
    assert messaging._wa_refresh_analysis('account', 'chat', '971500000000@s.whatsapp.net') is False
    messaging._wa_analyze_chats('account', [{'jid': '971500000000@s.whatsapp.net', 'messages': [{'body': 'hello'}]}])
    assert calls == []
