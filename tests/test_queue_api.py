"""Queue controls use the authenticated employee and a server-resolved tenant."""
import uuid
import core
import company_workflow_store as store

HEADERS = {'Authorization': 'Bearer fake-token'}


def test_queue_receipt_only_updates_selected_task(client, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('employees', [
        {'id':'test-user-id','role':'owner','is_active':True}])
    monkeypatch.setattr(core,'get_tenant',lambda:'sample-organization')
    calls=[]
    def update(*args):
        calls.append(args)
        return {'id':args[2], 'queue':{'held':True,'urgent':False,'can_manage':True}}
    monkeypatch.setattr(store,'set_queue',update)
    key=str(uuid.uuid4())
    url=f'/api/agent/workflows/{key}/queue'
    assert client.post(url,json={'action':'hold'}).status_code==403
    assert client.post(url,headers=HEADERS,json={'action':'hold','extra':1}).status_code==400
    response=client.post(url,headers=HEADERS,json={'action':'hold'})
    assert response.status_code==200
    assert response.get_json()['data']['queue']['held'] is True
    assert calls==[('sample-organization','test-user-id',key,'hold')]


def test_manager_can_view_but_not_control_queue(client, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('employees', [
        {'id':'test-user-id','role':'manager','is_active':True}])
    monkeypatch.setattr(core,'get_tenant',lambda:'sample-organization')
    calls=[]
    monkeypatch.setattr(store,'set_queue',lambda *args:calls.append(args))
    response=client.post(f'/api/agent/workflows/{uuid.uuid4()}/queue',headers=HEADERS,
                         json={'action':'resume'})
    assert response.status_code==403
    assert not calls
