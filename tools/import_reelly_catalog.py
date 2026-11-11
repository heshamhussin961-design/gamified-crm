"""Import verified Chrome snapshots without copying any browser credentials."""
import argparse,json,pathlib,sys,uuid
from datetime import datetime,timezone
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from offplan_catalog import import_project,overview
from company_workflow_store import connection
from psycopg2.extras import Json

def main():
 p=argparse.ArgumentParser();p.add_argument('--directory',required=True);p.add_argument('--organization',required=True);p.add_argument('--run-id',required=True);p.add_argument('--executor',choices=('desktop','server'),default='desktop');args=p.parse_args()
 org=str(uuid.UUID(args.organization));run=str(uuid.UUID(args.run_id));root=pathlib.Path(args.directory)
 index=json.loads((root/'index.json').read_text(encoding='utf8'));status=json.loads((root/'status.json').read_text(encoding='utf8'))
 if index.get('next') or len(index.get('results',[]))!=index.get('count'):raise ValueError('Incomplete source manifest')
 allowed={int(r['id']) for r in index['results'] if r.get('has_project_access') is True}
 result={'source_count':index['count'],'accessible_count':len(allowed),'imported':0,'added':0,'updated':0,'incomplete':[],'outside_uae':[],'country_unverified':[],'failed':[],'schedule':'Every 24 hours using the '+args.executor+' browser','source_stopped':status.get('stopped')}
 collected=set()
 for path in sorted((root/'projects').glob('*.json')):
  row=json.loads(path.read_text(encoding='utf8'))
  if row.get('id') not in allowed:continue
  collected.add(row['id'])
  if not row.get('complete'):result['incomplete'].append(row.get('id'))
  geo=((row.get('sections',{}).get('points-of-interest') or {}).get('data') or {}).get('location') or {}
  if not geo.get('country'):result['country_unverified'].append(row.get('id'));continue
  if geo.get('country')!='AE':result['outside_uae'].append(row.get('id'));continue
  try:
   saved=import_project(org,row);result['imported']+=1;result['added' if saved['created'] else 'updated']+=1
  except Exception as ex:
   failure={'id':row.get('id'),'type':type(ex).__name__};result['failed'].append(failure)
   print(json.dumps({'import_failed':failure}),flush=True)
 result['catalogue']=overview(org)
 result['catalogue'].pop('sync',None)
 result['collected']=len(collected);result['missing']=sorted(allowed-collected)
 complete=(not status.get('running') and not status.get('stopped') and not result['failed'] and not result['country_unverified'] and not result['incomplete'] and not result['missing'])
 result['complete']=complete
 with connection() as conn,conn.cursor() as q:
  q.execute('''INSERT INTO offplan_sync_runs(id,organization_id,source,started_at,status,summary) VALUES(%s,%s,%s,%s,%s,%s)
   ON CONFLICT(id) DO UPDATE SET status=excluded.status,summary=excluded.summary,updated_at=now() WHERE offplan_sync_runs.organization_id=excluded.organization_id''',
   (run,org,'reelly_chrome',status.get('started') or datetime.now(timezone.utc).isoformat(),'complete' if complete else 'partial',Json(result,dumps=lambda x:json.dumps(x,default=str))))
 print(json.dumps(result,ensure_ascii=False,default=str))
 if result['failed']:raise SystemExit(1)
if __name__=='__main__':main()
