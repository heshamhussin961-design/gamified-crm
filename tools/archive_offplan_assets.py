"""Resume originals archive. Scoped to one Saeb organization; stops before disk pressure."""
import argparse,concurrent.futures,json,pathlib,sys,uuid
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from company_workflow_store import connection
from offplan_assets import download

def main():
 p=argparse.ArgumentParser();p.add_argument('--organization',required=True);p.add_argument('--limit',type=int,default=1000);p.add_argument('--workers',type=int,choices=range(1,13),default=3);args=p.parse_args()
 org=str(uuid.UUID(args.organization))
 # Keep a session-scoped lock throughout worker activity; a second run exits cleanly.
 with connection() as conn,conn.cursor() as q:
  q.execute('SELECT pg_try_advisory_lock(hashtext(%s))',(org+':offplan-archive',))
  if not q.fetchone()[0]:raise RuntimeError('Archive already running for this organization')
  try:archive(org,args.limit,args.workers)
  finally:q.execute('SELECT pg_advisory_unlock(hashtext(%s))',(org+':offplan-archive',))

def archive(org,limit,workers=3):
 if not 1<=workers<=12:raise ValueError('Download workers must be between 1 and 12')
 with connection() as conn,conn.cursor() as q:
  q.execute("SELECT asset_key,source_url,etag FROM offplan_catalog_assets WHERE organization_id=%s AND (status='pending' OR coalesce(checked_at,saved_at,to_timestamp(0))<now()-interval '24 hours') ORDER BY CASE WHEN status='pending' THEN 0 ELSE 1 END,asset_key LIMIT %s",(org,max(1,min(limit,100000))));rows=q.fetchall()
 result={'queued':len(rows),'saved':0,'failed':0,'bytes':0,'storage_low':False,'source_stop':False}
 def run(row):
  try:return {'bytes':download(org,*row)}
  except Exception as ex:
   error=str(ex) if isinstance(ex,(RuntimeError,ValueError)) else type(ex).__name__
   print(json.dumps({'asset':row[0],'error':error[:100]}),flush=True)
   if 'storage_low' in error:return {'storage_low':True}
   if error in ('source_http_403','source_http_429'):return {'source_stop':True,'error':error}
   with connection() as conn,conn.cursor() as q:q.execute("UPDATE offplan_catalog_assets SET status=CASE WHEN status='ready' THEN status ELSE 'failed' END,error=%s,checked_at=now() WHERE organization_id=%s AND asset_key=%s",(error[:100],org,row[0]))
   return {'error':error[:100]}
 # Network waits can overlap; image/PDF compression has a separate bounded pool.
 with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
  remaining=iter(rows)
  pending={pool.submit(run,row) for row in [next(remaining,None) for _ in range(workers)] if row is not None}
  while pending:
   done,pending=concurrent.futures.wait(pending,return_when=concurrent.futures.FIRST_COMPLETED)
   for future in done:
    item=future.result()
    if item.get('source_stop'):result['source_stop']=True
    if item.get('storage_low'):result['storage_low']=True
    elif 'error' in item:result['failed']+=1
    else:result['saved']+=1;result['bytes']+=item['bytes']
    if (result['saved']+result['failed'])%30==0:print(json.dumps(result),flush=True)
   # Drain already-started work on a warning; never admit another download.
   if not (result['storage_low'] or result['source_stop']):
    for _ in done:
     row=next(remaining,None)
     if row is not None:pending.add(pool.submit(run,row))
 print(json.dumps(result),flush=True)
 if result['storage_low'] or result['source_stop']:raise SystemExit(2)
if __name__=='__main__':main()
