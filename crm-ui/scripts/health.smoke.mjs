// Run after building the UI. All assets and API responses are local fixtures.
import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';
import { resolve, sep } from 'node:path';
import { existsSync } from 'node:fs';

const dist = resolve(process.argv[2] || 'dist');
assert.ok(existsSync(resolve(dist, 'index.html')), 'Pass the Vite build directory');
const now = '2026-12-23T11:00:00Z';
const origin = 'http://127.0.0.1:17803';
const health = {
  generated_at: now,
  operations: {
    sources: {
      dari: { state: 'failed', reason: 'dari_counter_missing', last_attempt: now, last_success: '2026-12-20T06:15:00Z' },
      dxbinteract: { state: 'disabled', reason: 'source_access_warning' },
      reelly: { state: 'current', last_attempt: now, last_success: now },
    },
    agents: { known: true, blocked: 1, needs_review: 2, waiting: 11, in_progress: 3, available: true, last_seen: now },
  },
  whatsapp: { known: true, accounts: [], cloud_configured: true, last_timeline_outbound: now },
  backup: { known: true, ok: true, at: now, stale: false, remote: true, remote_uploaded: null, copies: 7 },
  server_errors: { known: true, last_24h: 245, recent: [{ message: 'private-info' }] },
  client_errors: { errors: 2, page_dead: 0, resource: 1 },
};
const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL || 'chrome' });
try {
  for (const [role, lang, mode, width] of [
    ['admin', 'ar', 'dark', 1440], ['owner', 'en', 'light', 390], ['sales_agent', 'ar', 'dark', 390],
  ]) {
    const ctx = await browser.newContext({ viewport: { width, height: 920 }, serviceWorkers: 'block' });
    await ctx.addCookies([{name: 'sa_li', value: '1', url: origin}]);
    await ctx.addInitScript(({lang, mode}) => {
      localStorage.setItem('barq-lang', lang);
      localStorage.setItem('barq-theme', mode);
    }, {lang, mode});
    let reads = 0;
    const errors = [];
    await ctx.route('**/*', async route => {
      const req = route.request();
      const url = new URL(req.url());
      if (url.origin !== origin) return route.abort();
      const path = url.pathname;
      if (path.startsWith('/api/')) {
        let data = {};
        if (path === '/api/config') return route.fulfill({json: {branding: {
          company_name: 'الصائب العقارات', company_name_en: 'Al Saeb Real Estate',
        }}});
        if (path === '/api/me') data = {employee: {id: 'employee', role, full_name: 'QA Staff'}};
        if (path === '/api/agent/workflows/readiness') data = {unlimited_spend: true};
        if (path === '/api/agent/workflows') {
          assert.equal(req.method(), 'GET');
          const view = url.searchParams.get('view');
          if (view === 'office') data = {desks: []};
          if (view === 'history') {
            const offset = Number(url.searchParams.get('offset'));
            data = {workflows: Array.from({length: offset ? 1 : 50}, (_, i) => ({
              id: String(i + offset), instruction: 'Review #' + (i + offset),
              status: i === 0 ? 'blocked' : i === 1 ? 'needs_review' : 'succeeded',
              waiting_steps: i === 0 ? 11 : 0,
            }))};
          }
        }
        if (path === '/api/leads/sample') data = {
          lead: {id:'sample', full_name:'Test Lead', phone:'***', created_at: now, status:'new'},
          messages: ['failed','skipped','unknown','sent'].map((wa_status, id) => ({
            id, wa_status, direction:'outbound', message_text:'Draft ' + id, created_at:now,
          })),
        };
        if (path === '/api/admin/system-health') {
          assert.equal(req.method(), 'GET');
          reads++;
          if (reads > 2) return route.fulfill({status: 503, json: {message: 'private-info'}});
          data = reads === 1 ? health : {...health, backup: {...health.backup, remote_uploaded: true}};
        }
        return route.fulfill({json: {status: 'success', data}});
      }
      const file = resolve(dist, req.isNavigationRequest() ? 'index.html' : path.replace(/^\/app\//, ''));
      if (!file.startsWith(dist + sep) || !existsSync(file)) return route.abort();
      return route.fulfill({path: file});
    });
    const page = await ctx.newPage();
    page.setDefaultTimeout(7500);
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(origin + '/app/health');
    if (role === 'sales_agent') {
      await page.locator('[data-health="denied"]').waitFor();
      assert.equal(reads, 0);
    } else {
      const root = page.locator('[data-health="ready"]');
      await root.waitFor();
      const body = await root.innerText();
      assert.ok(body.includes('245') && body.includes('11') && body.includes('DARI'));
      assert.ok(body.includes(lang === 'en' ? 'Upload unconfirmed' : 'الرفع غير مؤكد'));
      assert.ok(!body.includes('private-info') && !body.includes('dari_counter_missing'));
      if (lang === 'en') assert.doesNotMatch(body, /[\u0600-\u06ff]/);
      assert.equal(await root.locator('a[href="/app/agent?review=1"]').count(), 1);
      assert.ok(await root.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      await page.evaluate(() => document.fonts.ready);
      if (process.env.HEALTH_SHOTS) {
        const height = Math.ceil((await root.boundingBox()).height) + (width < 760 ? 330 : 210);
        await page.setViewportSize({width, height});
        await page.screenshot({path: resolve(process.env.HEALTH_SHOTS, role + '.png'), fullPage: true});
        await page.setViewportSize({width, height: 920});
      }
      const refresh = page.locator('[data-health="refresh"]');
      await refresh.click();
      await root.getByText(lang === 'en' ? 'Upload confirmed' : 'تم تأكيد الرفع', {exact: true}).waitFor();
      await refresh.click();
      await page.locator('[data-health="unavailable"]').waitFor();
      assert.ok(!(await page.locator('body').innerText()).includes('private-info'));
      assert.equal(reads, 3);
      await page.goto(origin + '/app/agent?review=1');
      const drawer = page.locator('.ant-drawer-content, .ant-drawer-section').last();
      await drawer.getByText(/Review #0\b/).first().waitFor();
      assert.ok((await drawer.innerText()).includes('(11)'));
      assert.equal(await drawer.getByText(/Review #2\b/).count(), 0);
      await drawer.getByText(lang === 'en' ? 'Load more tasks' : 'تحميل تكليفات أقدم').click();
      await drawer.getByText(/Review #50\b/).first().waitFor();
      await page.goto(origin + '/app/leads/sample');
      await page.getByText(lang === 'en' ? 'Send status unknown' : 'الإرسال غير مؤكد', {exact: false}).first().waitFor();
      const timeline = await page.locator('body').innerText();
      assert.ok(timeline.includes(lang === 'en' ? 'Not sent' : 'لم تُرسل'));
      assert.ok(timeline.includes(lang === 'en' ? 'Send failed' : 'فشل الإرسال'));
    }
    assert.deepEqual(errors, []);
    await ctx.close();
    console.log(role, lang, width, 'ok');
  }
} finally {
  await browser.close();
}
