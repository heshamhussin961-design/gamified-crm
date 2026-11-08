"""The chat must expose actual CRM destinations and the UI's construction filters."""
import pytest
import offplan_agent_tools as tool


def test_filters_and_crm_destination_are_preserved(monkeypatch):
 monkeypatch.setattr(tool.core,'get_tenant',lambda:'tenant-a')
 calls=[]
 monkeypatch.setattr(tool.catalog,'search',lambda *args:calls.append(args) or {'projects':[{'id':'project-id','images':[]}],'total':1})
 result=tool.execute('search_offplan_catalog',{'developer_id':'developer-a','sale_status':'on_sale','construction_status':'under_construction','date_field':'handover','date_from':'2027-01-01','date_to':'2029-12-31','sort_order':'asc'}, {'enable_catalog':True})
 assert calls[0][0]=='tenant-a'
 assert calls[0][7:]==('developer-a','on_sale','under_construction','handover','2027-01-01','2029-12-31','asc')
 assert result['projects'][0]['crm_url']=='/app/offplan/project-id'


@pytest.mark.parametrize('section',['media','documents'])
def test_original_downloads_are_tenant_bound_paginated_and_not_invented(monkeypatch,section):
 monkeypatch.setattr(tool.core,'get_tenant',lambda:'tenant-a')
 monkeypatch.setattr(tool.catalog,'details',lambda org,pid:{'id':'project-id','name':'Tower','original':{},'source_synced_at':'2026-11-06'})
 calls=[]
 def files(org,source):
  calls.append(org)
  return [{'name':str(i),'mime':'application/pdf','is_image':False,'status':'ready' if i else 'pending','download_url':'/api/offplan/catalog-assets/tenant-a/'+str(i)+'?signature=bounded&download=1'} for i in range(20)]
 monkeypatch.setattr(tool.assets,'file_manifest',files)
 result=tool.execute('get_offplan_project',{'project_id':'project-id','section':section,'field':'','offset':15},{'enable_catalog':True})
 assert calls==['tenant-a']
 assert result['crm_url']=='/app/offplan/project-id'
 assert result['documents']['total']==20 and len(result['documents']['items'])==5
 assert result['documents']['items'][0]['download_url'].endswith('15?signature=bounded&download=1')
 assert result['documents']['has_more'] is False
 if section=='documents':assert len(result['data']['items'])==5
 assert result['captured_at']=='2026-11-06'


def test_catalogue_access_denied_before_signing_a_file(monkeypatch):
 monkeypatch.setattr(tool.core,'get_tenant',lambda:None)
 monkeypatch.setattr(tool.assets,'file_manifest',lambda *a:pytest.fail('Unauthorized signing'))
 with pytest.raises(PermissionError):tool.execute('get_offplan_project',{'section':'documents'}, {'enable_catalog':True})


def test_source_project_name_cannot_inject_destination(monkeypatch):
 assert tool.project_url('../../other?token=x')=='/app/offplan/..%2F..%2Fother%3Ftoken%3Dx'
