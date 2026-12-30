"""Exercise the installed PostgREST builder rather than a chainable fake."""
import json

import httpx
import pytest
from postgrest import SyncPostgrestClient, SyncRequestBuilder

import core


def test_negated_filter_keeps_company_on_the_executed_query():
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json=[])

    with httpx.Client(base_url='https://db.invalid', transport=httpx.MockTransport(respond)) as db:
        query = core._ScopedQuery(SyncRequestBuilder(db, '/leads'), 'company-a').select('id')
        query.not_.is_('assigned_to', 'null').order('id').range(0, 24).execute()

    assert len(requests) == 1
    params = requests[0].url.params
    assert params['assigned_to'] == 'not.is.null'
    assert params.get_list('organization_id') == ['eq.company-a']


@pytest.mark.parametrize('terminal', [None, 'single', 'maybe_single'])
def test_nulls_last_ordering_preserves_sealed_company_and_other_filters(terminal):
    seen=[]
    def respond(request):
        seen.append(request)
        return httpx.Response(200,json={'id':'test'} if terminal else [])
    client=SyncPostgrestClient('https://database.example.test')
    client.session.close()
    client.session=httpx.Client(base_url='https://database.example.test',transport=httpx.MockTransport(respond))
    try:
        query=core._ScopedQuery(client.from_('leads'),'company-a').select('*').eq('id','test').order('created_at',desc=True)
        if terminal:query=getattr(query,terminal)()
        query.params=query.params.remove('order').add('order','created_at.desc.nullslast')
        with pytest.raises(ValueError):
            query.params=query.params.remove('organization_id').add('organization_id','eq.company-b')
        with pytest.raises(ValueError):
            query.params=query.params.remove('id')
        query.execute()
        assert seen[0].url.params['order']=='created_at.desc.nullslast'
        assert seen[0].url.params.get_list('organization_id')==['eq.company-a']
        assert seen[0].url.params['id']=='eq.test'
    finally:client.session.close()


@pytest.mark.parametrize('operation', ['insert', 'upsert'])
@pytest.mark.parametrize('keyword', [False, True])
def test_insert_builder_executes_with_stamped_company(operation, keyword):
    seen=[]
    def respond(request):
        seen.append(request)
        return httpx.Response(201, json=[json.loads(request.content)])
    client=SyncPostgrestClient('https://database.example.test')
    client.session.close()
    client.session=httpx.Client(base_url='https://database.example.test',transport=httpx.MockTransport(respond))
    try:
        wrapped=core._ScopedQuery(client.from_('leads'),'company-a')
        body={'name':'synthetic','organization_id':'company-b'}
        method=getattr(wrapped,operation)
        result=(method(json=body) if keyword else method(body)).execute()
        assert result.data[0]['organization_id']=='company-a'
        assert len(seen)==1
        assert seen[0].url.params.get('organization_id') is None
    finally:client.session.close()


def test_update_cannot_move_record_to_another_company():
    seen=[]
    def respond(request):
        seen.append(request)
        return httpx.Response(200,json=[])
    client=SyncPostgrestClient('https://database.example.test')
    client.session.close()
    client.session=httpx.Client(base_url='https://database.example.test',transport=httpx.MockTransport(respond))
    try:
        core._ScopedQuery(client.from_('leads'),'company-a').update({'organization_id':'company-b','name':'new'}).eq('id','test').execute()
        assert json.loads(seen[0].content)['organization_id']=='company-a'
        assert seen[0].url.params['organization_id']=='eq.company-a'
        assert seen[0].url.params['id']=='eq.test'
    finally:client.session.close()


@pytest.mark.parametrize('terminal', ['single', 'maybe_single'])
def test_single_record_builder_is_scoped_before_terminal_conversion(terminal):
    seen=[]
    def respond(request):
        seen.append(request)
        return httpx.Response(200,json={'id':'test','organization_id':'company-a'})
    client=SyncPostgrestClient('https://database.example.test')
    client.session.close()
    client.session=httpx.Client(base_url='https://database.example.test',transport=httpx.MockTransport(respond))
    try:
        query=core._ScopedQuery(client.from_('employees'),'company-a').select('*').eq('id','test').eq('organization_id','company-b')
        result=getattr(query,terminal)().execute()
        assert result.data['id']=='test'
        assert seen[0].url.params['organization_id']=='eq.company-a'
        assert seen[0].url.params['id']=='eq.test'
    finally:client.session.close()
