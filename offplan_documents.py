"""Extract original PDF text in a bounded process and keep its Arabic counterpart."""
import json,pathlib,subprocess,sys,logging
from psycopg2.extras import RealDictCursor
from company_workflow_store import connection
from offplan_assets import path
from offplan_translation import digest,translatable,translate_texts

def translate_document(org,key):
 with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as q:
  q.execute("SELECT content_sha256,original_text,arabic_text,text_status FROM offplan_catalog_assets WHERE organization_id=%s AND asset_key=%s AND mime='application/pdf' AND status='ready'",(org,key));row=q.fetchone()
 if not row:raise ValueError('Local PDF is unavailable')
 if row['text_status']=='translated':return {'asset':key,'cost_usd':0,'cached':True}
 original=row['original_text']
 if original is None:
  worker=pathlib.Path(__file__).with_name('tools')/'extract_offplan_pdf.py'
  try:
   run=subprocess.run([sys.executable,str(worker),str(path(org,key))],capture_output=True,text=True,encoding='utf-8',timeout=120,check=True)
   extracted=json.loads(run.stdout);original=extracted['text']
  except (subprocess.SubprocessError,ValueError):
   logging.getLogger(__name__).warning('Catalogue PDF text extraction requires review: %s',key)
   with connection() as conn,conn.cursor() as q:q.execute("UPDATE offplan_catalog_assets SET text_status='extraction_review' WHERE organization_id=%s AND asset_key=%s AND content_sha256=%s",(org,key,row['content_sha256']))
   return {'asset':key,'cost_usd':0,'needs_review':True}
  state='needs_ocr' if extracted['pages_without_text'] else 'extracted'
  with connection() as conn,conn.cursor() as q:q.execute("UPDATE offplan_catalog_assets SET original_text=%s,text_status=%s WHERE organization_id=%s AND asset_key=%s AND content_sha256=%s",(original,state,org,key,row['content_sha256']))
  if state=='needs_ocr':return {'asset':key,'cost_usd':0,'needs_ocr':True,'pages_without_text':extracted['pages_without_text']}
 elif row['text_status']=='needs_ocr':return {'asset':key,'cost_usd':0,'needs_ocr':True}
 if translatable(original):
  translated,cost=translate_texts(org,{digest(original):original});arabic=translated[digest(original)]
 else:arabic,cost=original,0
 with connection() as conn,conn.cursor() as q:q.execute("UPDATE offplan_catalog_assets SET arabic_text=%s,text_status='translated' WHERE organization_id=%s AND asset_key=%s AND content_sha256=%s",(arabic,org,key,row['content_sha256']))
 return {'asset':key,'cost_usd':cost,'characters':len(original)}
