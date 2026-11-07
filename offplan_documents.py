"""Extract original PDF text in a bounded process and keep its Arabic counterpart."""
import json,pathlib,subprocess,sys,logging
from psycopg2.extras import RealDictCursor
from psycopg2.extras import Json
from company_workflow_store import connection
from offplan_assets import path
from offplan_translation import digest,translatable,translate_texts

def translate_document(org,key,ocr=False):
 with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as q:
  q.execute("SELECT content_sha256,original_text,arabic_text,text_status FROM offplan_catalog_assets WHERE organization_id=%s AND asset_key=%s AND mime='application/pdf' AND status='ready'",(org,key));row=q.fetchone()
 if not row:raise ValueError('Local PDF is unavailable')
 if row['text_status']=='translated':return {'asset':key,'cost_usd':0,'cached':True}
 original=row['original_text']
 if original is None or (ocr and row['text_status'] in ('needs_ocr','extraction_review')):
  worker=pathlib.Path(__file__).with_name('tools')/'extract_offplan_pdf.py'
  try:
   command=[sys.executable,str(worker),str(path(org,key))]
   if ocr:command+=['--ocr','--ocr-cache',str(path(org,key).parent/'ocr'/row['content_sha256'])]
   run=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',timeout=900 if ocr else 120,check=True)
   extracted=json.loads(run.stdout);original=extracted['text']
  except (subprocess.SubprocessError,ValueError):
   logging.getLogger(__name__).warning('Catalogue PDF text extraction requires review: %s',key)
   with connection() as conn,conn.cursor() as q:q.execute("UPDATE offplan_catalog_assets SET text_status='extraction_review' WHERE organization_id=%s AND asset_key=%s AND content_sha256=%s",(org,key,row['content_sha256']))
   return {'asset':key,'cost_usd':0,'needs_review':True}
  state='needs_ocr' if extracted['pages_without_text'] else ('extraction_review' if extracted.get('low_confidence_pages') or extracted.get('numeric_conflict_pages') else 'extracted')
  details={k:v for k,v in extracted.items() if k!='text'}
  with connection() as conn,conn.cursor() as q:q.execute("UPDATE offplan_catalog_assets SET original_text=%s,text_status=%s,text_details=%s WHERE organization_id=%s AND asset_key=%s AND content_sha256=%s",(original,state,Json(details),org,key,row['content_sha256']))
  if state=='needs_ocr':return {'asset':key,'cost_usd':0,'needs_ocr':True,'pages_without_text':extracted['pages_without_text']}
  if state=='extraction_review':return {'asset':key,'cost_usd':0,'needs_review':True,'pages':extracted.get('low_confidence_pages')}
 elif row['text_status'] in ('needs_ocr','extraction_review'):return {'asset':key,'cost_usd':0,'needs_review':True,'needs_ocr':row['text_status']=='needs_ocr'}
 if translatable(original):
  translated,cost=translate_texts(org,{digest(original):original});arabic=translated[digest(original)]
 else:arabic,cost=original,0
 with connection() as conn,conn.cursor() as q:q.execute("UPDATE offplan_catalog_assets SET arabic_text=%s,text_status='translated' WHERE organization_id=%s AND asset_key=%s AND content_sha256=%s",(arabic,org,key,row['content_sha256']))
 return {'asset':key,'cost_usd':cost,'characters':len(original)}
