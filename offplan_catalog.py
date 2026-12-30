"""Tenant-scoped, provenance-preserving off-plan catalogue, read-only for agents."""
import hashlib,json,re,uuid,logging
from decimal import Decimal,InvalidOperation
from datetime import date as CalendarDate
from urllib.parse import urlparse
from psycopg2.extras import Json,RealDictCursor
from company_workflow_store import connection

REGIONS={'Dubai Emirate':'Dubai','Abu Dhabi Emirate':'Abu Dhabi','Sharjah Emirate':'Sharjah',
 'Ajman Emirate':'Ajman','Ras al-Khaimah':'Ras Al Khaimah','Ras Al Khaimah Emirate':'Ras Al Khaimah',
 'Umm al-Quwain':'Umm Al Quwain','Umm Al Quwain Emirate':'Umm Al Quwain','Fujairah Emirate':'Fujairah'}
REGION_ALIASES={k.replace('-',' ').casefold():v for k,v in REGIONS.items()}|{v.casefold():v for v in REGIONS.values()}
SUMMARY='id,name,name_ar,developer,developer_ar,location,location_ar,city,city_ar,price_from,price_to,status,handover_date,total_units,sold_units,images,lat,lng,source,source_id,source_url,source_synced_at,source_updated_at,source_handover,source_sale_status,source_region,translation_status'
SUMMARY+=',source_complete,source_construction_start,source_construction_status'
SOURCE_SECTIONS={'project','media','points-of-interest','payment_plan','units','units/statistics','buildings/statistics','parkings','partnership-terms','sales-contacts','broker-contacts','developer-news','onboarding-video','marketing-block'}

def recoverable_source_gap(row):
 required={'project','media','points-of-interest'};parts=row.get('sections') or {};errors=row.get('errors') or []
 missing={e.get('section') for e in errors}
 return bool(errors and missing<=SOURCE_SECTIONS-required and set(parts)|missing==SOURCE_SECTIONS
  and all((parts.get(k) or {}).get('status')==200 for k in required)
  and all(re.fullmatch(r'Project source failed: 5\d\d',str(e.get('error'))) for e in errors))

def safe_url(value):
 if not isinstance(value,str):return None
 u=urlparse(value)
 return value if u.scheme=='https' and u.hostname and not u.username and not u.password else None

def section(row,key):
 value=row.get('sections',{}).get(key,{})
 return value.get('data') if value.get('status')==200 else None

def source_hash(row):
 return hashlib.sha256(json.dumps(row['sections'],sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def number(value):
 if value is None or value=='':return None
 try:
  n=Decimal(str(value));return n if n.is_finite() and n>=0 else None
 except (InvalidOperation,ValueError):
  logging.getLogger(__name__).debug('Unparseable catalogue numeric field')
  return None


def source_date(value):
 """Only actual calendar dates; never substitute source import/update dates."""
 text=str(value or '')[:10]
 if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',text):return None
 try:return CalendarDate.fromisoformat(text).isoformat()
 except ValueError:
  logging.getLogger(__name__).debug('Invalid source construction date retained only in the original payload')
  return None


def iso_dates(row):
 for field in ('source_construction_start','handover_date'):
  if isinstance(row.get(field),CalendarDate):row[field]=row[field].isoformat()
 return row

def normalize(row):
 p=section(row,'project') or {};geo=(section(row,'points-of-interest') or {}).get('location') or {}
 if (not row.get('complete') or row.get('errors')) and not recoverable_source_gap(row):raise ValueError('Project sections are incomplete')
 for part in row.get('sections',{}).values():
  data=part.get('data')
  if isinstance(data,dict) and isinstance(data.get('results'),list):
   items=data['results']
   if data.get('next') or (data.get('count') is not None and len(items)!=data['count']):raise ValueError('Source pagination is incomplete')
   if items and all(isinstance(v,dict) and v.get('id') is not None for v in items) and len({str(v['id']) for v in items})!=len(items):raise ValueError('Source pagination contains duplicate identities')
 if not p.get('id') or int(p['id'])!=int(row.get('id',0)) or not p.get('name'):raise ValueError('Project identity missing')
 if geo.get('country')!='AE':raise ValueError('Project is not verified as UAE')
 media=section(row,'media') or {}; images=[]
 for image in [p.get('cover_image')]+[i.get('image') for i in media.get('images',[])]:
  url=safe_url((image or {}).get('url'))
  if url and url not in images:images.append(url)
 region=str(geo.get('region') or '').strip();region=REGION_ALIASES.get(region.replace('-',' ').casefold(),region)
 end=str(p.get('construction_end_date') or '')
 date=source_date(end)
 stats=(section(row,'buildings/statistics') or {}).get('all_buildings_stats') or {}
 sale=p.get('sale_status')
 status='sold_out' if sale=='sold_out' else 'handed_over' if p.get('status')=='completed' else 'active' if p.get('status')=='under_construction' else 'upcoming'
 files=media.get('files') or []
 brochure=next((safe_url(f.get('file') if isinstance(f.get('file'),str) else (f.get('file') or {}).get('url') or f.get('url')) for f in files if 'brochure' in str(f.get('file_type') or f.get('name') or f.get('type') or '').lower()),None)
 return dict(name=p['name'],developer=(p.get('developer') or {}).get('name'),location=geo.get('district') or p.get('district'),
   city=region or None,handover_date=date,source_handover=end or None,source_construction_start=source_date(p.get('construction_start_date')),source_construction_status=p.get('status'),total_units=stats.get('total_units'),sold_units=stats.get('sold_units'),
   price_from=number(p.get('min_price')),price_to=None,status=status,description=p.get('overview') or p.get('short_description'),
   images=Json(images),brochure_url=brochure,payment_plan=Json(section(row,'payment_plan') or {}),amenities=Json(p.get('amenities') or []),
   lat=p.get('latitude'),lng=p.get('longitude'),source='reelly_chrome',source_id=str(p['id']),source_url='https://find.reelly.io/projects/'+str(p['id']),
   source_synced_at=row['completed_at'],source_updated_at=p.get('modified'),source_country='AE',source_region=region or None,source_sale_status=sale,source_complete=bool(row.get('complete') and not row.get('errors')))

def import_project(org,row):
 values=normalize(row); digest=source_hash(row)
 with connection() as conn,conn.cursor() as q:
  q.execute('SELECT pg_advisory_xact_lock(hashtext(%s))',(str(org)+'reelly'+values['source_id'],))
  developer=(section(row,'project') or {}).get('developer') or {}
  if developer.get('id') and developer.get('name'):
   source_id='reelly:'+str(developer['id'])
   q.execute('SELECT pg_advisory_xact_lock(hashtext(%s))',(str(org)+source_id,))
   q.execute('SELECT id,catalog_source_id FROM developers WHERE organization_id=%s AND (catalog_source_id=%s OR name=%s) ORDER BY catalog_source_id NULLS LAST LIMIT 1',(org,source_id,developer['name']));existing=q.fetchone()
   if existing and existing[1] not in (None,source_id):raise ValueError('Developer source identity conflicts with existing record')
   if existing:
    q.execute('UPDATE developers SET catalog_source_id=%s,name_ar=CASE WHEN catalog_source_data=%s THEN name_ar END,catalog_source_ar=CASE WHEN catalog_source_data=%s THEN catalog_source_ar END,catalog_source_data=%s,catalog_synced_at=%s WHERE organization_id=%s AND id=%s AND (catalog_synced_at IS NULL OR catalog_synced_at<=%s)',(source_id,Json(developer),Json(developer),Json(developer),row['completed_at'],org,existing[0],row['completed_at']))
   else:
    logo=developer.get('logo') or {};logo=safe_url(logo.get('url')) if isinstance(logo,dict) else safe_url(logo)
    q.execute('INSERT INTO developers(id,organization_id,name,logo_url,description,catalog_source_id,catalog_source_data,catalog_synced_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',(str(uuid.uuid4()),org,developer['name'],logo,developer.get('description'),source_id,Json(developer),row['completed_at']))
  q.execute('SELECT id FROM offplan_projects WHERE organization_id=%s AND source=%s AND source_id=%s',(org,'reelly_chrome',values['source_id']))
  old=q.fetchone();pid=old[0] if old else str(uuid.uuid4())
  if old:
   q.execute('UPDATE offplan_projects SET '+','.join(k+'=%s' for k in values)+',updated_at=now() WHERE id=%s AND organization_id=%s',list(values.values())+[pid,org])
  else:
   q.execute('INSERT INTO offplan_projects(id,organization_id,'+','.join(values)+') VALUES('+','.join(['%s']*(len(values)+2))+')',[pid,org]+list(values.values()))
  q.execute('''INSERT INTO offplan_source_data(project_id,organization_id,original,source_hash,captured_at)
   VALUES(%s,%s,%s,%s,%s) ON CONFLICT(project_id) DO UPDATE SET original=excluded.original,
   source_hash=excluded.source_hash,captured_at=excluded.captured_at WHERE offplan_source_data.organization_id=excluded.organization_id''',
   (pid,org,Json(row),digest,row['completed_at']))
  q.execute("UPDATE offplan_projects p SET translation_status=CASE WHEN d.translation_source_hash=d.source_hash THEN 'translated' ELSE 'pending' END,name_ar=CASE WHEN d.translation_source_hash=d.source_hash THEN p.name_ar END,description_ar=CASE WHEN d.translation_source_hash=d.source_hash THEN p.description_ar END,developer_ar=CASE WHEN d.translation_source_hash=d.source_hash THEN p.developer_ar END,location_ar=CASE WHEN d.translation_source_hash=d.source_hash THEN p.location_ar END,city_ar=CASE WHEN d.translation_source_hash=d.source_hash THEN p.city_ar END FROM offplan_source_data d WHERE p.id=d.project_id AND p.id=%s AND p.organization_id=%s",(pid,org))
  from offplan_assets import queue
  queue(q,org,row)
 return {'id':str(pid),'created':not bool(old),'source_id':values['source_id']}

def overview(org):
 with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as q:
  q.execute('SELECT count(*) total,count(DISTINCT developer) developers,min(source_synced_at) oldest_sync,max(source_synced_at) latest_sync,count(*) FILTER(WHERE translation_status=\'translated\') translated FROM offplan_projects WHERE organization_id=%s AND source=%s',(org,'reelly_chrome'))
  result=dict(q.fetchone())
  q.execute('SELECT count(*) FROM offplan_projects WHERE organization_id=%s',(org,));result['all_projects']=q.fetchone()['count']
  q.execute('SELECT count(*) FROM developers WHERE organization_id=%s',(org,));result['all_developers']=q.fetchone()['count']
  q.execute("SELECT count(*) FROM offplan_projects WHERE organization_id=%s AND source='reelly_chrome' AND source_complete=false",(org,));result['incomplete_source_projects']=q.fetchone()['count']
  q.execute('SELECT coalesce(source_region,\'غير محددة بالمصدر\') name,count(*) count FROM offplan_projects WHERE organization_id=%s AND source=%s GROUP BY source_region ORDER BY count(*) DESC',(org,'reelly_chrome'));result['regions']=[dict(r) for r in q.fetchall()]
  q.execute('SELECT status,started_at,updated_at,summary FROM offplan_sync_runs WHERE organization_id=%s ORDER BY started_at DESC LIMIT 1',(org,));run=q.fetchone();result['sync']=dict(run) if run else None
  q.execute("SELECT count(*) total,count(*) FILTER(WHERE status='ready') saved,coalesce(sum(bytes),0) bytes,coalesce(sum(source_bytes),0) source_bytes,count(*) FILTER(WHERE image_optimized) compressed_images,count(*) FILTER(WHERE pdf_optimized) compressed_brochures,count(*) FILTER(WHERE status='failed') failed FROM offplan_catalog_assets WHERE organization_id=%s",(org,));result['assets']=dict(q.fetchone())
  q.execute('SELECT approved_usd,spent_and_reserved_usd FROM offplan_translation_budgets WHERE organization_id=%s',(org,));budget=q.fetchone();result['translation_budget']=dict(budget) if budget else {'approved_usd':0,'spent_and_reserved_usd':0}
  q.execute("SELECT count(*) total,count(*) FILTER(WHERE text_status='translated') translated,count(*) FILTER(WHERE text_status IN ('needs_ocr','extraction_review')) needs_review FROM offplan_catalog_assets WHERE organization_id=%s AND mime='application/pdf'",(org,));result['documents']=dict(q.fetchone())
  for name,column in (('sale_statuses','source_sale_status'),('construction_statuses','source_construction_status')):
   q.execute('SELECT '+column+' status,count(*) count FROM offplan_projects WHERE organization_id=%s GROUP BY '+column+' ORDER BY count(*) DESC',(org,));result[name]=[dict(r) for r in q.fetchall()]
 return result

def search(org,query='',region='',developer='',max_price=None,offset=0,limit=20,developer_id='',sale_status='',construction_status='',date_field='construction_start',date_from='',date_to='',sort_order='desc'):
 offset=max(0,min(100000,int(offset)));limit=max(1,min(50,int(limit)))
 columns={'construction_start':'source_construction_start','handover':'handover_date'}
 if date_field not in columns or sort_order not in ('asc','desc'):raise ValueError('Invalid project date sorting')
 date_column=columns[date_field]
 for value in (date_from,date_to):
  if value and (len(value)!=10 or source_date(value)!=value):raise ValueError('Invalid date boundary')
 if date_from and date_to and date_from>date_to:raise ValueError('Date range is reversed')
 where=['organization_id=%s'];params=[org]
 if query:
  where.append("(concat_ws(' ',name,name_ar,developer,developer_ar,location,location_ar,city,city_ar,description_ar) ILIKE %s)");params.append('%'+str(query).strip()[:150]+'%')
 if region:where.append('source_region=%s');params.append(region)
 if developer:where.append("concat_ws(' ',developer,developer_ar) ILIKE %s");params.append('%'+str(developer)[:100]+'%')
 if developer_id:
  where.append('developer=(SELECT name FROM developers WHERE organization_id=%s AND id::text=%s)');params.extend([org,str(developer_id)])
 if max_price is not None:where.append('price_from<=%s');params.append(number(max_price) or Decimal(0))
 for column,value in (('source_sale_status',sale_status),('source_construction_status',construction_status)):
  if value=='__missing__':where.append(column+' IS NULL')
  elif value:where.append(column+'=%s');params.append(str(value)[:80])
 if date_from:where.append(date_column+'>=%s');params.append(date_from)
 if date_to:where.append(date_column+'<=%s');params.append(date_to)
 clause=' AND '.join(where)
 with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as q:
  q.execute('SELECT count(*) count,count(*) FILTER(WHERE '+date_column+' IS NULL) missing_date_count FROM offplan_projects WHERE '+clause,params);counts=q.fetchone();count=counts['count']
  q.execute('SELECT '+SUMMARY+' FROM offplan_projects WHERE '+clause+' ORDER BY '+date_column+' '+sort_order+' NULLS LAST,name,id LIMIT %s OFFSET %s',params+[limit,offset]);rows=[iso_dates(dict(r)) for r in q.fetchall()]
 return {'projects':rows,'total':count,'offset':offset,'has_more':offset+len(rows)<count,'date_field':date_field,'sort_order':sort_order,'missing_date_count':counts['missing_date_count'],'currency':'AED','area_unit':'sqft','coverage':'Source snapshot, not a reservation or guaranteed live availability'}

def details(org,project_id):
 with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as q:
  q.execute('SELECT p.*,d.original,d.arabic,d.arabic_labels,d.source_hash,d.translation_source_hash,d.translation_updated_at,(SELECT dev.id FROM developers dev WHERE dev.organization_id=p.organization_id AND dev.name=p.developer ORDER BY dev.catalog_source_id NULLS LAST LIMIT 1) developer_id FROM offplan_projects p LEFT JOIN offplan_source_data d ON d.project_id=p.id AND d.organization_id=p.organization_id WHERE p.organization_id=%s AND (p.id::text=%s OR (p.source=%s AND p.source_id=%s))',(org,str(project_id),'reelly_chrome',str(project_id)))
  row=q.fetchone()
  if not row:return None
  result=iso_dates(dict(row))
  original=result.get('original') or {}
  api=original.get('reelly_clients_v2') or {}
  if api:
   # Present fresh official fields without changing the historical browser snapshot in storage.
   card=api['detail'];sections=dict(original.get('sections') or {})
   current={'project':card}
   for target,field in (('payment_plan','payment_plans'),('parkings','parkings')):
    if field in card:current[target]=card[field]
   if 'location' in card:current['points-of-interest']={'location':card['location'],'points':card.get('project_map_points')}
   for key,value in current.items():sections[key]={'status':200,'data':value,'captured_at':api['captured_at'],'source':'reelly_clients_v2'}
   result['original']={**{k:v for k,v in original.items() if k!='reelly_clients_v2'},'sections':sections}
   if isinstance(result.get('arabic'),dict):result['arabic']={k:v for k,v in result['arabic'].items() if k not in current}
  return result

def map_projects(org):
 """All coordinates in a small payload, without truncating at the REST page limit."""
 with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as q:
  q.execute("SELECT id,name,name_ar,developer,developer_ar,lat,lng,total_units,source,price_from,source_sale_status,source_construction_status,handover_date,source_handover,images->>0 cover_image FROM offplan_projects WHERE organization_id=%s ORDER BY name,id",(org,))
  rows=[iso_dates(dict(r)) for r in q.fetchall()]
 valid=[r for r in rows if r['lat'] is not None and r['lng'] is not None and -90<=r['lat']<=90 and -180<=r['lng']<=180]
 return {'projects':valid,'total':len(rows),'mapped':len(valid),'missing_coordinates':len(rows)-len(valid)}

def developer_choices(org):
 with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as q:
  q.execute('SELECT d.id,d.name,d.name_ar,count(p.id) project_count FROM developers d LEFT JOIN offplan_projects p ON p.organization_id=d.organization_id AND p.developer=d.name WHERE d.organization_id=%s GROUP BY d.id,d.name,d.name_ar ORDER BY d.name,d.id',(org,))
  return {'developers':[dict(r) for r in q.fetchall()]}
