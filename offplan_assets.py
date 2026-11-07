"""Private local copies of original Reelly media; no browser credentials needed."""
import hashlib,hmac,os,re,time,shutil,logging
from pathlib import Path
from urllib.parse import urlparse,unquote
import requests
from psycopg2.extras import RealDictCursor
from company_workflow_store import connection

HOSTS={'reelly-backend.s3.amazonaws.com'}
MAX_BYTES=512*1024*1024
MIN_FREE=8*1024**3

def download_url(value):
 u=urlparse(value)
 if u.scheme!='https' or u.username or u.password:return None
 if u.hostname in HOSTS:return value
 if u.hostname=='drive.google.com':
  match=re.fullmatch(r'/file/d/([A-Za-z0-9_-]+)/view',u.path)
  if match:return 'https://drive.usercontent.google.com/download?id='+match[1]+'&export=download'
 return None

def source_urls(value):
 found=set()
 def walk(v):
  if isinstance(v,dict):
   for item in v.values():walk(item)
  elif isinstance(v,list):
   for item in v:walk(item)
  elif isinstance(v,str):
   if download_url(v):found.add(v)
 walk(value);return sorted(found)

def asset_key(url):return hashlib.sha256(url.encode()).hexdigest()

def queue(cur,org,row):
 media=(row.get('sections',{}).get('media',{}).get('data') or {}) if isinstance(row,dict) else {}
 brochures={f.get('file') or f.get('url') for f in (media.get('files') or [])+(media.get('links') or []) if f.get('file_type')=='brochure' and isinstance(f.get('file') or f.get('url'),str)}
 for url in source_urls(row):
  cur.execute('INSERT INTO offplan_catalog_assets(organization_id,asset_key,source_url,compress_pdf) VALUES(%s,%s,%s,%s) ON CONFLICT(organization_id,asset_key) DO UPDATE SET compress_pdf=offplan_catalog_assets.compress_pdf OR excluded.compress_pdf',(org,asset_key(url),url,url in brochures))

def path(org,key):
 import uuid
 org=str(uuid.UUID(str(org)))
 if not re.fullmatch('[0-9a-f]{64}',key):raise ValueError('Invalid asset identifier')
 return Path(os.getenv('FILE_STORAGE_PATH','/app/uploads'))/'offplan-catalog'/org/key

def secret():
 value=os.getenv('FILE_SIGN_KEY') or os.getenv('PERSONA_FILE_SECRET')
 if not value:raise RuntimeError('Private catalogue file signing is not configured')
 return value.encode()

def signature(org,key,expires):return hmac.new(secret(),f'offplan:{org}:{key}:{expires}'.encode(),hashlib.sha256).hexdigest()

def signed_url(org,key):
 expires=int(time.time())+24*3600
 return f'/api/offplan/catalog-assets/{org}/{key}?expires={expires}&signature={signature(org,key,expires)}'

def verify_signature(org,key,expires,sig):
 try:
  stamp=int(expires)
  return int(time.time())<=stamp<=int(time.time())+25*3600 and hmac.compare_digest(signature(org,key,stamp),str(sig))
 except (ValueError,TypeError):
  logging.getLogger(__name__).debug('Invalid catalogue asset signature format')
  return False

def replace_urls(org,value):
 urls=source_urls(value)
 if not urls:return value,{'total':0,'local':0,'pending':0}
 with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as q:
  q.execute("SELECT asset_key,source_url,status FROM offplan_catalog_assets WHERE organization_id=%s AND source_url=ANY(%s)",(org,urls));assets=[dict(r) for r in q.fetchall()]
 ready={a['source_url']:signed_url(org,a['asset_key']) for a in assets if a['status']=='ready'}
 def walk(v):
  if isinstance(v,dict):return {k:walk(x) for k,x in v.items()}
  if isinstance(v,list):return [walk(x) for x in v]
  return ready.get(v,v) if isinstance(v,str) else v
 return walk(value),{'total':len(urls),'local':len(ready),'pending':len(urls)-len(ready),'failed':sum(a['status']=='failed' for a in assets)}

def mime_type(head):
 if head.startswith(b'\xff\xd8\xff'):return 'image/jpeg'
 if head.startswith(b'\x89PNG\r\n\x1a\n'):return 'image/png'
 if head.startswith((b'GIF87a',b'GIF89a')):return 'image/gif'
 if head.startswith(b'RIFF') and head[8:12]==b'WEBP':return 'image/webp'
 if head.startswith(b'%PDF'):return 'application/pdf'
 if head[4:8]==b'ftyp':return 'video/mp4'
 if head.startswith(b'PK\x03\x04'):return 'application/zip'
 return 'application/octet-stream'

def file_manifest(org,source,arabic=None):
 urls=source_urls(source)
 if not urls:return []
 media=source.get('sections',{}).get('media',{}).get('data') or {}
 names={f.get('file') or f.get('url'):{'name':f.get('name'),'category':f.get('file_type')} for f in (media.get('files') or [])+(media.get('links') or []) if isinstance(f.get('file') or f.get('url'),str)}
 ar_media=(arabic or {}).get('media') or {}
 ar_names={f.get('file') or f.get('url'):f.get('name') for f in (ar_media.get('files') or [])+(ar_media.get('links') or []) if isinstance(f.get('file') or f.get('url'),str)}
 with connection() as conn,conn.cursor(cursor_factory=RealDictCursor) as q:
  q.execute('SELECT asset_key,source_url,status,mime,bytes,text_status,text_details FROM offplan_catalog_assets WHERE organization_id=%s AND source_url=ANY(%s) ORDER BY asset_key',(org,urls));rows=[dict(r) for r in q.fetchall()]
 for row in rows:
  row.update(names.get(row['source_url'],{}))
  row['name_ar']=ar_names.get(row['source_url'])
  row['name']=row.get('name') or unquote(urlparse(row['source_url']).path.rsplit('/',1)[-1]) or 'ملف المشروع'
  row['is_image']=str(row.get('mime') or '').startswith('image/') or bool(re.search(r'\.(?:png|jpe?g|webp|gif)$',urlparse(row['source_url']).path,re.I))
  row['view_url']=signed_url(org,row['asset_key']) if row['status']=='ready' else row['source_url']
  row['download_url']=signed_url(org,row['asset_key'])+'&download=1'
  if row['text_status']=='translated':row['arabic_url']=signed_url(org,row['asset_key'])+'&format=arabic'
 return rows

def stream_source_download(source_url):
 """A user-initiated attachment download while its local archive copy is pending."""
 from flask import Response
 target=download_url(source_url)
 if not target:raise ValueError('Unsupported media host')
 response=requests.get(target,stream=True,timeout=(10,60),allow_redirects=False)
 try:
  if response.status_code!=200:raise RuntimeError('source_http_'+str(response.status_code))
  expected=int(response.headers.get('content-length') or 0)
  if expected>MAX_BYTES:raise ValueError('Document exceeds download limit')
  chunks=response.iter_content(256*1024);first=next(chunks,b'')
  kind=mime_type(first[:32])
  if not first or (kind=='application/octet-stream' and b'<html' in first[:200].lower()):raise ValueError('Source did not return a document')
  if urlparse(source_url).hostname=='drive.google.com' and kind!='application/pdf':raise ValueError('Public Drive file is unavailable')
 except Exception:
  response.close();raise
 def body():
  size=len(first)
  try:
   yield first
   for chunk in chunks:
    size+=len(chunk)
    if size>MAX_BYTES:raise ValueError('Download exceeded limit')
    yield chunk
  finally:response.close()
 result=Response(body(),content_type=kind)
 result.call_on_close(response.close)
 name=Path(unquote(urlparse(source_url).path)).name
 if kind=='application/pdf' and not name.lower().endswith('.pdf'):name='project-document.pdf'
 # Headers remain ASCII; downloaded filenames cannot inject headers or paths.
 name=re.sub(r'[^A-Za-z0-9._-]','_',name)[:120] or 'project-file'
 result.headers['Content-Disposition']='attachment; filename="'+name+'"'
 if expected:result.headers['Content-Length']=str(expected)
 return result

def download(org,key,url,etag=None):
 target=download_url(url)
 if not target:raise ValueError('Unsupported media host')
 if key!=asset_key(url):raise ValueError('Asset source identity mismatch')
 dest=path(org,key);dest.parent.mkdir(parents=True,exist_ok=True)
 if shutil.disk_usage(dest.parent).free<MIN_FREE:raise RuntimeError('catalogue_storage_low')
 temp=dest.with_suffix('.part');size=0;digest=hashlib.sha256();head=b''
 try:
  headers={'User-Agent':'AL-SAEB authorized catalogue archive'}
  if etag and dest.is_file():headers['If-None-Match']=etag
  with requests.get(target,stream=True,timeout=(10,60),allow_redirects=False,headers=headers) as r:
   if r.status_code==304 and dest.is_file():
    with connection() as conn,conn.cursor() as q:q.execute("UPDATE offplan_catalog_assets SET checked_at=now(),error=NULL WHERE organization_id=%s AND asset_key=%s",(org,key))
    return 0
   if r.status_code!=200:raise RuntimeError('source_http_'+str(r.status_code))
   expected=int(r.headers.get('content-length')or 0)
   if expected>MAX_BYTES:raise RuntimeError('catalogue_asset_too_large')
   if shutil.disk_usage(dest.parent).free<MIN_FREE+expected:raise RuntimeError('catalogue_storage_low')
   with temp.open('wb') as out:
    for chunk in r.iter_content(1024*1024):
     if not chunk:continue
     size+=len(chunk)
     if size>MAX_BYTES or shutil.disk_usage(dest.parent).free<MIN_FREE:raise RuntimeError('catalogue_storage_low_or_size_limit')
     if len(head)<32:head=(head+chunk)[:32]
     digest.update(chunk);out.write(chunk)
   if not size or (expected and size!=expected):raise RuntimeError('incomplete_media_download')
   kind=mime_type(head)
   if urlparse(url).hostname=='drive.google.com' and kind!='application/pdf':raise RuntimeError('public_drive_document_unavailable')
   if kind=='application/octet-stream' and b'<html' in head.lower():raise RuntimeError('source_returned_html')
   original_size=size;original_hash=digest.hexdigest()
   from offplan_image_storage import compress_image,compress_brochure
   kind,optimized=compress_image(temp,kind)
   pdf_optimized=False
   if kind=='application/pdf':
    with connection() as conn,conn.cursor() as q:
     q.execute('SELECT compress_pdf FROM offplan_catalog_assets WHERE organization_id=%s AND asset_key=%s',(org,key));setting=q.fetchone()
    if setting and setting[0]:pdf_optimized=compress_brochure(temp)
   if optimized or pdf_optimized:
    size=temp.stat().st_size
    with temp.open('rb') as image_file:digest=hashlib.file_digest(image_file,'sha256')
   # Identical documents/images share storage while retaining a separate durable path.
   with connection() as conn,conn.cursor() as q:
    q.execute("SELECT asset_key FROM offplan_catalog_assets WHERE organization_id=%s AND status='ready' AND content_sha256=%s AND asset_key<>%s LIMIT 1",(org,digest.hexdigest(),key));same=q.fetchone()
   linked=temp.with_suffix('.link-part')
   try:
    if same and path(org,same[0]).is_file():
     os.link(path(org,same[0]),linked);temp.unlink();linked.replace(temp)
   finally:
    if linked.exists():linked.unlink()
   etag=r.headers.get('etag');temp.replace(dest)
   with connection() as conn,conn.cursor() as q:
    q.execute("UPDATE offplan_catalog_assets SET status='ready',mime=%s,bytes=%s,source_bytes=%s,source_sha256=%s,image_optimized=%s,pdf_optimized=%s,original_text=CASE WHEN content_sha256=%s THEN original_text END,arabic_text=CASE WHEN content_sha256=%s THEN arabic_text END,text_status=CASE WHEN content_sha256=%s THEN text_status END,text_details=CASE WHEN content_sha256=%s THEN text_details ELSE '{}'::jsonb END,content_sha256=%s,etag=%s,error=NULL,saved_at=now(),checked_at=now() WHERE organization_id=%s AND asset_key=%s",(kind,size,original_size,original_hash,optimized,pdf_optimized,digest.hexdigest(),digest.hexdigest(),digest.hexdigest(),digest.hexdigest(),digest.hexdigest(),etag,org,key))
   return size
 finally:
  if temp.exists():temp.unlink()
