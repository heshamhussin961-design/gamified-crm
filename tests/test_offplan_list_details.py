import types


AUTH={'Authorization':'Bearer test-token'}


def test_offplan_list_is_light_and_single_detail_retains_full_record(client,fake_supabase):
    row={'id':'p1','name':'Project','images':['cover.jpg','plan.jpg'],
         'description':'Full English description '*1000,'description_ar':'الوصف الكامل '*1000,
         'amenities':[{'name':'Pool','image':'large.jpg'}]*100,'payment_plan':{'terms':'original'}}
    fake_supabase.set_table_default('offplan_projects',[row])
    listing=client.get('/api/offplan',headers=AUTH)
    assert listing.status_code==200
    result=listing.get_json()['data']['projects'][0]
    assert result=={'id':'p1','name':'Project','images':['cover.jpg'],'_list_summary':True}
    assert len(listing.data)<1000
    detail=client.get('/api/offplan/p1',headers=AUTH)
    assert detail.status_code==200 and detail.get_json()['data']['project']==row
    assert row['images']==['cover.jpg','plan.jpg']


def test_legacy_list_keeps_every_project_beyond_database_page_limit(client,monkeypatch):
    import app
    class Pages:
        def select(self,cols):assert '*' not in cols;return self
        def order(self,*args,**kwargs):return self
        def range(self,start,end):self.start=start;self.end=end;return self
        def execute(self):return types.SimpleNamespace(data=[{'id':str(i),'name':'Project '+str(i)} for i in range(self.start,min(2103,self.end+1))])
    monkeypatch.setattr(app,'db',types.SimpleNamespace(table=lambda name:Pages()))
    response=client.get('/api/offplan',headers=AUTH)
    assert response.status_code==200
    rows=response.get_json()['data']['projects']
    assert len(rows)==2103 and rows[-1]['id']=='2102' and len({r['id'] for r in rows})==2103


def test_missing_project_and_database_failure_are_not_successful_empty_data(client,fake_supabase,monkeypatch):
    import app
    fake_supabase.set_table_default('offplan_projects',[])
    assert client.get('/api/offplan/absent',headers=AUTH).status_code==404
    def fail(name):raise RuntimeError('synthetic database outage')
    monkeypatch.setattr(app,'db',types.SimpleNamespace(table=fail))
    assert client.get('/api/offplan',headers=AUTH).status_code==500
    assert client.get('/api/offplan/p1',headers=AUTH).status_code==500
