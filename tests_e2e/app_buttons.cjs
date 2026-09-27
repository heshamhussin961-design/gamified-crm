// كل زرار في الواجهة الجديدة (/app) بيتداس — والطلبات اللي بتغيّر بيانات بتتمنع وبتتسجّل.
// زرار «ميت» = اتداس ومفيش أي أثر: لا مودال، لا قايمة، لا تنقل، لا طلب، لا رسالة.
const { chromium } = require('playwright-core');
const HOST = process.argv[2];
const ROUTES = process.argv[3].split(',');

(async () => {
  const b = await chromium.launch({ channel: 'msedge' });
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
  const p = await ctx.newPage();
  const errors = [], blocked = [];
  p.on('pageerror', (e) => errors.push(`${p.url()} :: ${e.message}`));
  await p.route('**/api/**', (r) => {
    const m = r.request().method();
    if (m === 'GET' || r.request().url().includes('/auth/')) return r.continue();
    blocked.push(`${m} ${new URL(r.request().url()).pathname}`);
    return r.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"success","data":{},"message":"stub"}' });
  });
  await p.goto(`https://${HOST}/app/login`); await p.waitForTimeout(2500);
  await p.fill('input[type=email], input#email', process.env.E2E_EMAIL);
  await p.fill('input[type=password]', process.env.E2E_PASSWORD);
  await p.keyboard.press('Enter'); await p.waitForTimeout(6000);

  const dead = []; let clicked = 0;
  const effect = () => p.evaluate(() => ({
    modal: document.querySelectorAll('.ant-modal-wrap:not([style*="display: none"]) .ant-modal, .ant-drawer-open, .ant-popover:not(.ant-popover-hidden), .ant-dropdown:not(.ant-dropdown-hidden), .ant-message-notice, .ant-notification-notice, .ant-select-dropdown:not(.ant-select-dropdown-hidden), .ant-picker-dropdown:not(.ant-picker-dropdown-hidden), .ant-popconfirm').length,
    url: location.href, html: document.body.innerHTML.length,
  }));
  const closeAll = async () => {
    for (let i = 0; i < 3; i++) await p.keyboard.press('Escape');
    await p.waitForTimeout(150);
  };

  for (const r of ROUTES) {
    await p.goto(`https://${HOST}/app${r}`); await p.waitForTimeout(3500);
    const n = await p.locator('main button:visible, .ant-layout-content button:visible').count();
    for (let i = 0; i < Math.min(n, 40); i++) {
      if (!p.url().includes(`/app${r === '/' ? '' : r}`)) { await p.goto(`https://${HOST}/app${r}`); await p.waitForTimeout(2500); }
      const btn = p.locator('.ant-layout-content button:visible').nth(i);
      if (!(await btn.count())) continue;
      const label = ((await btn.innerText().catch(() => '')) || (await btn.getAttribute('aria-label').catch(() => '')) || '(icon)').trim().slice(0, 30);
      if (await btn.isDisabled().catch(() => true)) continue;
      const before = await effect(); const reqs = blocked.length;
      let got = 0; const onReq = () => got++; p.on('request', onReq);
      await btn.click({ timeout: 2000 }).catch(() => {});
      await p.waitForTimeout(700);
      p.off('request', onReq);
      const after = await effect(); clicked++;
      const changed = after.modal > before.modal || after.url !== before.url || blocked.length > reqs || got > 0 || Math.abs(after.html - before.html) > 40;
      if (!changed) dead.push(`${r} :: «${label}»`);
      await closeAll();
    }
  }

  // الحالة اللي حسين اشتكى منها: ⋮ ← مسح نهائي ← تأكيد ← لازم DELETE يطلع
  await p.goto(`https://${HOST}/app/leads`); await p.waitForTimeout(4000);
  const first = p.locator('.ant-table-row').first();
  let delCase = 'مفيش ليدز';
  if (await first.count()) {
    await first.click(); await p.waitForTimeout(3500);
    await p.locator('.anticon-more').first().click().catch(() => {});
    await p.waitForTimeout(500);
    await p.getByText('مسح نهائي').click().catch(() => {});
    await p.waitForTimeout(700);
    const modal = await p.locator('.ant-modal-confirm').count();
    const before = blocked.length;
    await p.locator('.ant-modal-confirm .ant-btn-primary, .ant-modal-confirm .ant-btn-dangerous').last().click().catch(() => {});
    await p.waitForTimeout(1500);
    delCase = `confirm modal=${modal} · DELETE sent=${blocked.slice(before).filter((x) => x.startsWith('DELETE')).join(',') || 'NO'}`;
  }

  console.log(JSON.stringify({ clicked, dead, errors: [...new Set(errors)].slice(0, 20), blockedCount: blocked.length, delCase }, null, 1));
  await b.close();
})();
