"""Read the account's ordinary project catalogue inside its own server browser.

Reuses the reviewed site reader. Never exports auth, copies desktop profiles,
subscribes to an API, or retries access/rate-limit warnings.
"""
import argparse
import json
from pathlib import Path
import re
import signal
import time

from common import SourceUnavailable, browser_lock, guard, output_folder, save, source_page, space

SECTIONS = {'project', 'media', 'points-of-interest', 'payment_plan', 'units',
            'units/statistics', 'buildings/statistics', 'parkings', 'partnership-terms',
            'sales-contacts', 'broker-contacts', 'developer-news', 'onboarding-video',
            'marketing-block'}
REQUIRED = {'project', 'media', 'points-of-interest'}
# The site's successful request is only reused for a short batch. Renew through
# the ordinary page while access is healthy, never in response to 401/403/429.
PAGE_BATCH_SECONDS = 60


def verified_capture(row):
    sections = row.get('sections') or {}
    errors = row.get('errors') or []
    mandatory = all(sections.get(k, {}).get('status') == 200 for k in REQUIRED)
    complete = row.get('complete') and not errors and set(sections) == SECTIONS and mandatory
    missing = {e.get('section') for e in errors}
    optional_gap = bool(errors and missing <= SECTIONS - REQUIRED and
                        set(sections) | missing == SECTIONS and mandatory and
                        all(re.fullmatch(r'Project source failed: 5\d\d', str(e.get('error'))) for e in errors))
    return bool(complete or optional_gap)


def retain_network_retry(root, failed):
    """Only transient fetch failures get two durable retries, never access errors."""
    file = root / 'network-retry-state.json'
    attempts = json.loads(file.read_text()) if file.exists() else {}
    rows = [json.loads((root / 'projects' / f'{int(pid)}.json').read_text()) for pid in sorted(failed)]
    if not rows or any(not row.get('errors') or
                       any(e.get('error') != 'Failed to fetch' for e in row['errors']) or
                       attempts.get(str(row['id']), 0) >= 2 for row in rows):
        return False
    history = root / 'network-error-history'; history.mkdir(exist_ok=True)
    for row in rows:
        key = str(row['id']); attempts[key] = attempts.get(key, 0) + 1
        save(history / f'{key}-{attempts[key]}.json', row)
    save(file, attempts)
    return True


def collect(browser, root, probe=False):
    page = source_page(browser, 'find.reelly.io', 'https://find.reelly.io/projects/2390')
    guard(page, 'find.reelly.io')
    if '/auth/' in page.url:
        raise SourceUnavailable('reelly_owner_login_required')
    scripts = Path(__file__).resolve().parents[1] / 'reelly_browser'
    hook = (scripts / 'saeb-reelly-native.js').read_text(encoding='utf8')
    start_script = (scripts / 'saeb-reelly-collect.js').read_text(encoding='utf8')
    folder = root / 'projects'; folder.mkdir(exist_ok=True)
    cdp = page.context.new_cdp_session(page)
    cdp.send('Page.enable')
    hook_id = cdp.send('Page.addScriptToEvaluateOnNewDocument', {'source': hook})['identifier']
    try:
        while True:
            space(root, 30 * 1024 ** 2)
            page.goto('https://find.reelly.io/projects/2390', wait_until='domcontentloaded', timeout=60000)
            try:
                page.wait_for_function('window.__saebCatalogReader?.ready() || window.__saebCatalogReader?.status().failure', timeout=45000)
            except Exception as exc:
                raise SourceUnavailable('reelly_owner_login_or_source_unavailable') from exc
            if page.evaluate('window.__saebCatalogReader.status().failure'):
                raise SourceUnavailable('reelly_native_client_unavailable')
            if probe:
                index = page.evaluate("async()=> (await window.__saebCatalogReader.read('/api/internal/projects/markers?limit=all')).data")
                ids = [r['id'] for r in index['results']]
                if index.get('next') or len(ids) != index['count'] or len(ids) != len(set(ids)):
                    raise SourceUnavailable('reelly_incomplete_index')
                proof = {}
                for section in sorted(REQUIRED):
                    path = '/api/internal/projects/2390' + ('' if section == 'project' else '/' + section)
                    response = page.evaluate('(path)=>window.__saebCatalogReader.read(path)', path)
                    proof[section] = response['status']
                    page.wait_for_timeout(200)
                if set(proof.values()) != {200}:
                    raise SourceUnavailable('reelly_probe_failed')
                return {'probe_only': True, 'source_count': len(ids),
                        'accessible_count': sum(r.get('has_project_access') is True for r in index['results']),
                        'sections': proof, 'provider_calls': 0}
            completed = [int(f.stem) for f in folder.glob('*.json')
                         if verified_capture(json.loads(f.read_text(encoding='utf8')))]
            page.evaluate('(ids)=>window.__saebCatalogCompleted=ids', completed)
            page.evaluate(start_script)
            index = page.evaluate('window.__saebCatalogJob.index')
            ids = [int(r['id']) for r in index['results']]
            if index.get('next') or len(ids) != index['count'] or len(set(ids)) != len(ids):
                raise SourceUnavailable('reelly_incomplete_index')
            save(root / 'index.json', index)
            cycle = time.monotonic()
            draining = False
            while True:
                guard(page, 'find.reelly.io')
                space(root, 10 * 1024 ** 2)
                if not draining and time.monotonic() - cycle >= PAGE_BATCH_SECONDS:
                    page.evaluate('window.__saebCatalogJob.stop_after_current=true')
                    draining = True
                data = page.evaluate('''()=>{const j=window.__saebCatalogJob;return {
                    rows:j.queue.splice(0,20),status:{running:j.running,done:j.done,total:j.total,
                    requests:j.requests,failed:j.failed,stopped:j.stopped,started:j.started,
                    finished_at:j.finished_at}}}''')
                for row in data['rows']:
                    if not isinstance(row.get('id'), int) or row['id'] not in ids:
                        raise SourceUnavailable('reelly_unexpected_identity')
                    save(folder / f"{row['id']}.json", row)
                save(root / 'status.json', data['status'])
                if not data['status']['running']:
                    break
                page.wait_for_timeout(2000)
            if data['status'].get('stopped'):
                # A later normal browser page can be retried in a future job,
                # but never reset a reader in the same run after 401/403/429.
                raise SourceUnavailable('reelly_source_access_paused')
            accessible = {int(r['id']) for r in index['results'] if r.get('has_project_access') is True}
            captured = {int(f.stem) for f in folder.glob('*.json')
                        if verified_capture(json.loads(f.read_text(encoding='utf8')))}
            if not accessible - captured:
                return {'source_count': len(ids), 'accessible_count': len(accessible),
                        'captured': len(accessible & captured), 'provider_calls': 0}
            if draining and not data['status'].get('failed'):
                print(json.dumps({'ordinary_page_refresh': True, 'captured': len(accessible & captured),
                                  'remaining': len(accessible - captured)}), flush=True)
            failed = set(data['status'].get('failed') or []) - captured
            if failed and retain_network_retry(root, failed):
                print(json.dumps({'network_retry_projects': sorted(failed), 'backoff_seconds': 30}), flush=True)
                page.wait_for_timeout(30000)
                continue
            if failed:
                raise SourceUnavailable('reelly_required_section_missing')
    except Exception as exc:
        # Index/probe requests can fail before the in-page job exists. They
        # require the same access stop as a failure inside a project batch.
        if re.search(r'Source access paused: (401|403|429)', str(exc)):
            raise SourceUnavailable('reelly_source_access_paused') from exc
        raise
    finally:
        # Stop own in-page reader before detaching, without inspecting auth.
        try:
            page.evaluate("()=>{if(window.__saebCatalogJob?.running)window.__saebCatalogJob.stopped='Collector stopped';window.__saebCatalogReader?.stop()}")
        finally:
            cdp.send('Page.removeScriptToEvaluateOnNewDocument', {'identifier': hook_id})
            cdp.detach()


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--output', required=True)
    parser.add_argument('--probe', action='store_true')
    args = parser.parse_args(); root = output_folder(args.output)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    from playwright.sync_api import sync_playwright
    with browser_lock(), sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp('http://127.0.0.1:9223')
        result = collect(browser, root, args.probe)
        save(root / ('probe-receipt.json' if args.probe else 'capture-receipt.json'), result)
        print(json.dumps(result))


if __name__ == '__main__':
    main()
