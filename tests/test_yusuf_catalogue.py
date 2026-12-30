"""Yusuf must read current project facts without receiving internal company records."""
import json
import pytest


def test_yusuf_receives_read_tools_and_actual_scoped_results(monkeypatch):
    from tests.test_company_chat_handoff import setup_adapter, response
    import core
    import offplan_catalog
    monkeypatch.setattr(core, 'get_tenant', lambda: 'company-a')
    reads = []
    monkeypatch.setattr(offplan_catalog, 'search', lambda *a, **k: reads.append((a, k)) or {'projects': [{'id': 'project', 'name': 'Actual Tower', 'price_from': 825000}], 'total': 2108, 'has_more': True, 'offset': 0})
    replies = [response([{'type': 'function_call', 'name': 'search_offplan_catalog', 'call_id': 'catalogue', 'arguments': json.dumps({'query': 'Actual', 'offset': 0})}]), response([{'type': 'message', 'content': [{'type': 'output_text', 'text': 'Actual Tower starts from AED 825000 in the saved snapshot'}]}])]
    adapter, calls = setup_adapter(monkeypatch, replies)
    reply, cost = adapter.run('Yusuf', 'Find Actual Tower', session={'enable_catalog': True, 'catalog_audience': 'customer'})
    assert len(calls) == 2 and cost > 0
    assert {t['name'] for t in calls[0]['tools']} == {'search_offplan_catalog', 'get_offplan_project'}
    assert reads[0][0][0] == 'company-a'
    result = json.loads(calls[1]['input'][0]['output'])
    assert result['total'] == 2108
    assert result['projects'][0]['price_from'] == 825000
    assert '/app/' not in json.dumps(result)
    assert 'owner' not in calls[1]['input'][-1]['content'][0]['text'].lower()
    assert '825000' in reply
    assert adapter.last_run_meta()['catalogue_reads'][0]['projects'][0]['price_from'] == 825000


def test_public_project_detail_excludes_broker_contacts_and_escrow(monkeypatch):
    import core, offplan_catalog
    import yusuf_catalog_tools as tool
    monkeypatch.setattr(core, 'get_tenant', lambda: 'company-a')
    calls = []
    row = {'id': 'p', 'name': 'Tower', 'name_ar': 'البرج', 'developer': 'Builder', 'description': 'Public description', 'price_from': 1000000,
           'source_synced_at': '2026-11-12', 'source_complete': False,
           'original': {'sections': {'project': {'status': 200, 'data': {'escrow_account': 'PRIVATE-BANK', 'broker': {'phone': 'PRIVATE-PHONE'}}}, 'sales-contacts': {'status': 200, 'data': {'secret': 'INTERNAL'}}}, 'errors': [{'section': 'buildings/statistics'}]},
           'notes': 'PRIVATE-NOTES', 'organization_id': 'company-a'}
    monkeypatch.setattr(offplan_catalog, 'details', lambda org, pid: calls.append((org, pid)) or row)
    result = tool.execute('get_offplan_project', {'project_id': 'p', 'section': 'overview', 'offset': 0}, {'enable_catalog': True, 'catalog_audience': 'customer'})
    assert calls == [('company-a', 'p')]
    assert result['data']['description'] == 'Public description'
    assert result['catalogue_facts']['name_ar'] == 'البرج'
    assert result['source_complete'] is False and result['missing_sections'] == ['buildings/statistics']
    assert 'PRIVATE' not in json.dumps(result) and 'INTERNAL' not in json.dumps(result)
    with pytest.raises(ValueError):
        tool.execute('get_offplan_project', {'project_id': 'p', 'section': 'sales-contacts'}, {'enable_catalog': True})


def test_units_payment_and_search_are_paginated_not_silently_truncated(monkeypatch):
    import core, offplan_catalog
    import yusuf_catalog_tools as tool
    monkeypatch.setattr(core, 'get_tenant', lambda: 'company-a')
    units = [{'id': i, 'price': 700000 + i, 'bedrooms': 2, 'buyer_phone': 'PRIVATE'} for i in range(17)]
    row = {'id': 'p', 'name': 'Tower', 'payment_plan': {'results': [{'name': '60/40', 'steps': [{'percent': 60, 'description': 'During construction', 'bank_account': 'PRIVATE'}]}]}, 'original': {'sections': {'units': {'status': 200, 'data': {'results': units}}}}}
    monkeypatch.setattr(offplan_catalog, 'details', lambda *a: row)
    result = tool.execute('get_offplan_project', {'project_id': 'p', 'section': 'units', 'offset': 10}, {'enable_catalog': True})
    assert len(result['data']['items']) == 5 and result['data']['total'] == 17 and result['data']['next_offset'] == 15
    assert 'PRIVATE' not in json.dumps(result)
    payment = tool.execute('get_offplan_project', {'project_id': 'p', 'section': 'payment_plan'}, {'enable_catalog': True})
    assert payment['data']['items'][0]['steps'][0]['percent'] == 60
    assert 'PRIVATE' not in json.dumps(payment)


@pytest.mark.parametrize('tenant,enabled', [(None, True), ('a', False)])
def test_no_catalogue_read_without_server_tenant_and_capability(monkeypatch, tenant, enabled):
    import core, offplan_catalog
    import yusuf_catalog_tools as tool
    monkeypatch.setattr(core, 'get_tenant', lambda: tenant)
    monkeypatch.setattr(offplan_catalog, 'search', lambda *a, **k: pytest.fail('Unscoped read'))
    with pytest.raises(PermissionError):
        tool.execute('search_offplan_catalog', {}, {'enable_catalog': enabled})


def test_manual_project_keeps_its_original_payment_text(monkeypatch):
    import core, offplan_catalog, yusuf_catalog_tools as tool
    monkeypatch.setattr(core, 'get_tenant', lambda: 'company-a')
    monkeypatch.setattr(offplan_catalog, 'details', lambda *a: {'id': 'manual', 'name': 'Manual project', 'source': 'manual', 'payment_plan': '60% during construction, 40% on handover'})
    result = tool.execute('get_offplan_project', {'project_id': 'manual', 'section': 'payment_plan'}, {'enable_catalog': True})
    assert result['data']['text'] == '60% during construction, 40% on handover'
    assert result['source_complete'] is True


@pytest.mark.parametrize('persona,role,enabled', [('yusuf', 'owner', True), ('salma', 'owner', True), ('yusuf', 'accountant', False)])
def test_owner_chat_has_catalogue_without_changing_salma_capability(client, admin_supabase, monkeypatch, persona, role, enabled):
    import core, company_context, company_chat_handoff, company_agent_runtime as runtime
    import modules.company_chat as chat
    monkeypatch.setattr(core, 'get_tenant', lambda: 'company-a')
    monkeypatch.setattr(core, 'get_setting', lambda *a, **k: {})
    monkeypatch.setattr(core, 'set_setting', lambda *a: None)
    monkeypatch.setattr(company_context, 'context_block', lambda *a: '')
    monkeypatch.setattr(chat, '_agent_files', lambda *a, **k: ('', None, {}))
    monkeypatch.setattr(chat, '_file_key', lambda: 'test-only')
    monkeypatch.setattr(company_chat_handoff, 'existing', lambda *a: None)
    monkeypatch.setattr(runtime, 'budget_ok', lambda: True)
    monkeypatch.setattr(runtime, 'last_run_meta', lambda: {'state': 'ok'})
    seen = []
    monkeypatch.setattr(runtime, 'run', lambda name, text, **kw: seen.append((name, dict(kw['session']))) or ('Project found', 0))
    result = chat._answer({'message': 'Find a saved project in Dubai', 'request_id': 'test-request'}, persona, 'company-a', 'owner-a', role)
    assert result['reply'] == 'Project found'
    assert seen[0][1]['enable_catalog'] is enabled
