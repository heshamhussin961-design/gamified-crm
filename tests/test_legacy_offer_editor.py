"""Exercise the lazy-loaded legacy editor, delegated handlers and Flask against fake stock."""
from pathlib import Path
from urllib.parse import urlsplit

import pytest


ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / 'static/js'


def _between(path, start, end):
    source = path.read_text(encoding='utf-8')
    left = source.index(start)
    return source[left:source.index(end, left)]


def _editor_shell():
    # Skip the rest of admin.html, which would initialise the production auth SDK.
    section = _between(ROOT / 'templates/admin.html', '<section data-view="offers"', '</section>')
    scripts = {
        '/handlers.js': (JS / 'handlers.js').read_text(encoding='utf-8'),
        '/generated.js': (JS / 'handlers-generated.js').read_text(encoding='utf-8'),
        '/test.js': """
            window.__BUILD = 'offline';
            const $ = q => document.querySelector(q);
            const fmtDate = stamp => stamp.slice(0, 10);
            const toast = message => $('#notice').textContent = message;
            window.copied = [];
            Object.defineProperty(navigator, 'clipboard', {value:{writeText: text => copied.push(text)}});
            async function api(url, {method='GET', body}={}) {
                const r = await fetch(url, {method, body:JSON.stringify(body),
                    headers:{'Content-Type':'application/json'}});
                const json = await r.json();
                if (!r.ok) throw new Error(json.message);
                return json.data;
            }
        """ + _between(JS / 'app/02-lead-reassign.js', 'function esc(s)', '\n\n'),
        '/loader.js': _between(JS / 'app/01-config-supabase.js', 'const _LIB_SRC =', 'const SCREEN_LIBS ='),
        '/offers.js': _between(JS / 'app/05-ai-report.js', 'const OFFER_STATUS =', 'const ROLE_LABELS_AR ='),
    }
    html = ('<style>.hidden{display:none}</style><output id="notice"></output>'
            + section.replace('class="view hidden"', 'class="view"') + '</section>'
            + ''.join(f'<script src="{key}"></script>' for key in scripts))
    scripts['/static/js/offer-editor.js'] = (JS / 'offer-editor.js').read_text(encoding='utf-8')
    return html, scripts


def test_legacy_editor_mixed_stock_keeps_versions_and_checks_sold_before_copy(client, admin_supabase):
    pw = pytest.importorskip('playwright.sync_api')
    html, scripts = _editor_shell()
    unit = {'id': 'u1', 'title': 'Palm', 'status': 'available', 'price': 500000,
            'reference_number': 'U301', 'updated_at': '2026-11-01T12:00:00Z'}
    project = {'id': 'p2', 'name': 'Palm', 'status': 'active', 'price_from': 650000,
               'source': 'reelly_chrome', 'source_sale_status': 'on_sale',
               'updated_at': '2026-11-02T13:00:00Z'}
    sold = {**unit, 'status': 'sold'}
    db = admin_supabase
    db.set_table_default('listings', [unit, {**sold, 'id': 'u2', 'title': 'Sold'}])
    db.set_table_default('offplan_projects', [project, {**project, 'id': 'p3', 'status': 'sold_out'}])
    db.set_table_default('offers', [{'id': 'o1', 'title': 'Mixed', 'token': 'fake', 'status': 'draft'}])
    db.set_table_default('offer_items', [
        {'id': 'i1', 'offer_id': 'o1', 'listing_id': 'u1', 'snapshot': unit},
        {'id': 'i2', 'offer_id': 'o1', 'offplan_id': 'p2', 'snapshot': project},
    ])
    db.set_rpc_response('create_inventory_offer', {'id': 'o1', 'status': 'draft'})
    errors, loads, attempts = [], [], []

    def intercept(route):
        req = route.request
        url = urlsplit(req.url)
        path = url.path
        if url.hostname != 'editor.invalid':
            errors.append('Unexpected external request')
            return route.abort()
        if path == '/':
            return route.fulfill(body=html, content_type='text/html; charset=utf-8',
                                 headers={'Content-Security-Policy': "script-src 'self'"})
        if path in scripts:
            loads.append(path)
            return route.fulfill(body=scripts[path], content_type='application/javascript; charset=utf-8')
        if path == '/api/leads':
            return route.fulfill(json={'data': {'leads': []}})
        headers = {'Authorization': 'Bearer fake-token'}
        if req.method == 'GET' and path in ('/api/listings', '/api/offplan', '/api/offers', '/api/offers/o1'):
            res = client.get(path + '?' + url.query, headers=headers)
        elif req.method == 'POST' and path == '/api/offers':
            attempts.append(req.post_data_json)
            res = client.post(path, headers=headers, json=attempts[-1])
        else:
            errors.append((req.method, path))
            return route.abort()
        route.fulfill(status=res.status_code, json=res.json)

    with pw.sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).exists():
            pytest.skip('Local Chromium unavailable')
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(service_workers='block')
            page.route('**/*', intercept)
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.set_default_timeout(4000)
            page.goto('https://editor.invalid/')
            editor = '/static/js/offer-editor.js'
            assert editor not in loads
            new = page.get_by_role('button', name='عرض جديد')
            new.click()
            choices = page.locator('#of-picker button')
            choices.nth(1).wait_for()
            assert choices.count() == 2 and choices.filter(has_text='Palm').count() == 2
            choices.filter(has_text='U301').click()
            choices.filter(has_text='سعر يبدأ من').click()
            assert page.locator('#of-count').inner_text() == '2'
            page.locator('#of-title').fill('Mixed')
            save = page.locator('#offer-modal button[type=submit]')
            # Losing a unit while drafting must reject the whole selection and leave it editable.
            db.set_table_default('listings', [sold])
            save.click()
            page.get_by_text('اختر عقار أو مشروع متاح بسعر محدد').wait_for()
            assert page.locator('#offer-modal').is_visible()
            assert not [c for c in db.rpc_calls() if c['name'] == 'create_inventory_offer']
            db.set_table_default('listings', [unit])
            save.click()
            send = page.locator('#offer-send-modal')
            send.wait_for()
            row_send = page.locator('#of-body button[title="إرسال"]')
            row_send.wait_for()
            assert len(attempts) == 2 and attempts[0] == attempts[1]
            assert attempts[1]['listing_ids'] == ['u1'] and attempts[1]['offplan_ids'] == ['p2']
            assert attempts[1]['expected_versions'] == {'u1': unit['updated_at'], 'p2': project['updated_at']}
            assert len([c for c in db.rpc_calls() if c['name'] == 'create_inventory_offer']) == 1
            db.set_table_default('listings', [sold])
            send.get_by_role('button', name='نسخ').click()
            send.wait_for(state='hidden')
            row_send.wait_for(state='detached')
            assert 'راجع التوفر والسعر' in page.locator('#of-body').inner_text()
            assert page.evaluate('window.copied') == []
            new.click()
            choices.first.wait_for()
            assert choices.count() == 1 and 'سعر يبدأ من' in choices.inner_text()
            assert page.locator('#of-count').inner_text() == '0'
            assert loads.count(editor) == 1
            assert not errors
        finally:
            browser.close()
