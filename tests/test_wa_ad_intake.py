"""Paid inbound QR enquiries are captured without enabling replies or private-chat capture."""
import pytest


@pytest.mark.parametrize('direction,group,referral,expected', [
    ('inbound',False,{'source_id':'ad-1','headline':'Project'},1),
    ('inbound',False,{},0),
    ('outbound',False,{'source_id':'ad-1'},0),
    ('inbound',True,{'source_id':'ad-1'},0),
])
def test_ad_enquiry_capture_with_bot_off(client,fake_supabase,monkeypatch,direction,group,referral,expected):
    import modules.messaging as m
    import modules.ref_links
    import wa_gateway
    monkeypatch.setenv('WA_GATEWAY_SECRET','testing-only')
    monkeypatch.setenv('WA_QUAL_ENABLED','0')
    monkeypatch.setattr(m,'_wa_is_customer',lambda *_:False)
    monkeypatch.setattr(m,'_wa_account_on_hold',lambda *_:False)
    monkeypatch.setattr(m,'_wa_bot_enabled',lambda *_:False)
    monkeypatch.setattr(m,'_wa_refresh_analysis',lambda *a,**k:None)
    monkeypatch.setattr(modules.ref_links,'claim_from_message',lambda *a:False)
    monkeypatch.setattr(wa_gateway,'send_message',lambda *a,**k:pytest.fail('Unexpected customer message'))
    got=[]
    monkeypatch.setattr(m,'_auto_create_lead_from_whatsapp',lambda phone,msg:got.append((phone,msg)) or {'id':'new-lead'})
    response=client.post('/api/wa/gateway/inbound',headers={'X-Gateway-Secret':'testing-only'},json={
        'account_id':'account','chat_jid':'971500000001@s.whatsapp.net','from':'971500000001',
        'direction':direction,'is_group':group,'ad_referral':referral,'body':'Test enquiry','name':'Test'})
    assert response.status_code==200
    assert len(got)==expected
    if expected:
        assert got[0][1]['referral']==referral
