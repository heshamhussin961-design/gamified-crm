"""Synthetic WhatsApp transport failures, provider replies and acknowledgements."""

import logging
from unittest.mock import Mock

import pytest
import requests

import whatsapp_client as wa

PHONE = '15550001234'
TOKEN = 'synthetic-private-token'
TEXT = 'synthetic customer text'
LINK = f'https://example.invalid/{PHONE}?access_token={TOKEN}'
PRIVATE = f'{LINK} {TEXT}'


@pytest.mark.parametrize('row,expected', [
    ({'direction': 'inbound', 'wa_status': 'received'}, True),
    ({'direction': 'inbound', 'wa_status': 'failed'}, True),
    ({'direction': 'inbound'}, True),
    ({'direction': 'outbound'}, True),
    ({'direction': 'outbound', 'wa_status': None}, True),
    ({'direction': 'outbound', 'wa_status': 'sent'}, True),
    ({'direction': 'outbound', 'wa_status': 'delivered'}, True),
    ({'direction': 'outbound', 'wa_status': 'read'}, True),
    ({'direction': 'outbound', 'wa_status': 'failed'}, False),
    ({'direction': 'outbound', 'wa_status': 'skipped'}, False),
    ({'direction': 'outbound', 'wa_status': 'queued'}, False),
    ({'direction': 'outbound', 'wa_status': ''}, False),
    ({'direction': 'unknown', 'wa_status': 'sent'}, False),
    ({}, False),
])
def test_only_confirmed_or_legacy_outbound_messages_count_as_contact(row, expected):
    assert wa.is_contact(row) is expected


@pytest.fixture
def http(monkeypatch, caplog):
    monkeypatch.setattr(wa, 'PHONE_ID', PHONE)
    monkeypatch.setattr(wa, 'TOKEN', TOKEN)
    caplog.set_level(logging.WARNING, logger=wa.logger.name)
    transport = Mock()
    monkeypatch.setattr(wa.requests, 'post', transport.post)
    monkeypatch.setattr(wa.requests, 'get', transport.get)
    return transport


def reply(status, payload):
    response = Mock(status_code=status, ok=status < 400, text=PRIVATE)
    if isinstance(payload, Exception):
        response.json.side_effect = payload
    else:
        response.json.return_value = payload
    return response


def check_warning(caplog, result, operation):
    warnings = [row for row in caplog.records if row.name == wa.logger.name]
    assert len(warnings) == 1 and operation in warnings[0].getMessage()
    assert not warnings[0].exc_info
    for value in (PHONE, TOKEN, TEXT, LINK):
        assert value not in caplog.text
        assert value not in str(result)


@pytest.mark.parametrize('operation,args', [
    ('send_text', (PHONE, TEXT)),
    ('send_template', (PHONE, 'welcome', 'en', [TEXT])),
    ('send_media', (PHONE, 'image', LINK, TEXT)),
    ('send_document', (PHONE, LINK, 'file.pdf', TEXT)),
    ('mark_as_read', ('wamid.private',)),
])
def test_transport_failure_is_logged_once_without_retry_or_sensitive_text(http, caplog, operation, args):
    http.post.side_effect = requests.Timeout(PRIVATE)
    result = getattr(wa, operation)(*args)
    http.post.assert_called_once()
    assert result['ok'] is False and isinstance(result['error'], str)
    check_warning(caplog, result, operation)
    assert 'Timeout' in caplog.text


@pytest.mark.parametrize('status,body', [
    (500, ValueError(PRIVATE)),
    (200, ValueError(PRIVATE)),
    (200, {'error': {'message': PRIVATE}}),
    (200, {'messages': [{'id': ''}]}),
    (200, {'success': True}),
    (200, []),
    (302, {'messages': [{'id': 'wamid.unexpected'}]}),
])
def test_unconfirmed_send_never_reports_success(http, caplog, status, body):
    http.post.return_value = reply(status, body)
    result = wa.send_text(PHONE, TEXT)
    assert result['ok'] is False and result['status'] == status and result['error']
    http.post.assert_called_once()
    check_warning(caplog, result, 'send_text')


def test_provider_failure_retains_only_safe_diagnostics(http, caplog):
    http.post.return_value = reply(400, {'error': {'code': 131026, 'message': PRIVATE}})
    result = wa.send_text(PHONE, TEXT)
    assert result['ok'] is False and result['status'] == 400
    assert result['error']['error']['code'] == 131026
    check_warning(caplog, result, 'send_text')
    assert '400' in caplog.text and '131026' in caplog.text


def test_receipt_and_message_acknowledgements_are_distinct(http, caplog):
    sent = {'messages': [{'id': 'wamid.test'}]}
    read = {'success': True}
    http.post.side_effect = [reply(200, sent), reply(200, read), reply(200, {'success': False})]
    assert wa.send_text(PHONE, TEXT) == {'ok': True, 'message_id': 'wamid.test', 'data': sent}
    assert wa.mark_as_read('wamid.test') == {'ok': True, 'message_id': None, 'data': read}
    result = wa.mark_as_read('wamid.test')
    assert result['ok'] is False
    check_warning(caplog, result, 'mark_as_read')


@pytest.mark.parametrize('metadata', [ValueError(PRIVATE), {'error': PRIVATE}, {'url': LINK}])
def test_media_failures_do_not_log_urls_or_exception_text(http, caplog, metadata):
    http.get.side_effect = [reply(200, metadata), requests.ConnectionError(PRIVATE)]
    assert wa.download_media('media-id') is None
    assert http.get.call_count == (2 if metadata == {'url': LINK} else 1)
    check_warning(caplog, None, 'download_media')


def test_download_and_missing_credentials_keep_existing_contracts(http, monkeypatch, caplog):
    http.get.side_effect = [reply(200, {'url': LINK}), Mock(ok=True, status_code=200, content=b'file')]
    assert wa.download_media('media-id') == b'file'
    monkeypatch.setattr(wa, 'TOKEN', '')
    assert wa.download_media('media-id') is None
    assert wa.send_document(PHONE, LINK) == {'ok': False, 'skipped': True, 'reason': 'credentials_missing'}
    assert http.get.call_count == 2
    http.post.assert_not_called()
    assert not caplog.records
