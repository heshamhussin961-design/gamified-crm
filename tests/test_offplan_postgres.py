"""Real database contracts in an exact disposable schema; never live catalogue rows."""
import os,uuid,logging
from pathlib import Path
from decimal import Decimal
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import pytest,psycopg2
from psycopg2 import sql
import offplan_catalog as catalog,offplan_translation as translation,offplan_assets as assets,offplan_documents as documents,offplan_visual_text as visual
from tests.test_offplan_catalog import snapshot

pytestmark=pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'),reason='Requires explicit isolated PostgreSQL test DSN')

@pytest.fixture
def catalogue(monkeypatch):
 dsn=os.environ['COMPANY_WORKFLOW_TEST_DSN'];namespace='saeb_offplan_test_'+uuid.uuid4().hex
 org,other=str(uuid.uuid4()),str(uuid.uuid4());admin=psycopg2.connect(dsn)
 with admin,admin.cursor() as q:
  q.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(namespace)))
  q.execute(sql.SQL('SET LOCAL search_path TO {},public,pg_catalog').format(sql.Identifier(namespace)))
  q.execute('CREATE TABLE organizations(id uuid PRIMARY KEY)');q.execute('INSERT INTO organizations VALUES(%s),(%s)',(org,other))
  q.execute('CREATE TABLE offplan_projects (LIKE public.offplan_projects INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES)')
  q.execute('CREATE TABLE developers (LIKE public.developers INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES)')
  q.execute((Path(__file__).parents[1]/'migrations/2026_11_07_offplan_source_catalog.sql').read_text())
  q.execute((Path(__file__).parents[1]/'migrations/2026_11_07_offplan_text_coverage.sql').read_text())
  q.execute((Path(__file__).parents[1]/'migrations/2026_11_07_offplan_construction_filters.sql').read_text())
 @contextmanager
 def connect():
  conn=psycopg2.connect(dsn,options='-c search_path='+namespace+',pg_catalog')
  try:
   with conn:yield conn
  finally:conn.close()
 for module in (catalog,translation,assets,documents,visual):monkeypatch.setattr(module,'connection',connect)
 try:yield org,other,connect
 finally:
  assert namespace=='saeb_offplan_test_'+namespace[-32:] and len(namespace)==len('saeb_offplan_test_')+32
  with admin,admin.cursor() as q:q.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(namespace)))
  admin.close()

def test_import_identity_organization_fence_and_full_pagination(catalogue):
 org,other,connect=catalogue
 row=snapshot();row['sections']['project']['data']['developer']['id']=5
 with connect() as c,c.cursor() as q:
  q.execute("INSERT INTO developers(id,organization_id,name,default_commission_rate) VALUES(%s,%s,'Test Developer',7.5)",(str(uuid.uuid4()),org))
 first=catalog.import_project(org,row);repeat=catalog.import_project(org,row)
 assert first['created'] and not repeat['created'] and first['id']==repeat['id']
 assert catalog.search(other)['total']==0 and catalog.details(other,first['id']) is None
 with connect() as c,c.cursor() as q:
  q.execute('SELECT catalog_source_id,default_commission_rate FROM developers WHERE organization_id=%s',(org,));assert q.fetchall()==[('reelly:5',Decimal('7.5'))]
  q.execute("INSERT INTO offplan_projects(id,organization_id,name,status) SELECT gen_random_uuid(),%s,'Pagination fixture '||n,'active' FROM generate_series(1,1105) n",(org,))
 result=catalog.search(org,offset=1100,limit=20)
 assert result['total']==1106 and len(result['projects'])==6 and not result['has_more']

def test_parallel_budget_reservations_never_exceed_owner_approval(catalogue):
 org,other,connect=catalogue
 with connect() as c,c.cursor() as q:q.execute('INSERT INTO offplan_translation_budgets(organization_id,approved_usd) VALUES(%s,.03)',(org,))
 def attempt(_):
  try:translation.reserve_budget(org,Decimal('.02'));return True
  except RuntimeError:
   logging.getLogger(__name__).debug('Expected concurrent budget refusal')
   return False
 with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(attempt,range(3)))
 assert results.count(True)==1
 with pytest.raises(RuntimeError):translation.reserve_budget(other,Decimal('.001'))
 translation.settle_budget(org,Decimal('.02'),Decimal('.003'))
 with connect() as c,c.cursor() as q:
  q.execute('SELECT spent_and_reserved_usd FROM offplan_translation_budgets WHERE organization_id=%s',(org,));assert q.fetchone()[0]==Decimal('.003')


def test_real_construction_sorting_ranges_and_sale_status_are_independent(catalogue):
 org,other,connect=catalogue
 entries=[('Future','2028-01-01','2029-01-01','under_construction','on_sale'),('Old','2022-01-01','2024-01-01','completed','on_sale'),('Mid A','2025-01-01','2027-01-01','under_construction','out_of_stock'),('Mid B','2025-01-01','2027-06-01','under_construction','on_sale'),('Missing',None,None,'under_construction','on_sale')]
 with connect() as c,c.cursor() as q:
  for name,start,end,state,sale in entries:
   q.execute('INSERT INTO offplan_projects(id,organization_id,name,source_construction_start,handover_date,source_construction_status,source_sale_status,source_synced_at) VALUES(gen_random_uuid(),%s,%s,%s,%s,%s,%s,%s)',(org,name,start,end,state,sale,'2099-01-01' if name=='Old' else '2020-01-01'))
 newest=catalog.search(org);oldest=catalog.search(org,sort_order='asc')
 assert [p['name'] for p in newest['projects']]==['Future','Mid A','Mid B','Old','Missing']
 assert [p['name'] for p in oldest['projects']]==['Old','Mid A','Mid B','Future','Missing']
 assert newest['missing_date_count']==1 and newest['projects'][0]['source_construction_start']=='2028-01-01'
 assert [p['name'] for p in catalog.search(org,date_from='2025-01-01',date_to='2025-01-01')['projects']]==['Mid A','Mid B']
 assert [p['name'] for p in catalog.search(org,construction_status='under_construction',sale_status='on_sale',date_to='2026-12-31')['projects']]==['Mid B']
 assert [p['name'] for p in catalog.search(org,date_field='handover',date_from='2024-01-01',date_to='2024-01-01')['projects']]==['Old']
 assert catalog.search(other,sale_status='on_sale')['total']==0
 assert catalog.search(org,offset=1,limit=2)['projects']==newest['projects'][1:3]


def test_construction_migration_backfills_original_dates_without_guessing(catalogue):
 org,other,connect=catalogue;row=snapshot();row['sections']['project']['data'].update(construction_start_date='2024-02-29',status='completed')
 created=catalog.import_project(org,row)
 with connect() as c,c.cursor() as q:
  q.execute('UPDATE offplan_projects SET source_construction_start=NULL,source_construction_status=NULL WHERE id=%s',(created['id'],))
  q.execute((Path(__file__).parents[1]/'migrations/2026_11_07_offplan_construction_filters.sql').read_text())
 result=catalog.search(org)['projects'][0]
 assert result['source_construction_start']=='2024-02-29' and result['source_construction_status']=='completed'


def test_visual_receipt_and_reservation_are_atomic_and_unknown_cannot_retry(catalogue):
 org,other,connect=catalogue;key='a'*64
 with connect() as c,c.cursor() as q:q.execute('INSERT INTO offplan_translation_budgets(organization_id,approved_usd) VALUES(%s,.3)',(org,))
 assert visual.claim(org,key,{'kind':'test'}) is None
 with pytest.raises(RuntimeError,match='unresolved'):visual.claim(org,key,{'kind':'test'})
 with pytest.raises(RuntimeError,match='budget'):visual.claim(org,'b'*64,{'kind':'test'})
 with pytest.raises(RuntimeError,match='budget'):visual.claim(other,key,{'kind':'test'})
 with connect() as c,c.cursor() as q:
  q.execute('SELECT batch_key,status FROM offplan_translation_batches');assert q.fetchall()==[(key,'unknown')]
  q.execute('SELECT spent_and_reserved_usd FROM offplan_translation_budgets WHERE organization_id=%s',(org,));assert q.fetchone()[0]==Decimal('.2')


def test_visual_settlement_is_single_and_success_is_reusable(catalogue):
 from types import SimpleNamespace
 org,other,connect=catalogue;key='a'*64
 with connect() as c,c.cursor() as q:q.execute('INSERT INTO offplan_translation_budgets(organization_id,approved_usd) VALUES(%s,1)',(org,))
 visual.claim(org,key,{'kind':'test'})
 response=SimpleNamespace(usage=SimpleNamespace(input_tokens=100,output_tokens=10),id='test-receipt',status='completed',output_text='{"text":"Price 857.13","unreadable":[]}')
 value,cost=visual.record(org,key,response)
 assert value['text']=='Price 857.13' and cost==.000032
 assert visual.claim(org,key,{'kind':'test'})==value
 with pytest.raises(RuntimeError,match='already settled'):visual.record(org,key,response)
 with connect() as c,c.cursor() as q:
  q.execute('SELECT spent_and_reserved_usd FROM offplan_translation_budgets WHERE organization_id=%s',(org,));assert q.fetchone()[0]==Decimal('.000032')


def test_incomplete_visual_output_is_kept_and_never_used_as_complete(catalogue):
 from types import SimpleNamespace
 org,other,connect=catalogue;key='a'*64
 with connect() as c,c.cursor() as q:q.execute('INSERT INTO offplan_translation_budgets(organization_id,approved_usd) VALUES(%s,1)',(org,))
 visual.claim(org,key,{'kind':'test'})
 response=SimpleNamespace(usage=SimpleNamespace(input_tokens=100,output_tokens=10),id='test-incomplete',status='incomplete',output_text='{"text":"partial')
 with pytest.raises(RuntimeError,match='Incomplete'):visual.record(org,key,response)
 with pytest.raises(RuntimeError,match='unresolved'):visual.claim(org,key,{'kind':'test'})
 with connect() as c,c.cursor() as q:
  q.execute('SELECT status,error,output FROM offplan_translation_batches WHERE organization_id=%s AND batch_key=%s',(org,key));assert q.fetchone()==('received','provider_incomplete',response.output_text)


def test_competing_visual_calls_can_only_reserve_once(catalogue):
 org,other,connect=catalogue;key='a'*64
 with connect() as c,c.cursor() as q:q.execute('INSERT INTO offplan_translation_budgets(organization_id,approved_usd) VALUES(%s,1)',(org,))
 def attempt(_):
  try:return visual.claim(org,key,{'kind':'test'}) is None
  except RuntimeError:
   logging.getLogger(__name__).debug('Expected duplicate visual receipt refusal')
   return False
 with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(attempt,range(3)))
 assert results.count(True)==1
 with connect() as c,c.cursor() as q:
  q.execute('SELECT spent_and_reserved_usd FROM offplan_translation_budgets WHERE organization_id=%s',(org,));assert q.fetchone()[0]==Decimal('.2')


def test_pdf_review_blocks_paid_translation_and_retains_coverage(catalogue,monkeypatch,tmp_path):
 import json
 from types import SimpleNamespace
 org,other,connect=catalogue;key='a'*64;sha='b'*64
 with connect() as c,c.cursor() as q:
  q.execute("INSERT INTO offplan_catalog_assets(organization_id,asset_key,source_url,status,mime,content_sha256) VALUES(%s,%s,'https://reelly-backend.s3.amazonaws.com/test.pdf','ready','application/pdf',%s)",(org,key,sha))
 monkeypatch.setattr(documents,'path',lambda *_:tmp_path/'test.pdf')
 monkeypatch.setattr(documents,'translate_texts',lambda *_:pytest.fail('Unreviewed OCR made a paid request'))
 extracted={'text':'Page 1\nPrice AED 1500','pages':2,'pages_without_text':[2],'engine':'fixture'}
 monkeypatch.setattr(documents.subprocess,'run',lambda *a,**kw:SimpleNamespace(stdout=json.dumps(extracted)))
 assert documents.translate_document(org,key)['needs_ocr']
 with connect() as c,c.cursor() as q:
  q.execute('SELECT original_text,text_status,text_details FROM offplan_catalog_assets WHERE organization_id=%s AND asset_key=%s',(org,key));row=q.fetchone()
  assert row[0]==extracted['text'] and row[1]=='needs_ocr' and row[2]['pages_without_text']==[2]
 assert documents.translate_document(org,key)['needs_review']
 with pytest.raises(ValueError,match='unavailable'):documents.translate_document(other,key)
 with connect() as c,c.cursor() as q:q.execute("UPDATE offplan_catalog_assets SET text_status='extraction_review' WHERE organization_id=%s AND asset_key=%s",(org,key))
 assert documents.translate_document(org,key)['needs_review']

def test_map_and_exact_developer_filter_include_every_project_and_stay_tenant_bound(catalogue):
 org,other,connect=catalogue
 dev=str(uuid.uuid4());other_dev=str(uuid.uuid4())
 with connect() as c,c.cursor() as q:
  q.execute("INSERT INTO developers(id,organization_id,name) VALUES(%s,%s,'Example'),(%s,%s,'Example Plus')",(dev,org,other_dev,org))
  q.execute("INSERT INTO offplan_projects(id,organization_id,name,developer,lat,lng) SELECT gen_random_uuid(),%s,'Map fixture '||n,'Example',25.1,55.2 FROM generate_series(1,2097) n",(org,))
  q.execute("INSERT INTO offplan_projects(id,organization_id,name,developer) VALUES(gen_random_uuid(),%s,'No coordinates','Example Plus')",(org,))
  q.execute("UPDATE offplan_projects SET price_from=1360000,handover_date='2029-07-01',source_sale_status='on_sale',images='[\"https://example.test/cover.jpg\",\"https://example.test/second.jpg\"]'::jsonb WHERE organization_id=%s AND lat IS NOT NULL",(org,))
 mapped=catalog.map_projects(org)
 assert mapped['total']==2098 and mapped['mapped']==2097 and mapped['missing_coordinates']==1
 assert mapped['projects'][0]['cover_image']=='https://example.test/cover.jpg'
 assert mapped['projects'][0]['handover_date']=='2029-07-01'
 assert mapped['projects'][0]['price_from']==1360000
 assert 'images' not in mapped['projects'][0]
 assert catalog.map_projects(other)['projects']==[]
 assert catalog.search(org,developer_id=dev)['total']==2097
 assert catalog.search(other,developer_id=dev)['total']==0
 assert catalog.search(org,developer_id=other_dev)['total']==1
 choices=catalog.developer_choices(org)['developers']
 assert {str(r['id']):r['project_count'] for r in choices}=={dev:2097,other_dev:1}
 assert catalog.developer_choices(other)['developers']==[]

def test_actual_owner_snapshot_when_supplied(catalogue):
 import json
 if not os.getenv('OFFPLAN_SAMPLE_PATH'):pytest.skip('No owner snapshot supplied')
 row=json.loads(Path(os.environ['OFFPLAN_SAMPLE_PATH']).read_text())
 org,other,connect=catalogue
 first=catalog.import_project(org,row);repeat=catalog.import_project(org,row)
 assert first['created'] and not repeat['created'] and first['id']==repeat['id']
 assert catalog.details(other,first['id']) is None
 assert catalog.overview(org)['total']==1
 with connect() as c,c.cursor() as q:
  q.execute('SELECT count(*) FROM developers WHERE organization_id=%s',(org,));assert q.fetchone()[0]==1
  q.execute('SELECT count(*) FROM offplan_catalog_assets WHERE organization_id=%s',(org,));assert q.fetchone()[0]>1
  q.execute('SELECT count(*) FROM offplan_catalog_assets WHERE organization_id=%s AND compress_pdf',(org,));assert q.fetchone()[0]>0

def test_invalid_translation_keeps_valid_paid_results_and_records_exact_cost(catalogue,monkeypatch):
 from types import SimpleNamespace
 import json,core,openai_company_agents
 org,_,connect=catalogue
 with connect() as c,c.cursor() as q:q.execute('INSERT INTO offplan_translation_budgets(organization_id,approved_usd) VALUES(%s,.1)',(org,))
 wanted={translation.digest('Pool'):'Pool',translation.digest('Park'):'Park'}
 aliases=translation.prepare_batch(wanted)[2]
 values={alias:'حمام سباحة' if wanted[key]=='Pool' else 'Park' for alias,key in aliases.items()}
 response=SimpleNamespace(status='completed',id='fixture-response',output_text=json.dumps({'items':values}),usage=SimpleNamespace(input_tokens=10,output_tokens=10))
 monkeypatch.setattr(core,'get_tenant',lambda:org)
 monkeypatch.setattr(openai_company_agents,'client',lambda *_:SimpleNamespace(responses=SimpleNamespace(create=lambda **_:response)))
 with pytest.raises(ValueError,match='validated items were saved'):translation.translate_batch(org,wanted)
 assert translation.cache(org,wanted)=={translation.digest('Pool'):'حمام سباحة'}
 with connect() as c,c.cursor() as q:
  q.execute('SELECT status,cost_usd FROM offplan_translation_batches WHERE organization_id=%s',(org,));assert q.fetchone()==('reviewed_partial',Decimal('.000014'))
  q.execute('SELECT spent_and_reserved_usd FROM offplan_translation_budgets WHERE organization_id=%s',(org,));assert q.fetchone()[0]==Decimal('.000014')

def test_completed_numeric_template_reuses_receipt_without_second_charge(catalogue,monkeypatch):
 from types import SimpleNamespace
 import json,core,openai_company_agents
 org,other,connect=catalogue
 with connect() as c,c.cursor() as q:q.execute('INSERT INTO offplan_translation_budgets(organization_id,approved_usd) VALUES(%s,.1)',(org,))
 calls=[]
 response=SimpleNamespace(status='completed',id='fixture-numbered-project',output_text=json.dumps({'items':{'t0':'داماك لاغون فيوز ⟦N0⟧'}}),usage=SimpleNamespace(input_tokens=10,output_tokens=10))
 def create(**kwargs):calls.append(kwargs);return response
 monkeypatch.setattr(core,'get_tenant',lambda:org)
 monkeypatch.setattr(openai_company_agents,'client',lambda *_:SimpleNamespace(responses=SimpleNamespace(create=create)))
 first='Damac Lagoon Views 11';second='Damac Lagoon Views 12'
 first_key,second_key=translation.digest(first),translation.digest(second)
 assert translation.translate_batch(org,{first_key:first})[0]=={first_key:'داماك لاغون فيوز 11'}
 assert translation.translate_batch(org,{second_key:second})==({second_key:'داماك لاغون فيوز 12'},0.0)
 assert len(calls)==1 and translation.cache(other,[first_key,second_key])=={}
 assert translation.cache(org,[first_key,second_key])=={first_key:'داماك لاغون فيوز 11',second_key:'داماك لاغون فيوز 12'}
 with connect() as c,c.cursor() as q:
  q.execute('SELECT status,original,cost_usd FROM offplan_translation_batches WHERE organization_id=%s',(org,))
  assert q.fetchall()==[('completed',{first_key:first},Decimal('.000014'))]
  q.execute('SELECT spent_and_reserved_usd FROM offplan_translation_budgets WHERE organization_id=%s',(org,))
  assert q.fetchone()[0]==Decimal('.000014')


def test_repeated_drawing_labels_are_cached_without_any_provider_request(catalogue,monkeypatch):
 org,other,connect=catalogue
 source=' '.join(['balcony below']*18);key=translation.digest(source)
 monkeypatch.setattr(translation,'translate_batch',lambda *_:pytest.fail('Exact drawing labels caused a provider request'))
 translated,cost=translation.translate_texts(org,{key:source})
 assert translated[key]==' '.join(['شرفة سفلية']*18) and cost==0
 assert translation.translate_texts(org,{key:source})==(translated,0)
 assert translation.cache(other,[key])=={}
 with connect() as c,c.cursor() as q:
  q.execute('SELECT count(*) FROM offplan_translation_batches');assert q.fetchone()[0]==0


def test_json_escaped_nul_holds_only_bad_item_without_rolling_back_paid_batch(catalogue,monkeypatch):
 from types import SimpleNamespace
 import json,core,openai_company_agents
 org,_,connect=catalogue
 with connect() as c,c.cursor() as q:q.execute('INSERT INTO offplan_translation_budgets(organization_id,approved_usd) VALUES(%s,.1)',(org,))
 source='shaped by the comfort of resort living and the';key=translation.digest(source)
 wanted={key:source,translation.digest('Pool'):'Pool'}
 aliases=translation.prepare_batch(wanted)[2]
 values={alias:'تشكّلها راحة العيش في المنتجعات و\x00الهواء' if k==key else 'مسبح' for alias,k in aliases.items()}
 response=SimpleNamespace(status='completed',id='fixture-nul',output_text=json.dumps({'items':values}),usage=SimpleNamespace(input_tokens=10,output_tokens=10))
 calls=[]
 def create(**kwargs):calls.append(kwargs);return response
 monkeypatch.setattr(core,'get_tenant',lambda:org)
 monkeypatch.setattr(openai_company_agents,'client',lambda *_:SimpleNamespace(responses=SimpleNamespace(create=create)))
 with pytest.raises(ValueError,match='validated items were saved'):translation.translate_batch(org,wanted)
 assert translation.cache(org,wanted)=={translation.digest('Pool'):'مسبح'}
 with connect() as c,c.cursor() as q:
  q.execute('SELECT status,error,cost_usd,output FROM offplan_translation_batches WHERE organization_id=%s',(org,));row=q.fetchone()
  assert row[0]=='reviewed_partial' and 'invalid control characters' in json.loads(row[1])[key]
  assert row[2]==Decimal('.000014') and row[3]==response.output_text
  q.execute('SELECT spent_and_reserved_usd FROM offplan_translation_budgets WHERE organization_id=%s',(org,));assert q.fetchone()[0]==Decimal('.000014')
 with pytest.raises(RuntimeError,match='recorded attempt'):translation.translate_batch(org,wanted)
 assert len(calls)==1

def test_completed_provider_repetition_is_held_with_usage_and_valid_items_preserved(catalogue,monkeypatch):
 from types import SimpleNamespace
 import json,core,openai_company_agents
 org,_,connect=catalogue
 with connect() as c,c.cursor() as q:q.execute('INSERT INTO offplan_translation_budgets(organization_id,approved_usd) VALUES(%s,.1)',(org,))
 source=' '.join(['balcony below']*14)+' ELECTRICAL';key=translation.digest(source)
 wanted={key:source,translation.digest('Pool'):'Pool'}
 aliases=translation.prepare_batch(wanted)[2]
 values={alias:' '.join(['شرفة سفلية']*44)+' كهرباء' if k==key else 'مسبح' for alias,k in aliases.items()}
 response=SimpleNamespace(status='completed',id='fixture-repeat',output_text=json.dumps({'items':values}),usage=SimpleNamespace(input_tokens=10,output_tokens=10))
 monkeypatch.setattr(core,'get_tenant',lambda:org)
 monkeypatch.setattr(openai_company_agents,'client',lambda *_:SimpleNamespace(responses=SimpleNamespace(create=lambda **_:response)))
 with pytest.raises(ValueError,match='validated items were saved'):translation.translate_batch(org,wanted)
 assert translation.cache(org,wanted)=={translation.digest('Pool'):'مسبح'}
 with connect() as c,c.cursor() as q:
  q.execute('SELECT status,error,cost_usd,output FROM offplan_translation_batches WHERE organization_id=%s',(org,));row=q.fetchone()
  assert row[0]=='reviewed_partial' and 'repeated text' in json.loads(row[1])[key]
  assert row[2]==Decimal('.000014') and row[3]==response.output_text

def test_saved_images_record_source_and_compressed_hashes_and_share_identical_storage(catalogue,monkeypatch,tmp_path):
 import hashlib,io
 from types import SimpleNamespace
 from PIL import Image
 org,other,connect=catalogue
 original=io.BytesIO();Image.new('RGB',(320,240),(30,80,170)).save(original,'PNG',compress_level=0);body=original.getvalue()
 class Response:
  status_code=200
  headers={'content-length':str(len(body)),'etag':'fixture-etag'}
  def __enter__(self):return self
  def __exit__(self,*args):return False
  def iter_content(self,*args):yield body
 monkeypatch.setattr(assets.requests,'get',lambda *args,**kwargs:Response())
 monkeypatch.setenv('FILE_STORAGE_PATH',str(tmp_path))
 # This small compression fixture is independent of the host's free disk.
 # The production reserve remains unchanged and has a separate refusal test.
 monkeypatch.setattr(assets.shutil,'disk_usage',lambda _:SimpleNamespace(free=assets.MIN_FREE+1024**2))
 urls=['https://reelly-backend.s3.amazonaws.com/a.png','https://reelly-backend.s3.amazonaws.com/b.png']
 with connect() as c,c.cursor() as q:assets.queue(q,org,urls)
 for url in urls:assets.download(org,assets.asset_key(url),url)
 with connect() as c,c.cursor() as q:
  q.execute('SELECT bytes,source_bytes,source_sha256,content_sha256,image_optimized FROM offplan_catalog_assets WHERE organization_id=%s',(org,));rows=q.fetchall()
 assert len(rows)==2 and all(row[0]<row[1] and row[2]==hashlib.sha256(body).hexdigest() and row[2]!=row[3] and row[4] for row in rows)
 a,b=(assets.path(org,assets.asset_key(url)) for url in urls)
 assert a.stat().st_ino==b.stat().st_ino and a.read_bytes()==b.read_bytes()
