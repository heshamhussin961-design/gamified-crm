const fs = require('fs'), path = require('path');
const { chromium } = require('playwright-core');
const OUT = 'C:/Users/hussi/AppData/Local/Temp/claude/f--cyber-tools-gamified-crm/6fbe45d7-335b-403d-b5f1-c8822b1dde65/scratchpad/ui';
function creds() {
  const o = {};
  for (const l of fs.readFileSync('.env.e2e', 'utf8').split(/\r?\n/)) {
    const m = l.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)$/); if (m) o[m[1]] = m[2].trim();
  }
  return o;
}
(async () => {
  const { E2E_EMAIL, E2E_PASSWORD } = creds();
  const b = await chromium.launch({ channel: 'msedge', headless: true });
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.addInitScript(() => { try { localStorage.setItem('ob_admin_done', '1'); } catch (e) {} });
  await page.goto('https://al-saeb-crm.online/admin', { waitUntil: 'domcontentloaded' });
  await page.fill('input[type=email]', E2E_EMAIL);
  await page.fill('input[type=password]', E2E_PASSWORD);
  await page.click('button[type=submit]');
  await page.waitForFunction(() => {
    const v = document.getElementById('app-view'); return v && !v.classList.contains('hidden');
  }, { timeout: 40000 });
  await page.waitForTimeout(4000);

  for (const s of ['dashboard', 'team', 'ads', 'kpi', 'audit']) {
    await page.evaluate(x => navigate(x), s);
    await page.waitForTimeout(2500);
    await page.screenshot({ path: path.join(OUT, 'fix-' + s + '.png') });
  }
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
