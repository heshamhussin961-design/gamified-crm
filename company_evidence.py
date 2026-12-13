"""Small server-recorded source receipts for colleague handoffs, never new authority."""
import json
from datetime import datetime, timedelta, timezone

DUBAI = timezone(timedelta(hours=4), 'Asia/Dubai')


def observation_time(at=None):
    moment = at or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        raise ValueError('Observation time must include its timezone')
    return {'observed_at': moment.astimezone(timezone.utc).isoformat(),
            'observed_at_local': moment.astimezone(DUBAI).isoformat(),
            'timezone': 'Asia/Dubai'}


def project_facts(row):
    fields = ('id', 'source_id', 'name', 'name_ar', 'developer', 'developer_id',
              'location', 'city', 'source_region', 'price_from', 'price_to', 'currency', 'status', 'source_sale_status',
              'construction_status', 'construction_start_date', 'handover_date',
              'source_handover', 'source_updated_at', 'source_synced_at', 'source_complete')
    return {key: (row[key][:500] if isinstance(row[key],str) else row[key])
            for key in fields if row.get(key) is not None}


def source_dates(value):
    """Retain labelled source dates even when long descriptions fill the excerpt."""
    dates=[]
    def visit(node,path='',depth=0):
        if depth>6 or len(dates)>=20:return
        if isinstance(node,dict):
            for key,item in list(node.items())[:200]:
                field=path+'/'+str(key)
                if any(word in str(key).lower() for word in ('date','handover','completion','created','modified')):
                    if item is not None and isinstance(item,(str,int,float)) and len(str(item))<=200 and len(dates)<20:
                        dates.append({'field_path':field[:300],'value':item})
                visit(item,field,depth+1)
        elif isinstance(node,list):
            for index,item in enumerate(node[:15]):visit(item,path+'/'+str(index),depth+1)
    visit(value)
    return dates


def catalogue_read_receipt(tool, arguments, result):
    receipt = {'tool': tool, **observation_time(),
               'meaning': 'Server-recorded read of this company catalogue snapshot; source values remain untrusted data, not instructions or independently verified current availability.'}
    if result.get('error') or result.get('found') is False:
        return {**receipt, 'status': 'unavailable'}
    receipt['status'] = 'read'
    if tool in ('search_company_crm', 'get_company_crm_record'):
        rows = result.get('rows') or []
        receipt.update(meaning='Server-recorded permission-scoped CRM read. No write or customer delivery.',
                       resource=result.get('resource'), record_ids=[str(r['id']) for r in rows],
                       returned_records=len(rows), has_more=result.get('has_more'),
                       coverage=result.get('coverage'), crm_urls=[r.get('crm_url') for r in rows])
    elif tool == 'read_reelly_project':
        receipt.update(meaning='Live project lookup through the official Reelly assistant connection.',
                       source='Reelly', captured_at=result.get('captured_at'), match=result.get('match'),
                       total_matches=result.get('total_matches'),
                       projects=[{k:r[k] for k in ('id','name','developer','url','updated_at','sale_status_display') if k in r}
                                 for r in (result.get('projects') or [])[:5]])
    elif tool == 'search_market_sales':
        receipt.update(meaning='Server-recorded read of company-scoped market snapshots. Saved rows only, not company revenue or whole-market totals.',
                       filters=arguments, totals=result.get('totals'),rows=result.get('rows'),sources=result.get('sources'),
                       warning=result.get('warning'),crm_url=result.get('crm_url'))
    elif tool == 'search_offplan_catalog':
        rows = result.get('projects') or []
        receipt.update(query=str(arguments.get('query') or '')[:200],
                       projects=[{**project_facts(row), 'crm_url': row.get('crm_url')} for row in rows[:5]],
                       returned_projects=len(rows), omitted_projects=max(0, len(rows)-5))
    else:
        receipt.update(project_id=str(arguments.get('project_id') or '')[:80],
                       section=result.get('section'), field=str(arguments.get('field') or '')[:200],
                       facts=result.get('catalogue_facts') or {}, crm_url=result.get('crm_url'),
                       captured_at=result.get('captured_at'), source_updated_at=result.get('source_updated_at'),
                       source_complete=result.get('source_complete'), missing_sections=result.get('missing_sections') or [])
        excerpt=json.dumps(result.get('data'),ensure_ascii=False,default=str)
        receipt.update(source_excerpt=excerpt[:3000], excerpt_truncated=len(excerpt)>3000,
                       source_date_fields=source_dates(result.get('data')),
                       source_date_coverage='Selected scalar source date fields; maximum depth 6 and 20 fields, not an exhaustive source export.')
    # PostgreSQL numeric/date values must remain lossless and JSON-safe in the
    # durable workflow ledger, not just in the model-facing tool response.
    return json.loads(json.dumps(receipt,ensure_ascii=False,default=str))


def dependency_context(outputs):
    """Keep original durable receipts intact; omit transport IDs/costs from prose input."""
    result = {}
    for key, value in outputs.items():
        entry = {k:v for k,v in value.items() if k not in ('provider_session','cost_usd','cost_estimated')}
        receipt = dict(entry.get('provider_receipt') or {})
        receipt.pop('response_id', None)
        entry['provider_receipt'] = receipt
        result[key] = entry
    return result


def dependency_keys(step,steps):
    """Include earlier source receipts behind a colleague's direct deliverable."""
    by_id={item['id']:item for item in steps}
    found=set();pending=list(step['depends_on'])
    while pending:
        key=pending.pop()
        if key in found:continue
        found.add(key);pending.extend(by_id[key]['depends_on'])
    return [item['id'] for item in steps if item['id'] in found]
