import copy,json,uuid
from datetime import datetime,timezone
from decimal import Decimal
import pytest
import core,offplan_catalog as catalog,offplan_assets as assets,offplan_translation as translation
from offplan_agent_tools import execute

def test_regulatory_identifiers_and_provenance_remain_exact_while_names_translate():
 payload={'dld_legality':[{'developer_number':'CN-5128721','match_source':'csv:subset','developer_name':'Example Homes'}]}
 wanted=translation.strings(payload)
 assert wanted=={translation.digest('Example Homes'):'Example Homes'}
 result=translation.translated_payload(payload,{translation.digest('Example Homes'):'إكزامبل هومز'})['dld_legality'][0]
 assert result=={'developer_number':'CN-5128721','match_source':'csv:subset','developer_name':'إكزامبل هومز'}

def test_compact_layout_codes_stay_exact_but_bedroom_descriptions_translate():
 for code in ('TH4BR','3BRCBR_TypeB','PH3BR_A'):
  assert not translation.translatable(code)
  assert translation.translated_payload({'name':code},{translation.digest(code):'اسم'})['name']==code
 for description in ('3BR','5 BR Type A','Four Bedroom Townhouse'):
  assert translation.translatable(description)

def test_image_compression_preserves_dimensions_alpha_and_never_expands_file(tmp_path):
 from PIL import Image
 from offplan_image_storage import compress_image
 file=tmp_path/'source.part';image=Image.new('RGBA',(320,240),(40,90,180,120));image.save(file,'PNG',compress_level=0)
 before=file.stat().st_size;kind,changed=compress_image(file,'image/png')
 assert changed and kind=='image/webp' and file.stat().st_size<before
 with Image.open(file) as result:
  assert result.size==(320,240) and result.getpixel((0,0))[3]==120
 document=tmp_path/'document.part';document.write_bytes(b'%PDF-exact-original')
 assert compress_image(document,'application/pdf')==('application/pdf',False)
 assert document.read_bytes()==b'%PDF-exact-original'

def test_brochure_compression_keeps_geometry_and_never_changes_protected_or_signed_pdf(tmp_path):
 import random
 from PIL import Image
 from pypdf import PdfReader,PdfWriter
 from pypdf.generic import ArrayObject,DictionaryObject,NameObject,TextStringObject
 from offplan_image_storage import compress_brochure
 image=Image.frombytes('RGB',(512,512),random.Random(7).randbytes(512*512*3));file=tmp_path/'brochure.part';image.save(file,'PDF',quality=95)
 original=file.stat().st_size;assert compress_brochure(file) and file.stat().st_size<original
 assert len(PdfReader(file).pages)==1 and list(PdfReader(file).pages[0].mediabox)==[0,0,512,512]
 for kind in ('protected','signed'):
  writer=PdfWriter();writer.add_blank_page(width=100,height=100)
  if kind=='protected':writer.encrypt('fixture-password')
  else:
   field=DictionaryObject({NameObject('/FT'):NameObject('/Sig'),NameObject('/T'):TextStringObject('Signature')})
   writer._root_object[NameObject('/AcroForm')]=DictionaryObject({NameObject('/Fields'):ArrayObject([writer._add_object(field)])})
  writer.write(file);before=file.read_bytes();assert not compress_brochure(file) and file.read_bytes()==before

def snapshot():
 return {'id':5,'complete':True,'errors':[],'completed_at':'2026-11-07T00:00:00Z','sections':{
  'project':{'status':200,'data':{'id':5,'name':'Test Tower','developer':{'name':'Test Developer'},'overview':'Two pools and a gym','min_price':1200000,'sale_status':'on_sale','status':'under_construction','construction_end_date':'2029-03-31','cover_image':{'url':'https://reelly-backend.s3.amazonaws.com/test.png'}}},
  'media':{'status':200,'data':{'images':[{'image':{'url':'https://reelly-backend.s3.amazonaws.com/test.png'}},{'image':{'url':'javascript:alert(1)'}}],'files':[{'file_type':'brochure','file':'https://reelly-backend.s3.amazonaws.com/test.pdf'}]}},
  'points-of-interest':{'status':200,'data':{'location':{'country':'AE','region':'Dubai Emirate','district':'JVC'}}},
  'buildings/statistics':{'status':200,'data':{'all_buildings_stats':{'total_units':10,'sold_units':2}}}
 }}

def test_normalization_keeps_source_identity_dates_all_photos_and_brochure():
 row=catalog.normalize(snapshot())
 assert row['name']=='Test Tower' and row['source_id']=='5' and row['source_region']=='Dubai'
 assert row['price_from']==Decimal(1200000) and row['handover_date']=='2029-03-31'
 assert row['images'].adapted==['https://reelly-backend.s3.amazonaws.com/test.png']
 assert row['brochure_url']=='https://reelly-backend.s3.amazonaws.com/test.pdf'

@pytest.mark.parametrize('change',[{'complete':False},{'errors':[{'section':'media'}]},{'id':99}])
def test_partial_or_mismatched_snapshot_is_never_imported(change):
 row=snapshot();row.update(change)
 with pytest.raises(ValueError):catalog.normalize(row)

def test_known_optional_source_outage_keeps_project_but_never_claims_complete():
 row=snapshot();row['complete']=False
 for key in catalog.SOURCE_SECTIONS:row['sections'].setdefault(key,{'status':200,'data':{}})
 row['sections'].pop('buildings/statistics');row['errors']=[{'section':'buildings/statistics','error':'Project source failed: 500'}]
 assert catalog.normalize(row)['source_complete'] is False
 row['errors'][0]['error']='Project source failed: 403'
 with pytest.raises(ValueError):catalog.normalize(row)

@pytest.mark.parametrize('country',['US','SA','',None])
def test_only_verified_uae_projects_enter_catalogue(country):
 row=snapshot();row['sections']['points-of-interest']['data']['location']['country']=country
 with pytest.raises(ValueError):catalog.normalize(row)

def test_unknown_region_remains_unknown_not_guessed_dubai():
 row=snapshot();row['sections']['points-of-interest']['data']['location']['region']=''
 assert catalog.normalize(row)['city'] is None

@pytest.mark.parametrize('original,expected',[('Ras al-Khaimah Emirate','Ras Al Khaimah'),('Umm al-Quwain Emirate','Umm Al Quwain')])
def test_actual_source_region_spelling_maps_to_the_correct_emirate_filter(original,expected):
 row=snapshot();row['sections']['points-of-interest']['data']['location']['region']=original
 assert catalog.normalize(row)['source_region']==expected

def test_capture_timestamp_does_not_invalidate_translation_but_changed_source_does():
 old=snapshot();new=copy.deepcopy(old);new['completed_at']='2026-11-10T00:00:00Z'
 assert catalog.source_hash(new)==catalog.source_hash(old)
 new['sections']['project']['data']['min_price']=1300000
 assert catalog.source_hash(new)!=catalog.source_hash(old)

def test_file_collection_does_not_fetch_browser_or_private_urls():
 value={'image':'https://reelly-backend.s3.amazonaws.com/test.jpg','bad':['http://127.0.0.1/file','https://evil.test/a','https://user:pass@reelly-backend.s3.amazonaws.com/a'],'duplicate':'https://reelly-backend.s3.amazonaws.com/test.jpg'}
 assert assets.source_urls(value)==['https://reelly-backend.s3.amazonaws.com/test.jpg']

def test_shared_pdf_resolves_only_to_public_drive_download_without_credentials():
 url='https://drive.google.com/file/d/public_report-123/view?usp=sharing'
 assert assets.source_urls({'report':url})==[url]
 assert assets.download_url(url)=='https://drive.usercontent.google.com/download?id=public_report-123&export=download'
 for bad in ['https://drive.google.com/uc?export=download&id=secret','https://drive.google.com.evil.test/file/d/report/view','https://owner:secret@drive.google.com/file/d/report/view']:
  assert assets.download_url(bad) is None

def test_asset_signatures_are_tenant_bound_expire_and_cannot_traverse(monkeypatch):
 monkeypatch.setenv('FILE_SIGN_KEY','test-only-signing-value')
 monkeypatch.setattr(assets.time,'time',lambda:1000)
 org=str(uuid.uuid4());key='a'*64;sig=assets.signature(org,key,1100)
 assert assets.verify_signature(org,key,1100,sig)
 assert not assets.verify_signature(str(uuid.uuid4()),key,1100,sig)
 assert not assets.verify_signature(org,key,999,assets.signature(org,key,999))
 assert not assets.verify_signature(org,key,1100,'bad')
 with pytest.raises(ValueError):assets.path(org,'../../secret')

def test_read_tool_has_no_cross_company_fallback(monkeypatch):
 monkeypatch.setattr(core,'get_tenant',lambda:None)
 with pytest.raises(PermissionError):execute('search_offplan_catalog',{}, {'enable_catalog':True})
 monkeypatch.setattr(core,'get_tenant',lambda:'org-a')
 with pytest.raises(PermissionError):execute('search_offplan_catalog',{}, {})
 calls=[]
 monkeypatch.setattr(catalog,'search',lambda *args:calls.append(args) or {'projects':[]})
 execute('search_offplan_catalog',{'query':'Tower','organization':'org-b'},{'enable_catalog':True})
 assert calls[0][0]=='org-a'

def test_translation_protects_all_numbers_and_refuses_loss():
 source='Pay 30% on booking and 70% on 2029-03-31. Price AED 1,200,000.'
 protected,nums=translation.protect(source)
 answer='ادفع ⟦N0⟧% عند الحجز و⟦N1⟧% بتاريخ ⟦N2⟧. السعر ⟦N3⟧ درهم.'
 result=translation.restore(answer,nums)
 assert '30%' in result and '70%' in result and '2029-03-31' in result and '1,200,000' in result
 with pytest.raises(ValueError):translation.restore(answer.replace('⟦N3⟧',''),nums)
 with pytest.raises(ValueError):translation.restore(answer+' ⟦N3⟧',nums)

def test_translation_cache_deduplicates_descriptions_without_rewriting_identifiers():
 value={'name':'Test Tower','overview':'Two pools','developer':{'description':'Two pools'},'email':'office@example.test','id':'unique-123','url':'https://example.test/photo','sale_status':'on_sale','type':'penthouse'}
 words=translation.strings(value)
 assert set(words.values())=={'Test Tower','Two pools','on_sale','penthouse'}
 changed=translation.translated_payload(value,{translation.digest('Two pools'):'حمامان للسباحة'})
 assert changed['developer']['description']=='حمامان للسباحة'
 assert changed['email']==value['email'] and changed['id']==value['id'] and changed['url']==value['url']

def test_unit_reference_and_protected_fields_stay_exact_even_if_text_cached_elsewhere():
 unit={'name':'VWZ-V1-F36-3602','building_id':134,'layout':{'name':'5 BR Type A'},'email':'office@example.test'}
 words=translation.strings(unit)
 assert unit['name'] not in words.values() and unit['layout']['name'] in words.values()
 changed=translation.translated_payload(unit,{translation.digest(unit['name']):'اسم مترجم',translation.digest(unit['email']):'بريد',translation.digest(unit['layout']['name']):'5 غرف نوع أ'})
 assert changed['name']==unit['name'] and changed['email']==unit['email'] and changed['layout']['name']=='5 غرف نوم — النوع A'


def test_descriptive_unit_names_translate_but_reference_codes_remain_exact():
 from offplan_unit_labels import unit_caption
 assert unit_caption('2 BR Typical Unit') == '2 غرف نوم — وحدة نموذجية'
 assert unit_caption('Retail - 04') == 'وحدة تجارية 04'
 for code in ('VWZ-V1-F36-3602','B-103','ES Golf Verge B-1-105','TH_2361'):
  assert unit_caption(code) is None
 row={'name':'Studio Typical Unit','building_id':10,'layout':{'name':'2 BR Type A'}}
 assert 'Studio Typical Unit' in translation.strings(row).values()
 translated=translation.translated_payload(row,{})
 assert translated['name']=='استوديو — وحدة نموذجية'
 assert translated['layout']['name']=='2 غرف نوم — النوع A'

def test_catalogue_model_rounds_preserve_total_usage_and_remaining_budget(monkeypatch):
 import openai_company_agents as adapter
 calls=[]
 def once(name,text,timeout,session,attachments,train):
  calls.append(session.get('request_budget_usd'))
  adapter._local.meta={'state':'ok','sources':[],'web_calls':0}
  if len(calls)==1:session['catalog_continue']=True
  return 'result',0.1
 monkeypatch.setattr(adapter,'_run_once',once)
 session={'request_budget_usd':'0.5'}
 reply,cost=adapter.run('Salma','find',session=session)
 assert reply=='result' and cost==pytest.approx(.2)
 assert calls==['0.5','0.4'] and session['request_budget_usd']=='0.5'

def test_previous_catalogue_calls_remain_billable_if_next_call_fails(monkeypatch):
 import openai_company_agents as adapter
 calls=[]
 def once(name,text,timeout,session,attachments,train):
  calls.append(1)
  if len(calls)==2:raise TimeoutError('uncertain provider request')
  session['catalog_continue']=True
  return 'tool result',.12
 monkeypatch.setattr(adapter,'_run_once',once)
 with pytest.raises(TimeoutError) as error:adapter.run('Salma','find',session={'request_budget_usd':'1'})
 assert error.value.provider_completed_cost_usd==pytest.approx(.12)

def test_iso_timestamps_are_not_sent_for_translation_and_labels_are_separate():
 payload={'last_updated':'2026-11-01T04:17:02.083048Z','building_name':'Object 1'}
 assert set(translation.strings(payload).values())=={'Object 1'}
 assert translation.field_labels(payload)=={'last_updated':'last updated','building_name':'building name'}

def test_source_filenames_are_preserved_while_real_estate_text_is_translated():
 for name in ['clipboard_TWn2CAV6lmRx3FwpXixYg.png','809а.png','jA_removed.pdf','1WOOD Brochure.pdf']:
  assert not translation.translatable(name)
  assert translation.translated_payload(name,{translation.digest(name):'تغيير غير مطلوب'})==name
 assert translation.translatable('State-Of-The-Art Fitness Centers')

def test_translation_schema_requires_each_short_identifier_and_restores_original_hashes():
 wanted={translation.digest('Price 1,200 AED'):'Price 1,200 AED',translation.digest('Fitness center'):'Fitness center'}
 items,literals,aliases,schema=translation.prepare_batch(wanted)
 assert [x['id'] for x in items]==['t0','t1']
 assert translation.prepare_batch(dict(reversed(list(wanted.items()))))==translation.prepare_batch(wanted)
 assert schema['properties']['items']['required']==['t0','t1']
 assert schema['properties']['items']['additionalProperties'] is False
 result={alias:'السعر ⟦N0⟧ درهم' if wanted[key].startswith('Price') else 'مركز لياقة بدنية' for alias,key in aliases.items()}
 translated=translation.decode_batch(json.dumps({'items':result}),literals,aliases)
 assert translated=={translation.digest('Fitness center'):'مركز لياقة بدنية',translation.digest('Price 1,200 AED'):'السعر 1,200 درهم'}
 for invalid in [{'items':{'t0':'السعر ⟦N0⟧ درهم'}},{'items':{'t0':'السعر ⟦N0⟧ درهم','t2':'مركز'}},{'items':{'t0':'السعر ألف درهم','t1':'مركز'}}]:
  with pytest.raises(ValueError):translation.decode_batch(json.dumps(invalid),literals,aliases)

def test_layout_reference_codes_are_exact_but_bedroom_labels_remain_translatable():
 for code in ['STD 14','St_x13','1br_x10','3br_x06']:
  assert not translation.translatable(code)
 for label in ['1br','2br','St','2 BR Type A','Studio apartment with balcony']:
  assert translation.translatable(label)

def test_pending_pdf_download_is_an_attachment_and_closes_source(monkeypatch):
 from app import app
 class Source:
  status_code=200
  headers={'content-length':'14'}
  closed=False
  def iter_content(self,*args):yield b'%PDF-document!'
  def close(self):self.closed=True
 source=Source();calls=[]
 monkeypatch.setattr(assets.requests,'get',lambda *args,**kw:calls.append((args,kw)) or source)
 with app.test_request_context():
  result=assets.stream_source_download('https://reelly-backend.s3.amazonaws.com/a/brochure.pdf')
  assert result.headers['Content-Disposition']=='attachment; filename="brochure.pdf"'
  assert result.get_data()==b'%PDF-document!'
  result.close()
 assert source.closed and calls[0][1]['allow_redirects'] is False

@pytest.mark.parametrize('status,length,body',[(403,10,b'%PDF-no'),(200,assets.MAX_BYTES+1,b'%PDF-big'),(200,20,b'<html>Login</html>')])
def test_pending_download_rejects_access_warning_oversize_and_html(monkeypatch,status,length,body):
 class Source:
  status_code=status
  headers={'content-length':str(length)}
  closed=False
  def iter_content(self,*args):yield body
  def close(self):self.closed=True
 source=Source();monkeypatch.setattr(assets.requests,'get',lambda *a,**kw:source)
 with pytest.raises((RuntimeError,ValueError)):assets.stream_source_download('https://reelly-backend.s3.amazonaws.com/file.pdf')
 assert source.closed
