"""Actual /admin markup and static assets, isolated from all external systems."""
from pathlib import Path
from urllib.parse import urlsplit

import pytest

STATIC = Path(__file__).resolve().parents[1] / 'static'


def test_admin_navigation_after_role_resolution(client):
    pw = pytest.importorskip('playwright.sync_api')
    response = client.get('/admin')
    assert response.status_code == 200
    origin = 'http://127.0.0.1:17808'
    shell = response.get_data(as_text=True)
    errors, requests = [], []
    role = 'owner'

    def handle(route):
        uri = urlsplit(route.request.url)
        if uri.netloc != '127.0.0.1:17808':
            return route.abort()
        path = uri.path
        if path == '/admin':
            return route.fulfill(body=shell, content_type='text/html', headers={
                'Content-Security-Policy': response.headers['Content-Security-Policy'],
            })
        if path == '/static/js/supabase.js':
            return route.fulfill(content_type='application/javascript', body="""
                window.supabase = {createClient: () => ({auth:{
                    onAuthStateChange(){},
                    getSession: async () => ({data:{session:{access_token:'fixture',expires_at:4102444800}}}),
                    signOut: async () => ({})
                }})};
            """)
        if path.startswith('/static/'):
            asset = (STATIC / path[len('/static/'):]).resolve()
            if asset.is_relative_to(STATIC) and asset.is_file():
                return route.fulfill(path=asset)
            return route.abort()
        if path == '/api/config':
            return route.fulfill(json={'supabase_url': origin, 'supabase_anon_key': 'fixture'})
        if path.startswith('/api/'):
            requests.append(path)
            data = {
                '/api/me': {'employee': {'role': role, 'id': 'staff', 'full_name': 'QA'},
                            'perms': {'marketing': role == 'owner'}},
                '/api/reports/sections': {'sections': [{'key': 'leads', 'label': 'Leads'}],
                                          'can_export': role == 'owner'},
                '/api/reports/section/leads': {'count': 31, 'can_export': role == 'owner',
                    'period_start': '2026-12-01', 'period_end': '2026-12-23', 'summary': ['Test report']},
                '/api/leads/fixture': {'lead': {'id': 'fixture', 'name': 'QA', 'status': 'new'}},
                '/api/accounts/overview': {'kpis': {}},
            }.get(path, {})
            return route.fulfill(json={'status': 'success', 'data': data})
        return route.abort()

    with pw.sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True)
        try:
            page = browser.new_page(service_workers='block', viewport={'width': 1440, 'height': 910})
            page.set_default_timeout(6000)
            page.route('**/*', handle)
            page.on('pageerror', lambda exc: errors.append(str(exc)))

            def visit(name, expected):
                requests.clear()
                page.goto(origin + '/admin#' + name, wait_until='domcontentloaded')
                page.wait_for_function("""link => document.querySelector('#modern-view')?.getAttribute('href') === '/app/#' + link""", arg=expected)
                assert not errors, errors

            visit('reports-center', 'reports-center')
            page.locator('.rc-pdf').wait_for(state='attached')
            page.locator('.rc-xls').wait_for(state='attached')
            assert page.locator('.rc-summary').count() == 1
            download = page.locator('[data-h-click="315"]')
            assert download.evaluate("el => !el.classList.contains('hidden')")
            assert page.evaluate("() => window.exportMasterReportPDF.__guarded === true")
            views = page.locator('.view[data-view]').evaluate_all('nodes => nodes.map(n => n.dataset.view)')
            assert len(views) == len(set(views)) >= 46
            for view in views:
                if view == 'lead-detail':
                    continue  # exercised with an actual ID below
                page.evaluate('(name) => navigate(name, true)', view)
                link = page.locator('#modern-view').get_attribute('href')
                assert link == '/app/#' + view
                assert page.locator(f'.view[data-view="{view}"]:not(.hidden)').count() == 1
                assert not errors, (view, errors)
            page.goto('about:blank')
            role = 'manager'
            visit('reports-center', 'reports-center')
            page.locator('.rc-summary').wait_for(state='attached')
            assert page.locator('.rc-pdf, .rc-xls').count() == 0
            assert download.evaluate("el => el.classList.contains('hidden')")
            page.locator('.rc-summary').evaluate('(el) => el.click()')
            pw.expect(page.locator('#rc-c-leads')).to_contain_text('Test report')
            page.goto('about:blank')
            role = 'accountant'
            visit('lead-detail/fixture', 'accounts')
            page.locator('[data-view="accounts"]:not(.hidden)').wait_for(state='attached')
            assert '/api/leads/fixture' not in requests
            assert '/api/admin/dashboard/stats' not in requests
            page.goto('about:blank')
            role = 'sales_agent'
            with page.expect_response('**/api/leads/fixture'):
                visit('lead-detail/fixture', 'lead-detail/fixture')
            assert requests.count('/api/leads/fixture') == 1
            assert not errors, errors
        finally:
            browser.close()
