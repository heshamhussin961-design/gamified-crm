// واجهة /app: بيدخل ويلف على كل الشاشات ويعدّ مخالفات الـCSP (لازم صفر). node tests_e2e/app-csp-sweep.cjs
// الـnonce بتاع الستايلات بيتحط من nginx (location = /app/index.html) — لو المخالفات بقت > ٠ يبقى فيه ستايل جديد من غير nonce.
const { chromium } = require('playwright-core');
const R = ['/', '/accounts','/activity','/ads','/agent','/ai','/approvals','/archive','/attendance','/audit','/bot-chats','/campaigns','/chat','/custom-fields','/database','/deals','/departments','/developers','/distribute','/emp-report','/external-sales','/feed','/game','/integrations','/job-apps','/kpi','/lead-pool','/leaderboard','/leads','/listings','/map-view','/master','/me','/offers','/offplan','/owners','/partnerships','/reports','/staff','/targets','/team','/versions','/webhooks','/weekly','/whatsapp'];
(async () => {
  const b = await chromium.launch({ channel: 'chrome', headless: true });
  const ctx = await b.newContext(); const p = await ctx.newPage();
  const v = new Map();
  await p.exposeFunction('__viol', (s) => v.set(s, (v.get(s) || 0) + 1));
  await p.addInitScript(() => document.addEventListener('securitypolicyviolation', (e) =>
    window.__viol(`${e.effectiveDirective} | ${e.blockedURI || 'inline'} | ${(e.sample || '').slice(0, 60)} | ${location.pathname}`)));
  const errs = []; p.on('pageerror', (e) => errs.push(String(e).slice(0, 120)));
  await p.goto('https://al-saeb-crm.online/app/', { waitUntil: 'networkidle' });
  await p.fill('input[type=email]', process.env.E2E_EMAIL); await p.fill('input[type=password]', process.env.E2E_PASSWORD);
  await p.click('button[type=submit]'); await p.waitForLoadState('networkidle'); await p.waitForTimeout(2500);
  for (const r of R) {
    await p.goto('https://al-saeb-crm.online/app' + r, { waitUntil: 'networkidle' }).catch(() => {});
    await p.waitForTimeout(1200);
    // افتح أول قايمة منسدلة/مودال لو فيه عشان ستايلات الـpopups تتحمّل
    await p.locator('.ant-select').first().click({ timeout: 800 }).catch(() => {});
    await p.waitForTimeout(300); await p.keyboard.press('Escape').catch(() => {});
  }
  console.log('violations:', v.size); for (const [k, n] of v) console.log(n, k);
  console.log('page errors:', errs.length, errs.slice(0, 5));
  await b.close();
})();
