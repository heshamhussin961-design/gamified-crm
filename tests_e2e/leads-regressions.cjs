// Run against local Vite only. Every API request is stubbed; no customer data or credentials.
const assert = require('node:assert/strict');
const { chromium } = require('playwright-core');
const BASE = process.env.LEADS_TEST_URL || 'http://127.0.0.1:5175';
assert.equal(new URL(BASE).hostname, '127.0.0.1');
const statuses = ['new', 'contacted', 'interested', 'no_answer', 'meeting_set', 'negotiation', 'closed_won', 'closed_lost', 'rejected'];
const fixtures = statuses.map((status, i) => ({ id: `E2E_${i}`, name: `E2E_LEAD_${i}`, phone: '+99900000000',
  status, source: 'manual', assigned_to: 'owner', created_at: '2026-11-16T10:00:00Z', last_contact_at: '2026-11-17T09:00:00Z' }));

(async () => {
  const browser = await chromium.launch({ channel: 'msedge' });
  let failed = 0;
  async function scenario(name, test) {
    if (process.env.LEADS_CASE && !name.includes(process.env.LEADS_CASE)) return;
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, serviceWorkers: 'block', acceptDownloads: true });
    await context.addCookies([{ name: 'sa_li', value: '1', url: BASE }]);
    const p = await context.newPage();
    p.setDefaultTimeout(5000);
    const state = { rows: structuredClone(fixtures), writes: [], errors: [], listError: false, partial: false, pageTwo: false, duplicate: false };
    p.on('pageerror', e => state.errors.push(e.message));
    await context.route('**/*', async route => {
      const req = route.request(), url = new URL(req.url());
      if (url.origin !== BASE) return route.abort();
      if (!url.pathname.startsWith('/api/')) return route.continue();
      const path = url.pathname;
      let data = {}, status = 200, message = '';
      if (req.method() !== 'GET') state.writes.push({ path, method: req.method(), body: req.postDataJSON() });
      if (path === '/api/me') data = { employee: { id: 'owner', full_name: 'E2E Owner', role: 'owner' }, perms: {} };
      if (path === '/api/employees/names') data = { employees: [{ id: 'owner', full_name: 'E2E Owner' }, { id: 'other', full_name: 'E2E Other' }] };
      if (path === '/api/lead-batches') data = { enabled: false };
      if (path === '/api/leads' && req.method() === 'GET') {
        if (state.listError) { status = 503; message = 'E2E list unavailable'; }
        let rows = state.rows;
        if (url.searchParams.get('search')) rows = rows.filter(x => x.name.includes(url.searchParams.get('search')));
        if (url.searchParams.get('status')) rows = rows.filter(x => x.status === url.searchParams.get('status'));
        data = { leads: state.pageTwo ? (url.searchParams.get('page') === '2' ? rows.slice(2, 3) : rows.slice(0, 2)) : rows, total: state.pageTwo ? 26 : rows.length };
      }
      const match = path.match(/^\/api\/leads\/(E2E_\d+)(\/status)?$/);
      if (match) {
        const lead = state.rows.find(x => x.id === match[1]);
        if (req.method() === 'GET') data = { lead, notes: [], messages: [], actions: [] };
        if (req.method() === 'PATCH') {
          if (state.partial && match[1] === 'E2E_1') { status = 403; message = 'E2E permission denied'; }
          else Object.assign(lead, req.postDataJSON());
        }
        if (req.method() === 'DELETE') state.rows = state.rows.filter(x => x.id !== match[1]);
      }
      if (path === '/api/leads/delete-multiple') {
        const ids = req.postDataJSON().ids;
        state.rows = state.rows.filter(x => !ids.includes(x.id));
        data = { deleted: ids.length };
      }
      if (path === '/api/leads' && req.method() === 'POST') { status = state.duplicate ? 200 : 201; message = state.duplicate ? 'E2E duplicate phone' : ''; data = { id: 'E2E_created' }; }
      await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify({ status: status >= 400 ? 'error' : 'success', data, message }) });
    });
    try { await test(p, state); console.log('PASS', name); }
    catch (e) { failed++; console.log('FAIL', name, e.message.slice(0, 550), JSON.stringify({ errors: state.errors, writes: state.writes })); }
    finally { await context.close(); }
  }
  const open = async p => { await p.goto(BASE + '/app/leads'); await p.locator('.ant-table-row').first().waitFor(); };
  await scenario('search, detail and bulk deletion', async (p, s) => {
    await open(p);
    await p.getByPlaceholder('دوّر بالاسم أو الرقم').fill('E2E_LEAD_0');
    await p.getByPlaceholder('دوّر بالاسم أو الرقم').press('Enter');
    await p.waitForFunction(() => document.querySelectorAll('.ant-table-row').length === 1);
    await p.locator('.ant-table-row').first().click();
    await p.waitForURL('**/leads/E2E_0');
    assert.equal(s.errors.length, 0, s.errors.join(';'));
    await p.goto(BASE + '/app/leads');
    await p.locator('.ant-table-row').first().waitFor();
    await p.locator('.ant-table-row input[type=checkbox]').nth(0).check();
    await p.locator('.ant-table-row input[type=checkbox]').nth(1).check();
    await p.getByRole('button', { name: /مسح/ }).click();
    await p.locator('.ant-popconfirm').getByRole('button', { name: 'مسح', exact: true }).click();
    await p.waitForFunction(() => document.querySelectorAll('.ant-table-row').length === 7);
    assert.deepEqual(s.writes.find(x => x.path.endsWith('delete-multiple')).body.ids, ['E2E_0', 'E2E_1']);
  });
  await scenario('partial bulk status keeps failures selected and reports reason', async (p, s) => {
    s.partial = true;
    await open(p);
    await p.locator('.ant-table-row input[type=checkbox]').nth(0).check();
    await p.locator('.ant-table-row input[type=checkbox]').nth(1).check();
    await p.locator('.ant-select').filter({ hasText: 'غيّر الحالة لـ…' }).getByRole('combobox').click();
    await p.locator('.ant-select-dropdown:visible').getByText('مهتم', { exact: true }).click();
    await p.getByText(/E2E permission denied/).first().waitFor();
    assert.equal(await p.locator('.ant-table-row input:checked').count(), 1);
    assert.equal(await p.locator('.ant-message-success').count(), 0);
  });
  await scenario('kanban contains every supported status', async p => {
    await open(p);
    await p.getByText('مراحل', { exact: true }).click();
    await p.locator('.kanban-card').first().waitFor();
    assert.equal(await p.locator('.kanban-card').count(), statuses.length);
  });
  await scenario('kanban loading failure is visible', async (p, s) => {
    await open(p); s.listError = true;
    await p.getByText('مراحل', { exact: true }).click();
    await p.getByText('E2E list unavailable', { exact: true }).waitFor();
  });
  await scenario('empty create form does not report an application crash', async (p, s) => {
    await open(p);
    await p.getByRole('button', { name: 'ليد جديد' }).click();
    await p.getByRole('button', { name: 'حفظ', exact: true }).click();
    await p.getByText('الاسم مطلوب', { exact: true }).waitFor();
    await p.waitForTimeout(250);
    assert.equal(s.errors.length, 0, s.errors.join(';'));
    assert.equal(s.writes.filter(x => x.path === '/api/_clientlog').length, 0);
    assert.equal(s.writes.filter(x => x.path === '/api/leads').length, 0);
  });
  await scenario('selected export includes selections from earlier pages', async (p, s) => {
    s.pageTwo = true;
    await open(p);
    await p.locator('.ant-table-row input[type=checkbox]').nth(0).check();
    await p.locator('.ant-pagination-item-2').click();
    await p.getByText('E2E_LEAD_2', { exact: true }).waitFor();
    await p.locator('.ant-table-row input[type=checkbox]').nth(0).check();
    const download = p.waitForEvent('download');
    await p.getByRole('button', { name: 'تصدير المحدد' }).click();
    const stream = await (await download).createReadStream();
    let csv = ''; for await (const chunk of stream) csv += chunk.toString('utf8');
    assert.ok(csv.includes('E2E_LEAD_0') && csv.includes('E2E_LEAD_2'), 'Selected record disappeared from export');
  });
  await scenario('create distinguishes duplicate from success', async (p, s) => {
    await open(p); s.duplicate = true;
    await p.getByRole('button', { name: 'ليد جديد' }).click();
    const modal = p.locator('.ant-modal');
    await modal.getByLabel('الاسم', { exact: true }).fill('E2E_CREATED');
    await modal.getByLabel('الموبايل (بكود الدولة)').fill('+99900000001');
    await modal.getByRole('button', { name: 'حفظ', exact: true }).click();
    await p.getByText('E2E duplicate phone', { exact: true }).waitFor();
    assert.ok(await modal.isVisible());
    s.duplicate = false;
    await modal.getByRole('button', { name: 'حفظ', exact: true }).click();
    await modal.waitFor({ state: 'hidden' });
    assert.equal(s.writes.filter(x => x.path === '/api/leads').length, 2);
  });
  await scenario('single edit and single delete', async (p, s) => {
    await open(p);
    await p.locator('.ant-table-row').first().click();
    await p.getByRole('button', { name: 'more', exact: true }).click();
    await p.getByText('تعديل البيانات', { exact: true }).click();
    const modal = p.locator('.ant-modal');
    await p.waitForFunction(() => document.querySelector('.ant-modal input#name')?.value === 'E2E_LEAD_0');
    await modal.getByLabel('الاسم', { exact: true }).fill('E2E_EDITED');
    await modal.getByRole('button', { name: 'حفظ', exact: true }).click();
    await modal.waitFor({ state: 'hidden' });
    assert.equal(s.rows[0].name, 'E2E_EDITED');
    await p.getByRole('button', { name: 'more', exact: true }).click();
    await p.getByText('مسح نهائي', { exact: true }).click();
    await p.locator('.ant-modal-confirm').getByRole('button', { name: 'مسح', exact: true }).click();
    await p.waitForURL(/\/app\/leads(?:\?|$)/);
    assert.equal(s.rows.some(x => x.id === 'E2E_0'), false);
    assert.equal(s.errors.length, 0, s.errors.join(';'));
  });
  await scenario('invalid edit remains a form validation, not a crash', async (p, s) => {
    await open(p);
    await p.locator('.ant-table-row').first().click();
    await p.getByRole('button', { name: 'more', exact: true }).click();
    await p.getByText('تعديل البيانات', { exact: true }).click();
    const modal = p.locator('.ant-modal');
    await p.waitForFunction(() => document.querySelector('.ant-modal input#name')?.value === 'E2E_LEAD_0');
    await modal.getByLabel('الاسم', { exact: true }).fill('');
    await modal.getByRole('button', { name: 'حفظ', exact: true }).click();
    await modal.locator('.ant-form-item-explain-error').waitFor();
    await p.waitForTimeout(250);
    assert.equal(s.errors.length, 0, s.errors.join(';'));
    assert.equal(s.writes.filter(x => x.method === 'PATCH').length, 0);
  });
  await scenario('mobile pagination loads the requested server page', async (p, s) => {
    s.pageTwo = true;
    await p.setViewportSize({ width: 390, height: 844 });
    await p.goto(BASE + '/app/leads');
    await p.getByText('E2E_LEAD_0', { exact: true }).waitFor();
    await p.locator('.ant-pagination-next').click();
    await p.getByText('E2E_LEAD_2', { exact: true }).waitFor();
    assert.equal(await p.getByText('E2E_LEAD_0', { exact: true }).count(), 0);
  });
  await scenario('call and deal required fields do not log false crashes', async (p, s) => {
    await open(p);
    await p.locator('.ant-table-row').first().click();
    for (const [button, save, validation] of [['سجّل مكالمة', 'حفظ', 'اختار النتيجة'], ['قفل صفقة', 'قفل الصفقة', 'القيمة مطلوبة']]) {
      await p.getByRole('button', { name: button }).click();
      const modal = p.locator('.ant-modal:visible');
      await modal.getByRole('button', { name: save, exact: true }).click();
      await modal.getByText(validation, { exact: true }).waitFor();
      await modal.getByRole('button', { name: 'إلغاء', exact: true }).click();
      await modal.waitFor({ state: 'hidden' });
    }
    assert.equal(s.errors.length, 0, s.errors.join(';'));
    assert.equal(s.writes.length, 0);
  });
  await scenario('bulk assignment reports partial failures and retries only failed leads', async (p, s) => {
    await open(p); s.partial = true;
    for (const i of [0, 1]) await p.locator('.ant-table-row input[type=checkbox]').nth(i).check();
    const target = p.locator('.ant-select').filter({ hasText: 'حوّل لـ…' }).getByRole('combobox');
    await target.click();
    await p.locator('.ant-select-dropdown:visible').getByText('E2E Other', { exact: true }).click();
    await p.getByText(/E2E permission denied/).first().waitFor();
    assert.equal(await p.locator('.ant-table-row input:checked').count(), 1);
    assert.equal(s.rows[0].assigned_to, 'other');
    assert.equal(s.rows[1].assigned_to, 'owner');
    s.partial = false;
    await target.click();
    await p.locator('.ant-select-dropdown:visible').getByText('E2E Other', { exact: true }).click();
    await p.waitForFunction(() => document.querySelectorAll('.ant-table-row input:checked').length === 0);
    assert.equal(s.rows[1].assigned_to, 'other');
    assert.equal(s.writes.filter(x => x.method === 'PATCH').length, 3);
  });
  await browser.close();
  if (failed) process.exitCode = 1;
})();
