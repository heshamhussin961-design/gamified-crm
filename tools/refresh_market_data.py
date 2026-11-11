"""Apply a verified daily browser capture; Salma reads the refreshed market ledger.

No browser credentials, provider calls, subscriptions or background process here.
The server browser supplies source exports and the manifest.
"""
import argparse,json,sys,uuid,shutil
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import market_data as market


def load_manifest(filename):
    path=Path(filename).resolve();manifest=json.loads(path.read_text(encoding='utf-8-sig'))
    prepared=[]
    sources=[r['source'] for r in manifest['sources']]
    if not sources or len(set(sources))!=len(sources) or not set(sources)<={'dari','dxbinteract'}:
        raise ValueError('A capture requires unique known source receipts')
    for item in manifest['sources']:
        file=(path.parent/item['file']).resolve()
        if file.parent!=path.parent or not file.is_file():raise ValueError('Source file must be alongside the manifest')
        content=file.read_bytes();digest=market.checksum(content)
        if digest!=item['sha256']:raise ValueError('Capture checksum mismatch')
        rows=market.parse_dari(content) if item['source']=='dari' else market.parse_dxb(json.loads(content))
        count=item['source_total'];coverage=item['coverage']
        if coverage not in ('full_export','visible_sample') or count<len(rows) or (coverage=='full_export' and count!=len(rows)):
            raise ValueError('Source count or coverage mismatch')
        stamp=datetime.fromisoformat(item['captured_at'].replace('Z','+00:00'))
        if stamp.tzinfo is None or stamp>datetime.now(timezone.utc):raise ValueError('Invalid capture timestamp')
        if item['source']=='dxbinteract' and len({r['sale_date'] for r in rows})!=1:raise ValueError('Dubai daily scope must be a single day')
        prepared.append((item,rows,digest))
    return prepared


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--manifest',required=True);parser.add_argument('--organization',required=True);parser.add_argument('--apply',action='store_true')
    args=parser.parse_args();org=str(uuid.UUID(args.organization));prepared=load_manifest(args.manifest)
    result={'agent':'salma','execution':'server browser','started_at':datetime.now(timezone.utc).isoformat(),'status':'preview','sources':[{'source':i['source'],'rows':len(r),'source_total':i['source_total'],'coverage':i['coverage'],'sha256':d} for i,r,d in prepared],'provider_calls':0}
    if args.apply:
        required=sum((Path(args.manifest).resolve().parent/i['file']).stat().st_size for i,_,_ in prepared)*12
        if shutil.disk_usage(Path(args.manifest).resolve().parent).free<=8*1024**3+required:
            raise RuntimeError('Insufficient space for a safe refresh; existing data retained')
        from app import app
        import core
        with app.app_context(),market.connection() as lock,lock.cursor() as q:
            q.execute('SELECT pg_try_advisory_xact_lock(hashtext(%s))',('daily-market-refresh:'+org,))
            if not q.fetchone()[0]:raise RuntimeError('A market refresh is already running')
            core.set_tenant(org);key='market_refresh_last_run:'+org
            result['status']='running';core.set_setting(key,result)
            try:
                for index,(item,rows,digest) in enumerate(prepared):
                    receipt=market.import_snapshot(org,item['source'],rows,captured_at=item['captured_at'],digest=digest,source_total=item['source_total'],coverage=item['coverage'],summary={'date_from':min(r['sale_date'] for r in rows),'date_to':max(r['sale_date'] for r in rows),'refresh_agent':'salma'})
                    result['sources'][index]['import']=receipt
                result['status']='completed'
            except Exception:
                result['status']='failed';result['finished_at']=datetime.now(timezone.utc).isoformat();core.set_setting(key,result)
                raise
            result['finished_at']=datetime.now(timezone.utc).isoformat();core.set_setting(key,result)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
