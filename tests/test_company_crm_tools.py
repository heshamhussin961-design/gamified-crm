"""Company tools must retain the requesting employee's data boundaries."""
import pytest
from tests.test_company_chat_handoff import setup_adapter, response
from company_workflows import MANAGED_NAMES


@pytest.mark.parametrize('name', list(MANAGED_NAMES.values()))
def test_every_internal_specialist_receives_crm_read_tools(monkeypatch, name):
    answer = response([{'type': 'message', 'content': [{'type': 'output_text', 'text': 'Ready'}]}])
    adapter, calls = setup_adapter(monkeypatch, [answer])
    adapter.run(name, 'Read company data', session={'enable_crm': True, 'crm_actor': 'actor', 'crm_org': 'org'})
    names = {x.get('name') for x in calls[0]['tools']}
    assert {'search_company_crm', 'get_company_crm_record', 'search_offplan_catalog', 'search_market_sales'} <= names


def test_customer_channel_does_not_receive_internal_crm_tools(monkeypatch):
    answer = response([{'type': 'message', 'content': [{'type': 'output_text', 'text': 'Ready'}]}])
    adapter, calls = setup_adapter(monkeypatch, [answer])
    adapter.run('Yusuf', 'Customer', session={'enable_crm':True,'enable_catalog':True,'catalog_audience':'customer'})
    names = {x.get('name') for x in calls[0]['tools']}
    assert 'search_company_crm' not in names and 'search_market_sales' not in names
    assert 'search_offplan_catalog' in names


def test_permission_failure_is_unavailable_not_empty_success(monkeypatch):
    import json
    import company_crm_tools as crm
    def denied(*args):raise PermissionError('Revoked')
    monkeypatch.setattr(crm,'execute',denied)
    first=response([{'type':'function_call','name':'search_company_crm','call_id':'read-1','arguments':json.dumps({'resource':'leads','query':'','status':'','offset':0})}])
    last=response([{'type':'message','content':[{'type':'output_text','text':'Read unavailable'}]}])
    adapter,calls=setup_adapter(monkeypatch,[first,last])
    adapter.run('Hana','Read',session={'enable_crm':True})
    result=json.loads(calls[1]['input'][0]['output'])
    assert result['type']=='PermissionError' and 'rows' not in result
    assert adapter.last_run_meta()['catalogue_reads'][0]['status']=='unavailable'


def test_next_turn_cannot_reuse_protected_provider_context():
    from company_crm_tools import forget_read_context
    value={'crm_read_performed':True,'sid':'old','response_id':'old','pending_tool_outputs':['private'],
           'context_tokens':42,'uncertain':True,'reserved_usd':.5}
    forget_read_context(value)
    assert value=={'uncertain':True,'reserved_usd':.5}


def test_crm_read_receipts_do_not_duplicate_customer_notes_in_telemetry():
    from company_evidence import catalogue_read_receipt
    result={'resource':'leads','rows':[{'id':'one','crm_url':'/app/leads/one','notes':'PRIVATE','phone':'SECRET'}], 'has_more':True}
    receipt=catalogue_read_receipt('search_company_crm',{},result)
    assert receipt['record_ids']==['one'] and receipt['has_more']
    assert 'PRIVATE' not in str(receipt) and 'SECRET' not in str(receipt)
