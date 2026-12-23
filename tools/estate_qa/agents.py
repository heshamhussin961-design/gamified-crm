"""One-shot paid integration smoke for a disposable estate worker namespace only.

Use --prepare with no key, then --live once, then --verify (no key). Each
command requires the exact local test endpoints below. Destroy the temporary
cluster when finished. Test rows only, no production accounts or notifications.
"""
import argparse
from contextlib import closing
from decimal import Decimal
import json
import logging
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch
import uuid

import psycopg2
import requests

DSN = 'postgresql://qa_owner@127.0.0.1:5432/crm_agents_test_saeb'
REST = 'http://127.0.0.1:3051'
BUDGET = Decimal('2.00')
TASKS = {
    'yusuf': 'Draft one question asking a fictional buyer about their budget.',
    'salma': 'Compare two fictional source notes dated 1 and 3 March 2025. Which is newer?',
    'mirna': 'Draft a short headline for a fictional open day without price claims.',
    'mustafa': 'Give one reminder to keep private attachments off public channels.',
    'mahmoud': 'The synthetic test ledger has AED 900 received and AED 200 paid. Calculate the difference.',
    'layla': 'Draft a plain reminder that the sample form is unsigned.',
    'dareen': 'Suggest a text-only heading and subtitle for the sample open-day slide.',
    'noor': 'Draft one support question about a missing screen. No ticket required.',
    'hana': 'Calculate the percentage if 3 of 12 fictional leads requested a call.',
    'farah': 'Name the blocker if a fictional launch is waiting on artwork.',
    'barq': 'Summarize the ten drafts in 3 short sentences, including both calculations.',
}
REQUEST = (
    'Internal rehearsal using invented examples only. Exactly eleven text steps, one per '
    'listed specialist. No tools, files, images, customer contact or tickets. Each specialist '
    'works independently and returns one short sentence. The final coordinator depends on all '
    'ten specialist steps. Use the following assignments, matching each agent key exactly.\n'
    + json.dumps(TASKS)
)
DDL = """
CREATE TABLE organizations(id uuid PRIMARY KEY);
CREATE TABLE employees(id uuid PRIMARY KEY, organization_id uuid, role text, is_active boolean);
CREATE TABLE app_settings(organization_id uuid, key text, value jsonb NOT NULL, updated_at timestamptz,
  updated_by uuid, PRIMARY KEY(organization_id,key));
CREATE TABLE revenues(id uuid,organization_id uuid,label text,category text,amount numeric,
  currency text,status text,entry_date date);
CREATE TABLE expenses(id uuid,organization_id uuid,label text,category text,amount numeric,
  currency text,status text,expense_date date);
CREATE TABLE offplan_projects(organization_id uuid,developer text,source_synced_at timestamptz,
  translation_status text,source text,source_complete boolean,source_region text,
  source_sale_status text,source_construction_status text);
CREATE TABLE developers(organization_id uuid);
CREATE TABLE offplan_sync_runs(organization_id uuid,status text,started_at timestamptz,
  updated_at timestamptz, summary jsonb);
CREATE TABLE offplan_catalog_assets(organization_id uuid, status text, bytes bigint,source_bytes bigint,
  image_optimized boolean,pdf_optimized boolean,text_status text,mime text);
CREATE TABLE offplan_translation_budgets(organization_id uuid,approved_usd numeric,spent_and_reserved_usd numeric);
CREATE TABLE estate_office_qa(org uuid PRIMARY KEY, actor uuid, request_id uuid, started boolean DEFAULT false);
GRANT USAGE ON SCHEMA public TO qa_read;
GRANT SELECT,INSERT,UPDATE ON app_settings TO qa_read;
GRANT SELECT ON expenses,revenues TO qa_read;
"""


class Refuse(RuntimeError):
    """A failed check must not trigger another model request."""


def require(ok, reason):
    if not ok:
        raise Refuse(reason)


def check_target():
    require(os.getenv('LOCAL_PG_DSN') == DSN and os.getenv('LOCAL_POSTGREST_URL') == REST,
            'dedicated loopback fixture required')
    require(not any(os.getenv(k) for k in (
        'PGHOSTADDR', 'PGSERVICE', 'PGOPTIONS', 'OPENAI_BASE_URL', 'POSTGREST_JWT_SECRET',
        'SUPABASE_SERVICE_KEY', 'ALERT_WEBHOOK', 'WHATSAPP_TOKEN', 'PERSONA_FILE_SECRET',
        'HTTPS_PROXY', 'HTTP_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy', 'all_proxy',
    )), 'use a fresh isolated application container')


def prepare(cur):
    require(not os.getenv('OPENAI_API_KEY'), 'prepare without provider credentials')
    cur.execute("SELECT count(*) FROM pg_class WHERE relnamespace='public'::regnamespace")
    require(cur.fetchone() == (0,), 'database must be empty')
    cur.execute(DDL)
    folder = Path.cwd() / 'migrations'
    for name in ('2026_11_06_company_agent_workflows.sql', '2026_12_11_company_agent_optional_budget.sql'):
        cur.execute((folder / name).read_text(encoding='utf-8'))
    org, actor, request_id = (str(uuid.uuid4()) for _ in range(3))
    cur.execute('INSERT INTO organizations VALUES (%s)', (org,))
    cur.execute("INSERT INTO employees VALUES (%s,%s,'owner',true)", (actor, org))
    cur.execute('INSERT INTO estate_office_qa VALUES (%s,%s,%s,false)', (org, actor, request_id))
    cur.execute("INSERT INTO app_settings VALUES (%s,'estate_qa_marker',%s,now(),NULL)",
                (org, json.dumps(request_id)))
    cur.execute("INSERT INTO revenues VALUES (gen_random_uuid(),%s,'QA','sample',900,'AED','paid',current_date)", (org,))
    cur.execute("INSERT INTO expenses VALUES (gen_random_uuid(),%s,'QA','sample',200,'AED','paid',current_date)", (org,))
    cur.execute("NOTIFY pgrst, 'reload schema'")


def fixture(preparing):
    check_target()
    with closing(psycopg2.connect(DSN, connect_timeout=5)) as conn, conn, conn.cursor() as cur:
        cur.execute('SELECT current_database(),current_user,host(inet_server_addr())')
        require(cur.fetchone() == ('crm_agents_test_saeb','qa_owner','127.0.0.1'), 'wrong cluster')
        if preparing:
            prepare(cur)
        cur.execute('SELECT org,actor,request_id FROM estate_office_qa')
        rows = cur.fetchall()
        require(len(rows) == 1, 'missing fixture')
        org, actor, request_id = map(str, rows[0])
    for _ in range(30):
        schema = requests.get(REST + '/', timeout=3, allow_redirects=False)
        paths = schema.json().get('paths', {})
        if 'post' in paths.get('/app_settings', {}):
            break
        time.sleep(.2)
    markers = requests.get(REST + '/app_settings?key=eq.estate_qa_marker&select=value', timeout=5,
                           allow_redirects=False)
    require(markers.status_code == 200 and markers.json() == [{'value': request_id}],
            'PostgREST points to another database')
    return org, actor, request_id


def validate(row):
    require(row['status'] == 'succeeded' and 0 < row['cost_usd'] <= BUDGET
            and row['uncertain_reserved_usd'] == 0, 'workflow not settled')
    result = row['result']
    require(result.get('external_actions_executed') is False and result.get('summary'),
            'missing final result')
    steps = row['steps']
    require(len(steps) == 11 and {s['agent'] for s in steps} == set(TASKS), 'incomplete roster')
    ids = set()
    for step in steps:
        out = step['output']
        require(step['status'] == 'succeeded' and out and out.get('provider_state') == 'ok'
                and out['agent'] == step['agent'] and out['reply'].strip()
                and out == result['outputs'].get(step['step_key']), 'incomplete stored output')
        receipt = out['provider_receipt']
        require(not receipt['web_calls'] and not out['artifacts'], 'unexpected tools')
        ids.add(receipt['response_id'])
    require(len(ids) == 11 and all(ids), 'missing or duplicate response IDs')
    usage = [e['details']['phase'] for e in row['events'] if e['kind'] == 'usage']
    require(len(usage) == 12 and set(usage) == {'planning', *(s['step_key'] for s in steps)},
            'usage receipt mismatch')

def run_once(store, org, actor, request_id):
    import company_workflow_runner as runner
    import openai_company_agents as provider
    from company_workflows import WorkflowError

    require(os.getenv('OPENAI_API_KEY') and provider.enabled(), 'OpenAI unavailable')
    with store.connection() as conn, conn.cursor() as cur:
        cur.execute('''UPDATE estate_office_qa SET started=true WHERE request_id=%s
                       AND NOT started AND NOT EXISTS (SELECT FROM company_agent_workflows)''', (request_id,))
        require(cur.rowcount == 1, 'fixture already used, run --verify instead')
    origin = {'agent':'barq','targets':list(TASKS)}
    task, created = store.create(org, actor, request_id, REQUEST, BUDGET, {'chat_origin':origin})
    require(created, 'duplicate request')
    require(len(store.office(org, actor)) == 11, 'unconfirmed queue')
    job = store.claim()
    require(job and job['id'] == task['id'], 'claim mismatch')
    profile = provider.profile
    calls = []

    def text_only(name):
        return {**profile(name), 'code':False, 'web':False}

    def invoke(name, text, session, attachments=None):
        if len(calls) >= 12 or (calls and name in calls[1:]) or attachments:
            raise WorkflowError('Unexpected execution request')
        if not calls:
            schema = session['response_schema']['properties']['steps']
            schema.update(minItems=11, maxItems=11)
            schema['items']['properties']['deliverable']['enum'] = ['text']
        else:
            session.update(enable_catalog=False, enable_crm=False, max_output_tokens=650)
        calls.append(name)
        print('request', len(calls), name, flush=True)
        return runner.provider_call(name, text, session, attachments)

    # Only narrow capabilities in this process. Real prompts, provider, cost
    # reservations, validation, lease checks and PostgreSQL writes stay active.
    with patch.object(provider, 'profile', text_only):
        runner.run_job(job, run=invoke)


def report(store, org, actor, request_id):
    with store.connection() as conn, conn.cursor() as cur:
        cur.execute('SELECT id FROM company_agent_workflows WHERE request_id=%s', (request_id,))
        key = cur.fetchone()
    require(key, 'no workflow')
    row = store.get(org, actor, str(key[0]))
    print(json.dumps({'workflow':row['status'], 'estimated_usd':str(row['cost_usd']),
                      'steps':{s['agent']:s['status'] for s in row['steps']},
                      'uncertain_usd':str(row['uncertain_reserved_usd'])}), flush=True)
    validate(row)
    office = store.office(org, actor)
    require(len(office)==11 and all(t['status']=='succeeded' for t in office), 'office status mismatch')
    print('verified 11 saved outputs, final summary and 12 usage events', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for action in ('prepare', 'live', 'verify'):
        mode.add_argument('--'+action, action='store_true')
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    require(not Path('.env').exists(), 'do not mount a deployment .env')
    org, actor, request_id = fixture(args.prepare)
    os.environ.update(PYTHON_DOTENV_DISABLED='1', MULTI_TENANT='1', DEFAULT_ORG_ID=org,
                      COMPANY_NAME='Saeb QA', COMPANY_NAME_EN='Saeb QA',
                      PUBLIC_URL='http://127.0.0.1:3051', COMPANY_AGENTS_DAILY_USD=str(BUDGET))
    import core
    import db_client
    import company_context
    import company_workflow_store as store
    import company_workflows
    db_client.init_clients()
    require(set(company_workflows.AGENTS) == set(TASKS), 'roster changed')
    if args.prepare:
        core.set_tenant(org)
        store.worker_tick()
        require(store.worker_status()['available'], 'worker state missing')
        core.update_setting('qa_probe', lambda n: n+1, default=0)
        core.update_setting('qa_probe', lambda n: n+1, default=0)
        require(core.get_setting('qa_probe',fresh=True) == 2, 'settings writes unavailable')
        for role in TASKS:
            company_context.context_block(role,'owner')
        print('prepared all 11 contexts and verified worker state and settings writes')
        return
    if args.live:
        store.worker_tick()
        run_once(store, org, actor, request_id)
    report(store, org, actor, request_id)


if __name__ == '__main__':
    try:
        main()
    except Refuse as exc:
        sys.exit(str(exc))
    except Exception as exc:
        print('check stopped', type(exc).__name__, file=sys.stderr)
        for frame in __import__('traceback').extract_tb(exc.__traceback__)[-6:]:
            print(Path(frame.filename).name, frame.lineno, frame.name, file=sys.stderr)
        sys.exit(1)
