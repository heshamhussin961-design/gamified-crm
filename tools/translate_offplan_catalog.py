"""Resume catalogue translations under the separate, cumulative owner-approved cap."""
import argparse,json,pathlib,sys,uuid
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from app import app
import core
from company_workflow_store import connection
from offplan_translation import translate_project,prewarm_catalogue

def main():
 p=argparse.ArgumentParser();p.add_argument('--organization',required=True);p.add_argument('--limit',type=int,default=20);p.add_argument('--documents',action='store_true');p.add_argument('--prewarm',action='store_true');p.add_argument('--ocr',action='store_true');args=p.parse_args()
 args.organization=str(uuid.UUID(args.organization))
 with app.app_context(),connection() as conn,conn.cursor() as q:
  q.execute("SELECT id FROM offplan_projects WHERE organization_id=%s AND source='reelly_chrome' AND translation_status IS DISTINCT FROM 'translated' ORDER BY name LIMIT %s",(args.organization,args.limit));ids=[r[0] for r in q.fetchall()]
 with connection() as conn,conn.cursor() as q:
  q.execute('SELECT pg_try_advisory_lock(hashtext(%s))',(args.organization+':offplan-translation',))
  if not q.fetchone()[0]:raise RuntimeError('Catalogue translation already running')
  try:
   if args.prewarm:
    with app.app_context():
     core.set_tenant(args.organization);print(json.dumps(prewarm_catalogue(args.organization,ids)),flush=True)
   for pid in ids:
    with app.app_context():
     core.set_tenant(args.organization);result=translate_project(args.organization,pid)
    print(json.dumps(result,ensure_ascii=False),flush=True)
   if args.documents:
    from offplan_documents import translate_document
    excluded=['translated'] if args.ocr else ['translated','needs_ocr','extraction_review']
    q.execute("SELECT asset_key FROM offplan_catalog_assets WHERE organization_id=%s AND status='ready' AND mime='application/pdf' AND NOT(coalesce(text_status,'pending')=ANY(%s)) ORDER BY asset_key LIMIT %s",(args.organization,excluded,args.limit))
    for row in q.fetchall():
     with app.app_context():
      core.set_tenant(args.organization);result=translate_document(args.organization,row[0],ocr=args.ocr)
     print(json.dumps(result,ensure_ascii=False),flush=True)
  finally:q.execute('SELECT pg_advisory_unlock(hashtext(%s))',(args.organization+':offplan-translation',))
if __name__=='__main__':main()
