from types import SimpleNamespace
import requests
import meta_ads
import fb_lead_sync


class Response:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status
    def json(self):
        return self.data


def fake_provider(monkeypatch, payloads):
    monkeypatch.setattr(meta_ads, '_token', lambda: 'T' * 60)
    sequence = iter(payloads)
    calls = []
    def get(url, **kwargs):
        calls.append((url, kwargs))
        result = next(sequence)
        if isinstance(result, Exception):
            raise result
        return result
    monkeypatch.setattr(meta_ads.requests, 'get', get)
    return calls


def test_all_pages_forms_and_leads_and_page_tokens_are_used(monkeypatch):
    calls = fake_provider(monkeypatch, [
        Response({'data':[{'id':'p1','access_token':'page1'}], 'paging':{'next':'ignored','cursors':{'after':'p2'}}}),
        Response({'data':[{'id':'p2','access_token':'page2'}]}),
        Response({'data':[{'id':'f1','name':'one','leads_count':2}]}),
        Response({'data':[{'id':'l1','field_data':[{'name':'phone_number','values':['123']}]}], 'paging':{'next':'ignored','cursors':{'after':'l2'}}}),
        Response({'data':[{'id':'l2','field_data':[{'name':'email','values':['sample@example.test']}]}]}),
        Response({'data':[{'id':'f2','leads_count':0}], 'paging':{'next':'ignored','cursors':{'after':'f3'}}}),
        Response({'data':[{'id':'f3','leads_count':0}]}),
    ])
    result = meta_ads.pull_recent_leads()
    assert result['ok'] and result['forms_scanned'] == 3
    assert [r['leadgen_id'] for r in result['leads']] == ['l1','l2']
    assert calls[1][1]['params']['after'] == 'p2'
    assert calls[2][1]['headers']['Authorization'] == 'Bearer page1'
    assert calls[5][1]['headers']['Authorization'] == 'Bearer page2'
    assert all('access_token' not in c[1]['params'] for c in calls)


def test_provider_permission_error_is_not_successful_zero(monkeypatch):
    fake_provider(monkeypatch,[Response({'data':[{'id':'p','access_token':'pt'}]}),
                              Response({'error':{'code':190,'message':'private token'}},400)])
    result=meta_ads.pull_recent_leads()
    assert not result['ok'] and '190' in result['error']
    assert 'private token' not in result['error']


def test_connection_error_never_leaks_request_url(monkeypatch):
    fake_provider(monkeypatch,[requests.ConnectionError('https://secret/?access_token=secret')])
    result=meta_ads.pull_recent_leads()
    assert not result['ok'] and 'secret' not in result['error']


def test_looping_or_missing_cursor_is_incomplete(monkeypatch):
    fake_provider(monkeypatch,[Response({'data':[],'paging':{'next':'https://not-meta.invalid/?secret=1'}})])
    result=meta_ads.pull_recent_leads()
    assert not result['ok'] and 'incomplete' in result['error']


def test_company_page_scope_never_reads_other_company_forms(monkeypatch):
    calls=fake_provider(monkeypatch,[Response({'data':[
        {'id':'ours','access_token':'ours-token'},{'id':'other','access_token':'other-token'}]}),
        Response({'data':[]})])
    assert meta_ads.pull_recent_leads(page_ids=['ours'])['ok']
    assert len(calls)==2 and calls[1][0].endswith('/ours/leadgen_forms')


def test_missing_company_page_is_not_silent_zero(monkeypatch):
    fake_provider(monkeypatch,[Response({'data':[{'id':'other','access_token':'other-token'}]})])
    result=meta_ads.pull_recent_leads(page_ids=['ours'])
    assert not result['ok'] and 'inaccessible' in result['error']


def test_fifty_batch_mode_ignores_old_single_employee_setting(monkeypatch):
    import core
    monkeypatch.setenv('LEAD_BATCHES_ENABLED','1')
    monkeypatch.setenv('DEFAULT_ORG_ID','our-org')
    monkeypatch.setenv('FB_LEADS_ASSIGN_TO','departed-employee')
    monkeypatch.setattr(core,'get_tenant',lambda:'our-org')
    assert fb_lead_sync.legacy_assignment_owner() == ''


def test_import_preserves_source_time_and_existing_customer(monkeypatch):
    class FakeDB:
        def table(self, name): return self
        def select(self, *args): return self
        def eq(self, *args): return self
        def limit(self, *args): return self
        def execute(self): return SimpleNamespace(data=[])
    monkeypatch.setattr(fb_lead_sync,'_ensure_db',lambda:None)
    monkeypatch.setattr(fb_lead_sync,'db',FakeDB())
    monkeypatch.setattr(fb_lead_sync,'legacy_assignment_owner',lambda:'')
    monkeypatch.setattr(meta_ads,'pull_recent_leads',lambda **kw:{'ok':True,'leads':[
        {'leadgen_id':'123','phone':'0501234567','created_time':'2026-10-09T10:00:00+0000','form_id':'456'}]})
    rows=[]
    def upsert(db,row,**kwargs):
        rows.append((row,kwargs));return {'id':'existing'},False
    monkeypatch.setattr(fb_lead_sync,'upsert_lead',upsert)
    result=fb_lead_sync._sync()
    assert result['ok'] and result['updated']==1
    row,options=rows[0]
    assert row['created_at'].startswith('2026-10-09')
    assert row['facebook_form_id']=='456' and 'assigned_to' not in row
    assert options['allow_reactivate'] is False


def test_email_only_repeated_source_id_does_not_insert(monkeypatch):
    class Existing:
        def table(self,*a):return self
        def select(self,*a):return self
        def eq(self,*a):return self
        def limit(self,*a):return self
        def execute(self):return SimpleNamespace(data=[{'id':'already-there'}])
    monkeypatch.setattr(fb_lead_sync,'_ensure_db',lambda:None)
    monkeypatch.setattr(fb_lead_sync,'legacy_assignment_owner',lambda:'')
    monkeypatch.setattr(fb_lead_sync,'db',Existing())
    monkeypatch.setattr(meta_ads,'pull_recent_leads',lambda **kw:{'ok':True,'leads':[{'leadgen_id':'1','email':'test@example.test'}]})
    monkeypatch.setattr(fb_lead_sync,'upsert_lead',lambda *a,**kw:(_ for _ in ()).throw(AssertionError('duplicate insert')))
    assert fb_lead_sync._sync()['updated']==1
