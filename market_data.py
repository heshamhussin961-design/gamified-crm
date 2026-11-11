"""Source-preserving public market observations; never company revenue or live availability."""
import csv
import hashlib
import io
import json
import re
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from psycopg2.extras import Json, RealDictCursor, execute_values
from company_workflow_store import connection

SOURCES = {
    'dari': {'name': 'DARI / ADREC', 'emirate': 'Abu Dhabi', 'url': 'https://www.dari.ae/adrec/MarketDetails.html'},
    'dxbinteract': {'name': 'DXBinteract', 'emirate': 'Dubai', 'url': 'https://dxbinteract.com/'},
}
DARI_COLUMNS = ['Asset Class', 'Property Type', 'Sale Application Date', 'Property Sold Area (SQM)',
    'Land Plot Ground Area (SQM)', 'Property Layout', 'District', 'Community', 'Project Name',
    'Property Sale Price (AED)', 'Property Sold Share', 'Rate (AED per SQM)', 'Sale Application Type', 'Sale Sequence']
MAX_ROWS = 200000


def number(value):
    if value is None or str(value).strip() in ('', '-', '—'): return None
    try: result = Decimal(str(value).strip().replace(',', ''))
    except InvalidOperation as exc: raise ValueError('Invalid numeric value') from exc
    if not result.is_finite() or result < 0 or result > Decimal('1e16'): raise ValueError('Invalid numeric range')
    return result


def text(value):
    value = str(value or '').strip()
    if len(value) > 1000: raise ValueError('Field is too long')
    return value


def parse_dari(content):
    """Exact official CSV format. Duplicate-looking sales remain distinct source rows."""
    if len(content) > 45 * 1024 * 1024: raise ValueError('File exceeds 45 MB')
    reader = csv.DictReader(io.StringIO(content.decode('utf-8-sig')))
    if reader.fieldnames != DARI_COLUMNS: raise ValueError('Unrecognized DARI export columns')
    rows = []
    for row in reader:
        if len(rows) >= MAX_ROWS or None in row or any(v is None for v in row.values()): raise ValueError('Invalid CSV row')
        day = date.fromisoformat(row['Sale Application Date'])
        share = number(row['Property Sold Share'])
        if share is not None and share > 1: raise ValueError('Invalid ownership share')
        rows.append(dict(sale_date=day.isoformat(), project=text(row['Project Name']), district=text(row['District']),
            community=text(row['Community']), asset_class=text(row['Asset Class']).lower(), property_type=text(row['Property Type']).lower(),
            layout=text(row['Property Layout']).lower(), sale_type=text(row['Sale Application Type']).lower(), sequence=text(row['Sale Sequence']).lower(),
            price_aed=number(row['Property Sale Price (AED)']), area_sqm=number(row['Property Sold Area (SQM)']),
            plot_sqm=number(row['Land Plot Ground Area (SQM)']), rate_sqm=number(row['Rate (AED per SQM)']), share=share, original=row))
    if not rows: raise ValueError('Empty export')
    return rows


def parse_dxb(snapshot):
    """Visible table only, no hidden session values. Retain source sqft and rounded values."""
    rows = []
    for cells in snapshot.get('rows', []):
        if len(cells) != 5: raise ValueError('Unexpected DXBinteract table format')
        location, pricing, specs, when, _history = cells
        lines = [s.strip() for s in location.splitlines() if s.strip()]
        if len(lines) < 2: raise ValueError('Missing project or status')
        project, _, district = lines[0].rpartition(', ')
        if not project: project, district = lines[0], ''
        detail = lines[1].split(', Floor')[0].removesuffix('No.').strip()
        kind = re.fullmatch(r'(Ready|Off-plan|Offplan) (.+)', detail, re.I)
        price = re.search(r'AED\s*([\d,]+(?:\.\d+)?)', pricing)
        sqft = re.search(r'([\d,]+(?:\.\d+)?)\s*sqft', specs)
        rate = re.search(r'AED\s*([\d,]+(?:\.\d+)?)\s*/sqft', pricing)
        day = re.search(r'(\d{1,2},\s*[A-Za-z]{3}\s+\d{4})', when)
        beds = re.search(r'(\d+\s*Beds?|Studio)', specs, re.I)
        # Land rows omit construction status. Preserve that absence instead of
        # discarding a valid sale or inventing a ready/off-plan classification.
        unclassified_plot = detail.lower() == 'plot'
        if not price or not day or (not kind and not unclassified_plot): raise ValueError('Incomplete DXBinteract sale')
        area = number(sqft[1]) * Decimal('0.09290304') if sqft else None
        rows.append(dict(sale_date=datetime.strptime(day[1], '%d, %b %Y').date().isoformat(), project=text(project), district=text(district),
            community='', asset_class='', property_type=kind[2].lower() if kind else 'plot', layout=beds[1].lower() if beds else '',
            sale_type=('off-plan' if kind[1].lower() in ('offplan','off-plan') else 'ready') if kind else '', sequence='',
            price_aed=number(price[1]), area_sqm=area, plot_sqm=None, rate_sqm=number(rate[1])/Decimal('0.09290304') if rate else None,
            share=None, original={'visible_cells': cells, 'seller_category': 'developer' if 'Developer' in when else 'individual' if 'Individual' in when else None,
                'source_area_unit': 'sqft', 'area_note': 'Displayed rounded source area; * denotes source estimate. Seller category does not establish primary/resale sequence.'}))
    if not rows or len(rows) > MAX_ROWS: raise ValueError('Invalid visible sales count')
    return rows


def import_snapshot(org, source, rows, *, captured_at, digest, source_total=None, coverage='visible_sample', summary=None):
    """Single transaction; immutable snapshots; no guessed transaction IDs or silent row loss."""
    org = str(uuid.UUID(str(org)))
    if source not in SOURCES or coverage not in ('full_export', 'visible_sample'): raise ValueError('Invalid source or coverage')
    stamp = datetime.fromisoformat(captured_at.replace('Z', '+00:00'))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc): raise ValueError('Invalid capture timestamp')
    if not re.fullmatch('[0-9a-f]{64}', digest): raise ValueError('Missing content checksum')
    if not rows or len(rows) > MAX_ROWS: raise ValueError('Invalid row count')
    if source == 'dxbinteract':
        days={r['sale_date'] for r in rows}
        if len(days)!=1: raise ValueError('Dubai captures must cover a single sale date')
        day=next(iter(days));summary={**(summary or {}),'date_from':day,'date_to':day}
    if source_total is not None and (source_total < len(rows) or (coverage == 'full_export' and source_total != len(rows))): raise ValueError('Source count does not match export')
    if coverage == 'full_export' and source_total is None: raise ValueError('Full export requires verified source count')
    identity = str(uuid.uuid4())
    cols = ['sale_date','project','district','community','asset_class','property_type','layout','sale_type','sequence','price_aed','area_sqm','plot_sqm','rate_sqm','share']
    with connection() as conn, conn.cursor() as q:
        q.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', ('market:'+org+':'+source,))
        q.execute('SELECT id FROM market_snapshots WHERE organization_id=%s AND source=%s AND content_sha256=%s', (org,source,digest))
        existing = q.fetchone()
        if existing: return {'snapshot_id':str(existing[0]),'created':False,'rows':len(rows)}
        q.execute('INSERT INTO market_snapshots(id,organization_id,source,captured_at,source_url,content_sha256,record_count,source_total,coverage,summary) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
            (identity,org,source,stamp,SOURCES[source]['url'],digest,len(rows),source_total,coverage,Json(summary or {})))
        values = [(org,identity,i,SOURCES[source]['emirate'],*[r.get(c) for c in cols],Json(r['original'])) for i,r in enumerate(rows,1)]
        execute_values(q,'INSERT INTO market_sales(organization_id,snapshot_id,row_no,emirate,'+','.join(cols)+',original) VALUES %s', values, page_size=2000)
    return {'snapshot_id':identity,'created':True,'rows':len(rows)}


LATEST = 'SELECT DISTINCT ON (source) * FROM market_snapshots WHERE organization_id=%s ORDER BY source,captured_at DESC,imported_at DESC,id'
ACTIVE = "SELECT id FROM (SELECT id,row_number() OVER (PARTITION BY source,CASE WHEN source='dxbinteract' THEN summary->>'date_from' ELSE '' END ORDER BY captured_at DESC,imported_at DESC,id) AS rank FROM market_snapshots WHERE organization_id=%s) chosen WHERE rank=1"


def status(org):
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        q.execute(LATEST, (str(uuid.UUID(str(org))),))
        snapshots = {r['source']:dict(r) for r in q.fetchall()}
        q.execute('SELECT m.source,count(*) AS total FROM market_sales s JOIN market_snapshots m ON m.id=s.snapshot_id AND m.organization_id=s.organization_id WHERE s.organization_id=%s AND s.snapshot_id IN ('+ACTIVE+') GROUP BY m.source',(str(org),str(org)))
        totals={r['source']:r['total'] for r in q.fetchall()}
    return {'sources':[dict(key=k,**v,snapshot=snapshots.get(k),stored_rows=totals.get(k,0)) for k,v in SOURCES.items()]}


def filters(org, args):
    """Bound parameters only; dates are transaction dates, never import times."""
    org = str(uuid.UUID(str(org)))
    clauses = ['s.organization_id=%s','s.snapshot_id IN ('+ACTIVE+')']
    params = [org,org]
    for field in ('emirate','project','district','property_type','sale_type','sequence'):
        value = text(args.get(field))
        if value: clauses.append('s.'+field+'=%s'); params.append(value)
    source = args.get('source','')
    if source:
        if source not in SOURCES: raise ValueError('Invalid source')
        clauses.append('m.source=%s'); params.append(source)
    query = text(args.get('q'))
    if query:
        query = query.replace('\\','\\\\').replace('%',r'\%').replace('_',r'\_')
        clauses.append('(s.project ILIKE %s OR s.district ILIKE %s OR s.community ILIKE %s)');params.extend(['%'+query+'%']*3)
    dates = {}
    for name,op in [('date_from','>='),('date_to','<=')]:
        if args.get(name):
            dates[name] = date.fromisoformat(str(args[name]));clauses.append('s.sale_date'+op+'%s');params.append(dates[name])
    if len(dates)==2 and dates['date_from']>dates['date_to']: raise ValueError('Invalid date range')
    prices = {}
    for name,op in [('min_price','>='),('max_price','<=')]:
        if args.get(name) not in (None,''):
            value = number(args[name])
            if value is None: raise ValueError('Invalid price')
            prices[name]=value;clauses.append('s.price_aed'+op+'%s');params.append(value)
    if len(prices)==2 and prices['min_price']>prices['max_price']: raise ValueError('Invalid price range')
    return ' AND '.join(clauses),params


def search(org, args):
    where,params = filters(org,args)
    limit = min(100,max(1,int(args.get('limit',25))))
    offset = max(0,int(args.get('offset',0)))
    direction = args.get('sort','desc')
    if direction not in ('asc','desc'): raise ValueError('Invalid sort')
    base = ' FROM market_sales s JOIN market_snapshots m ON m.id=s.snapshot_id AND m.organization_id=s.organization_id WHERE '+where
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        q.execute('SELECT count(*) total,count(price_aed) priced_count,sum(price_aed) value_aed,avg(price_aed) average_aed,min(sale_date) date_from,max(sale_date) date_to,count(DISTINCT NULLIF(project,\'\')) projects'+base,params)
        totals = dict(q.fetchone())
        q.execute('SELECT s.*,m.source,m.captured_at,m.source_url,m.coverage'+base+' ORDER BY s.sale_date '+direction+',m.source,s.row_no LIMIT %s OFFSET %s',params+[limit,offset])
        rows = [dict(r) for r in q.fetchall()]
        q.execute("SELECT to_char(sale_date,'YYYY-MM') AS month,count(*) volume,sum(price_aed) value_aed"+base+" GROUP BY 1 ORDER BY 1 DESC LIMIT 36",params)
        trend = [dict(r) for r in q.fetchall()][::-1]
    return {'rows':rows,'totals':totals,'trend':trend,'offset':offset,'limit':limit,'has_more':offset+len(rows)<totals['total'],
        'warning':'Saved source observations only. Full export covers its source filter, not all real estate. Partial Dubai samples are not whole-market statistics. No transaction IDs in source exports; distinct-looking duplicates are retained.'}


def choices(org):
    where,params = filters(org,{})
    result = {}
    with connection() as conn, conn.cursor() as q:
        for field in ('emirate','project','district','property_type','sale_type','sequence'):
            q.execute('SELECT DISTINCT s.'+field+' FROM market_sales s JOIN market_snapshots m ON m.id=s.snapshot_id AND m.organization_id=s.organization_id WHERE '+where+' AND s.'+field+"<>'' ORDER BY 1 LIMIT 5000",params)
            result[field] = [r[0] for r in q.fetchall()]
    return result


def checksum(content):
    return hashlib.sha256(content).hexdigest()


def json_safe(value):
    return json.loads(json.dumps(value,default=lambda v:v.isoformat() if isinstance(v,(date,datetime)) else str(v),ensure_ascii=False))
