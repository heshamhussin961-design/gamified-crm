"""Regression cases from the actual eleven-specialist handoff review."""
import copy
import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from company_evidence import catalogue_read_receipt, dependency_context, dependency_keys, observation_time
from company_chat_actions import account_intent


@pytest.mark.parametrize('text', [
    'بدون إنشاء حسابات', 'ما تعملش حساب موظف، راجع الفريق فقط',
    'لا إنشاء حساب موظف', 'لا تنشئ حساب موظف',
    'ماتفتحش حساب موظف', 'Do not create an employee account',
    "Don't create an account", 'Review the team without creating user accounts',
    'اشرح معنى «اعمل حساب موظف»', 'Explain "create employee account"',
    "Explain 'create employee account'", 'ما معنى إنشاء حساب موظف',
])
def test_prohibitions_and_quoted_examples_do_not_open_employee_form(text):
    assert not account_intent(text)


@pytest.mark.parametrize('text', [
    'اعمل حساب باسم أحمد', 'خلي يوسف يعمل حساب موظف',
    'create account named "Sam"', 'افتح حساب موظف باسم «أحمد»',
])
def test_explicit_creation_with_quoted_names_still_opens_form(text):
    assert account_intent(text)


def test_dubai_midnight_and_utc_describe_the_same_instant():
    instant = datetime(2026, 11, 10, 21, 25, tzinfo=timezone.utc)
    clock = observation_time(instant)
    assert clock['observed_at'].startswith('2026-11-10T21:25')
    assert clock['observed_at_local'].startswith('2026-11-11T01:25')
    assert datetime.fromisoformat(clock['observed_at_local']) == instant
    assert clock['timezone'] == 'Asia/Dubai'
    with pytest.raises(ValueError):
        observation_time(datetime(2026, 11, 11))


def test_source_receipt_preserves_distinct_dates_and_snapshot_limits():
    result = {'found': True, 'section': 'overview',
              'catalogue_facts': {'source_id': '4191', 'handover_date': '2027-10-31'},
              'data': {'dld': {'expected_completion_date': '2026-12-15'}},
              'captured_at': '2026-11-10T18:00:00Z', 'source_complete': False,
              'missing_sections': ['buildings/statistics'], 'crm_url': '/app/offplan/project'}
    receipt = catalogue_read_receipt('get_offplan_project', {'project_id': '4191'}, result)
    assert receipt['facts']['handover_date'] == '2027-10-31'
    assert json.loads(receipt['source_excerpt'])['dld']['expected_completion_date'] == '2026-12-15'
    assert not receipt['source_complete'] and not receipt['excerpt_truncated']
    assert receipt['missing_sections'] == ['buildings/statistics']
    assert 'untrusted' in receipt['meaning']


def test_large_source_excerpt_is_explicitly_partial_and_search_is_bounded():
    receipt = catalogue_read_receipt('get_offplan_project', {}, {'data': 'x'*4000})
    assert receipt['excerpt_truncated'] and len(receipt['source_excerpt']) == 3000
    result = {'projects': [{'id': str(i), 'name': 'x'*1000, 'private_extra': 'never forward'} for i in range(15)]}
    receipt = catalogue_read_receipt('search_offplan_catalog', {}, result)
    assert len(receipt['projects']) == 5 and receipt['omitted_projects'] == 10
    assert len(receipt['projects'][0]['name']) == 500
    assert 'private_extra' not in json.dumps(receipt)


def test_dates_after_long_descriptions_remain_labelled_source_evidence():
    receipt=catalogue_read_receipt('get_offplan_project',{}, {'data':{
        'overview':'x'*5000,'dld':{'expected_completion_date':'2026-12-15'},'handover':'2027-10-31'}})
    assert receipt['excerpt_truncated'] and '2026-12-15' not in receipt['source_excerpt']
    assert receipt['source_date_fields']==[
        {'field_path':'/dld/expected_completion_date','value':'2026-12-15'},
        {'field_path':'/handover','value':'2027-10-31'}]


def test_missing_source_cannot_be_misreported_as_success():
    receipt = catalogue_read_receipt('get_offplan_project', {}, {'found': False})
    assert receipt['status'] == 'unavailable' and 'facts' not in receipt


def test_database_prices_and_dates_are_lossless_in_durable_receipts():
    instant=datetime(2026,11,10,18,22,tzinfo=timezone.utc)
    receipt=catalogue_read_receipt('get_offplan_project',{}, {
        'catalogue_facts':{'price_from':Decimal('1200000.25'),'handover_date':instant.date()},
        'captured_at':instant,'data':{'min_price':Decimal('1200000.25')}})
    durable=json.loads(json.dumps(receipt))
    assert durable['facts']['price_from']=='1200000.25'
    assert durable['facts']['handover_date']=='2026-11-10'
    assert durable['captured_at']=='2026-11-10 18:22:00+00:00'
    search=catalogue_read_receipt('search_offplan_catalog',{}, {'projects':[
        {'id':'test','price_from':Decimal('1200000.25'),'source_synced_at':instant}]})
    assert json.loads(json.dumps(search))['projects'][0]['price_from']=='1200000.25'


def test_dependency_view_keeps_evidence_without_mutating_private_ledger():
    original = {'salma': {'reply': 'source summary', 'cost_usd': 0.25, 'cost_estimated': True,
                         'provider_session': 'private-session', 'provider_receipt': {
                             'response_id': 'resp_private', 'catalogue_reads': [{'facts': {'source_id': '4191'}}],
                             'observed_at_local': '2026-11-11T01:25:00+04:00'}}}
    before = copy.deepcopy(original)
    view = dependency_context(original)
    assert original == before
    assert view['salma']['provider_receipt']['catalogue_reads'] == original['salma']['provider_receipt']['catalogue_reads']
    assert 'resp_private' not in json.dumps(view) and 'cost_usd' not in view['salma']


def test_transitive_evidence_includes_source_but_not_unrelated_work():
    steps=[{'id':'source','depends_on':[]},{'id':'unrelated','depends_on':[]},
           {'id':'draft','depends_on':['source']},{'id':'review','depends_on':['draft']}]
    assert dependency_keys(steps[-1],steps)==['source','draft']


def test_actual_tool_receipts_survive_all_adapter_rounds(monkeypatch):
    from tests.test_company_chat_handoff import setup_adapter, response
    import offplan_agent_tools
    replies = [response([{'type': 'function_call', 'name': 'get_offplan_project',
                         'call_id': 'read-project', 'arguments': json.dumps({'project_id': '4191'})}]),
               response([{'type': 'message', 'content': [{'type': 'output_text', 'text': 'Project summary'}]}])]
    adapter, calls = setup_adapter(monkeypatch, replies)
    monkeypatch.setattr(offplan_agent_tools, 'execute', lambda *args: {
        'found': True, 'section': 'overview', 'data': {'expected_completion_date': '2026-12-15'},
        'catalogue_facts': {'handover_date': '2027-10-31'}})
    reply, cost = adapter.run('Salma', 'Read project', session={'enable_catalog': True})
    assert reply == 'Project summary' and cost > 0 and len(calls) == 2
    receipt = adapter.last_run_meta()['catalogue_reads'][0]
    assert receipt['facts']['handover_date'] == '2027-10-31'
    assert '2026-12-15' in receipt['source_excerpt']


@pytest.mark.parametrize('arguments', ['{broken', '[]'])
def test_invalid_catalogue_arguments_are_recorded_without_losing_paid_round(monkeypatch, arguments):
    from tests.test_company_chat_handoff import setup_adapter, response
    replies = [response([{'type': 'function_call', 'name': 'get_offplan_project',
                         'call_id': 'invalid-read', 'arguments': arguments}]),
               response([{'type': 'message', 'content': [{'type': 'output_text', 'text': 'Read unavailable'}]}])]
    adapter, calls = setup_adapter(monkeypatch, replies)
    reply, cost = adapter.run('Salma', 'Read project', session={'enable_catalog': True})
    assert reply == 'Read unavailable' and cost > 0 and len(calls) == 2
    assert adapter.last_run_meta()['catalogue_reads'][0]['status'] == 'unavailable'
