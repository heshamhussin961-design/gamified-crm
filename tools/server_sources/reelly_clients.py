"""Daily UAE catalogue from a company-provisioned Reelly Clients API key."""
import hashlib
import json
import os
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import requests
from psycopg2.extras import Json, execute_values

from company_workflow_store import connection
from offplan_catalog import REGION_ALIASES, number, source_date

ORG = '00000000-0000-0000-0000-000000000001'
BASE = 'https://api-reelly.up.railway.app/api/v2/clients/projects'
PROVIDER = 'reelly_clients_v2'
# The source column is the existing identity namespace, including old bookmarked projects.
IDENTITY = 'reelly_chrome'
RESERVE = 8 * 1024**3
PAGE = 50


class Incomplete(RuntimeError):
    pass


def disk_guard(size=0):
    if shutil.disk_usage(tempfile.gettempdir()).free < RESERVE + max(300*1024**2, size*12):
        raise Incomplete('storage_low')


def fetch(session, path, params):
    with session.get(path, params=params, stream=True, allow_redirects=False, timeout=(5, 40)) as r:
        if r.status_code != 200:
            reason = 'reelly_clients_access' if r.status_code in (401,403,429) else 'reelly_clients_source_error'
            raise Incomplete(reason)
        data = bytearray()
        for part in r.iter_content(65536):
            data.extend(part)
            if len(data)>32*1024**2:
                raise Incomplete('reelly_clients_response_too_large')
        return json.loads(data)


def catalogue(session):
    offset, expected = 0, None
    while True:
        q = {'country':'United Arab Emirates','preferred_currency':'AED','limit':PAGE,'offset':offset}
        page = fetch(session,BASE,q)
        total = page.get('count')
        rows = page.get('results')
        if (type(total) is not int or not 0 < total <= 100000 or
                (expected is not None and total!=expected) or not isinstance(rows,list) or not 0<len(rows)<=PAGE):
            raise Incomplete('reelly_clients_coverage_mismatch')
        expected=total
        yield total, rows
        offset += len(rows)
        if 'next' not in page:
            raise Incomplete('reelly_clients_coverage_mismatch')
        if page['next'] is None:
            if offset != expected:
                raise Incomplete('reelly_clients_coverage_mismatch')
            return
        # Never forward the key to a URL supplied in a response. Retain our fixed host and filters.
        next_url=urlsplit(page['next'])
        if (offset>=expected or next_url.scheme!='https' or next_url.netloc not in (urlsplit(BASE).netloc,'api.reelly.io')
                or next_url.path.rstrip('/')!=urlsplit(BASE).path
                or parse_qs(next_url.query).get('offset')!=[str(offset)]):
            raise Incomplete('reelly_clients_coverage_mismatch')


def revision(row):
    stamp=row.get('updated_at')
    if not stamp:
        return None
    parsed=datetime.fromisoformat(stamp.replace('Z','+00:00'))
    if parsed.tzinfo is None:
        raise Incomplete('reelly_clients_invalid_card')
    return parsed.astimezone(timezone.utc).isoformat()


def stage(session, directory, known, previous_count):
    seen={}
    expected=0
    for expected,rows in catalogue(session):
        if expected<=49 and previous_count>49:
            raise Incomplete('reelly_clients_trial_scope')
        for row in rows:
            pid=row.get('id')
            if type(pid) is not int or pid<=0 or pid in seen or not row.get('name'):
                raise Incomplete('reelly_clients_coverage_mismatch')
            country=(row.get('location') or {}).get('country')
            if isinstance(country,str) and not country.isdigit() and country not in ('United Arab Emirates','AE'):
                raise Incomplete('reelly_clients_market_mismatch')
            stamp=revision(row)
            seen[pid]=stamp
            if stamp and known.get(str(pid))==stamp:
                continue
            disk_guard()
            detail=fetch(session,BASE+'/'+str(pid),{'preferred_currency':'AED'})
            if type(detail.get('id')) is not int or detail['id']!=pid or not detail.get('name'):
                raise Incomplete('reelly_clients_invalid_card')
            if detail.get('updated_at') and stamp and revision(detail)!=stamp:
                raise Incomplete('reelly_clients_changed_during_read')
            raw=json.dumps({'listed':row,'detail':detail,'revision':stamp},ensure_ascii=False).encode()
            disk_guard(len(raw))
            (directory/str(pid)).write_bytes(raw)
    if not seen or len(seen)!=expected:
        raise Incomplete('reelly_clients_coverage_mismatch')
    return seen


def fields(listed,detail):
    card={**listed,**detail}
    loc=card.get('location') or {}
    region=loc.get('region')
    dev=card.get('developer')
    construction=card.get('construction_status')
    sale=card.get('sale_status')
    pid=str(card['id'])
    values={'name':card['name'],'developer':dev.get('name') if isinstance(dev,dict) else dev,
            'source_url':'https://app.reelly.ai/projects/'+pid,'source_country':'AE',
            'location':loc.get('district'),'source_region':region,
            'city':REGION_ALIASES.get(str(region).replace('-',' ').casefold(),region),
            'lat':loc.get('latitude'),'lng':loc.get('longitude'),
            'description':card.get('overview') or card.get('short_description'),
            'source_construction_status':construction,'source_sale_status':sale,
            'source_construction_start':source_date(card.get('construction_start_date')),
            'source_handover':card.get('completion_date'),'handover_date':source_date(card.get('completion_datetime')),
            'source_updated_at':listed.get('updated_at')}
    if sale=='sold_out':values['status']='sold_out'
    elif construction in ('completed','under_construction'):values['status']='handed_over' if construction=='completed' else 'active'
    if card.get('price_currency')=='AED':
        for column,key in (('price_from','min_price'),('price_to','max_price')):
            if key in card: values[column]=number(card[key]) or None
    # Only provider-owned fields are refreshed; preserve staff/offer links and old media.
    return {k:v for k,v in values.items() if v is not None or k in ('price_from','price_to')}


def record_run(cur,org,rid,started,status,summary):
    cur.execute("""INSERT INTO offplan_sync_runs(id,organization_id,source,started_at,status,summary)
        VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET status=excluded.status,
        summary=excluded.summary,updated_at=now() WHERE offplan_sync_runs.organization_id=excluded.organization_id
        AND offplan_sync_runs.source=excluded.source AND offplan_sync_runs.status!='complete'""",
        (rid,org,PROVIDER,started,status,Json(summary)))


def commit_catalogue(org,rid,started,directory,seen):
    disk_guard(sum(f.stat().st_size for f in directory.iterdir()))
    saved_at=datetime.now(timezone.utc).isoformat()
    counts={'added':0,'updated':0,'unchanged':0}
    with connection() as conn,conn.cursor() as cur:
        for pid in sorted(seen):
            f=directory/str(pid)
            if not f.exists():
                counts['unchanged']+=1
                continue
            blob=json.loads(f.read_bytes())
            values=fields(blob['listed'],blob['detail'])
            cur.execute('SELECT pg_advisory_xact_lock(hashtext(%s))',(org+'reelly'+str(pid),))
            cur.execute("""SELECT p.id,d.original->%s->>'fingerprint' FROM offplan_projects p
                LEFT JOIN offplan_source_data d ON d.project_id=p.id AND d.organization_id=p.organization_id
                WHERE p.organization_id=%s AND p.source=%s AND p.source_id=%s FOR UPDATE OF p""",
                (PROVIDER,org,IDENTITY,str(pid)))
            old=cur.fetchone()
            digest=hashlib.sha256(json.dumps(blob,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            if old and old[1]==digest:
                counts['unchanged']+=1
                continue
            blob.update(fingerprint=digest,captured_at=saved_at)
            # Updated source columns are fixed by fields(), never names supplied by the API.
            values['source_synced_at']=saved_at
            if old:
                project=old[0]
                translatable = [k for k in ('name','developer','location','city','description') if k in values]
                assignments = [k+'_ar=CASE WHEN '+k+' IS NOT DISTINCT FROM %s THEN '+k+'_ar END' for k in translatable]
                assignments += [k+'=%s' for k in values]
                cur.execute('UPDATE offplan_projects SET '+','.join(assignments)+
                            ',updated_at=now() WHERE id=%s AND organization_id=%s',
                            (*[values[k] for k in translatable],*values.values(),project,org))
                counts['updated']+=1
            else:
                project=str(uuid.uuid4())
                cur.execute('INSERT INTO offplan_projects(id,organization_id,source,source_id,source_complete,'+
                            ','.join(values)+') VALUES(%s,%s,%s,%s,false,'+','.join(['%s']*len(values))+')',
                            (project,org,IDENTITY,str(pid),*values.values()))
                counts['added']+=1
            cur.execute("""INSERT INTO offplan_source_data(project_id,organization_id,original,source_hash,captured_at)
                VALUES(%s,%s,%s,%s,%s) ON CONFLICT(project_id) DO UPDATE SET
                original=offplan_source_data.original || excluded.original
                WHERE offplan_source_data.organization_id=excluded.organization_id""",
                (project,org,Json({PROVIDER:blob}),digest,saved_at))
        cur.execute('CREATE TEMP TABLE reelly_expected(id text PRIMARY KEY,revision text) ON COMMIT DROP')
        execute_values(cur,'INSERT INTO reelly_expected VALUES %s',[(str(i),s) for i,s in seen.items()])
        cur.execute("""SELECT count(*),count(DISTINCT p.id) FROM reelly_expected e JOIN offplan_projects p
            ON p.organization_id=%s AND p.source=%s AND p.source_id=e.id JOIN offplan_source_data d
            ON d.project_id=p.id AND d.organization_id=p.organization_id WHERE d.original ? %s
            AND (d.original->%s->>'revision') IS NOT DISTINCT FROM e.revision
            AND d.original->%s->'detail'->>'id'=e.id""",(org,IDENTITY,PROVIDER,PROVIDER,PROVIDER))
        if cur.fetchone()!=(len(seen),len(seen)):
            raise Incomplete('reelly_clients_db_verification')
        receipt={'source_count':len(seen),'collected':len(seen),'imported':len(seen),'distinct_projects':len(seen),
                 'captured_at':saved_at,'coverage':'UAE Clients API list and project cards','agent':'salma','executor':'server',**counts}
        record_run(cur,org,rid,started,'complete',receipt)
    return receipt


def run(org=ORG):
    started=datetime.now(timezone.utc)
    day=started.astimezone(ZoneInfo('Asia/Dubai')).date().isoformat()
    rid=str(uuid.uuid5(uuid.NAMESPACE_URL,f'reelly-clients-v2:{org}:{day}'))
    # Session lock spans capture and commit without keeping a transaction open during HTTP.
    with connection() as lock, lock.cursor() as q:
        q.execute('SELECT pg_try_advisory_lock(hashtext(%s))',(PROVIDER+org,))
        if not q.fetchone()[0]:raise Incomplete('reelly_clients_already_running')
        q.execute("SELECT summary FROM offplan_sync_runs WHERE id=%s AND organization_id=%s AND source=%s AND status='complete'",(rid,org,PROVIDER))
        old=q.fetchone()
        if old:return old[0]
        record_run(q,org,rid,started,'running',{'executor':'server','agent':'salma'})
        lock.commit()
        try:
            base=os.getenv('SALMA_REELLY_DIR')
            key_file=Path(base)/(org+'.full-catalog.key') if base else None
            if not key_file or not key_file.is_file() or not (key:=key_file.read_text().strip()):
                raise Incomplete('reelly_full_catalog_key_required')
            disk_guard()
            q.execute("""SELECT p.source_id,d.original->%s->>'revision' FROM offplan_projects p LEFT JOIN offplan_source_data d
                ON d.project_id=p.id AND d.organization_id=p.organization_id WHERE p.organization_id=%s AND p.source=%s""",
                (PROVIDER,org,IDENTITY))
            known=dict(q.fetchall())
            lock.commit()
            with tempfile.TemporaryDirectory(prefix='salma-reelly-') as temp,requests.Session() as session:
                session.headers.update({'X-API-Key':key,'Accept':'application/json'})
                directory=Path(temp)
                seen=stage(session,directory,known,len(known))
                return commit_catalogue(org,rid,started,directory,seen)
        except Exception as exc:
            lock.rollback()
            reason=str(exc) if isinstance(exc,Incomplete) else 'reelly_clients_sync_failed'
            record_run(q,org,rid,started,'needs_attention',{'reason':reason,'executor':'server','agent':'salma','imported':0})
            lock.commit()
            raise Incomplete(reason) from exc


if __name__=='__main__':
    try:
        print(json.dumps(run()))
    except Incomplete as error:
        print(json.dumps({'reason':str(error)}))
        raise SystemExit(1) from error

