from unittest.mock import patch
import firebase_client

AUTH={'Authorization':'Bearer fake-token'}
TOKEN='ExponentPushToken[test-device-token]'

def test_modern_expo_token_and_malformed_success(monkeypatch):
    from tests.test_expo_push import _Resp
    assert firebase_client.is_expo_token('ExpoPushToken[abc]')
    monkeypatch.setattr(firebase_client._urlrequest,'urlopen',lambda *a,**k:_Resp({'data':{}}))
    assert not firebase_client.send_expo_push(TOKEN,'Test','Test')['ok']

def test_registration_does_not_claim_success_when_database_fails(client, fake_supabase):
    with patch('modules.profile.db.table',side_effect=RuntimeError('database unavailable')):
        r=client.post('/api/me/push-token',headers=AUTH,json={'token':TOKEN,'platform':'ios'})
    assert r.status_code == 503

def test_registration_validates_platform_and_token(client):
    for body in ({'token':['bad']},{'token':TOKEN,'platform':'other'},{'token':'a b c'},{'token':'x'*4097}):
        assert client.post('/api/me/push-token',headers=AUTH,json=body).status_code==400

def test_unregister_is_limited_to_callers_device(client,fake_supabase):
    r=client.delete('/api/me/push-token',headers=AUTH,json={'token':TOKEN})
    assert r.status_code==200
    deleted=[c for c in fake_supabase.calls() if c.get('op')=='delete']
    assert len(deleted)==2
    assert all(c['filters']['employee_id']=='test-user-id' for c in deleted)
    assert deleted[0]['filters']['token']==TOKEN

def test_self_test_cannot_target_someone_elses_device(client,fake_supabase):
    fake_supabase.set_table_default('device_tokens',[])
    with patch('firebase_client.send_push') as send:
        r=client.post('/api/me/push-test',headers=AUTH,json={'token':TOKEN})
    assert r.status_code==403
    send.assert_not_called()

def test_provider_acceptance_is_not_reported_as_delivery(client,fake_supabase):
    fake_supabase.set_table_default('device_tokens',[{'id':'device'}])
    with patch('firebase_client.send_push',return_value={'ok':True,'message_id':'provider-ticket'}) as send:
        r=client.post('/api/me/push-test',headers=AUTH,json={'token':TOKEN})
    assert r.status_code==200
    body=r.get_json()['data']
    assert body['accepted'] and body['delivery_confirmed'] is False
    assert send.call_args.args[3]['employee_id']=='test-user-id'


def test_single_colleague_transfer_opens_the_transferred_lead(client, fake_supabase, monkeypatch):
    import modules.leads as leads
    fake_supabase.set_table_default('leads', [{'id':'00000000-0000-4000-8000-000000000001',
        'assigned_to':'test-user-id','name':'Test lead','phone':'0500000000'}])
    monkeypatch.setattr(leads, 'hidden_lead_owner_ids', lambda _: set())
    monkeypatch.setattr(leads, 'deny_private_assign', lambda *a: None)
    with patch.object(leads, 'send_push_to_employee') as send:
        response=client.post('/api/leads/my-transfer',headers=AUTH,json={
            'lead_ids':['00000000-0000-4000-8000-000000000001'],'target':'colleague'})
    assert response.status_code==200
    send.assert_called_once_with('colleague','📋 ليد جديد','اتعين ليك: Test lead',
        '/admin#lead-00000000-0000-4000-8000-000000000001')
    notices=[c['data'] for c in fake_supabase.calls() if c.get('op')=='insert'
             and isinstance(c.get('data'),dict) and c['data'].get('event_type')=='lead_assigned']
    assert len(notices)==1 and notices[0]['employee_id']=='colleague'
    assert notices[0]['metadata']['lead_id']=='00000000-0000-4000-8000-000000000001'


def test_mobile_token_is_sent_once_across_old_and_new_registration(client, fake_supabase, monkeypatch):
    import core
    fake_supabase.set_table_default('device_tokens',[
        {'token':TOKEN,'platform':'ios'},{'token':TOKEN,'platform':'ios'}])
    fake_supabase.set_table_default('push_subscriptions',[
        {'device_token':TOKEN,'platform':'ios'},
        {'device_token':'another-test-device-token','platform':'android'}])
    monkeypatch.setattr(core,'lang_of',lambda _: 'en')
    with patch('threading.Thread') as thread, patch('firebase_client.send_push',return_value={'ok':True}) as send:
        core.send_push_to_employee('recipient','Private customer name','Private phone','/notifications')
        thread.call_args.kwargs['target']()
    assert send.call_count==2
    assert {call.kwargs['device_token'] for call in send.call_args_list}=={TOKEN,'another-test-device-token'}
    assert all(call.kwargs['data']=={'url':'/notifications','employee_id':'recipient'} for call in send.call_args_list)
    assert all(call.kwargs['body']=='Open Al Saeb to view your work update.' for call in send.call_args_list)
