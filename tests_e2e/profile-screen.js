/* ══════════════════════════════════════════════════════════════════
 *  بروفايل شاشة واحدة — «إيه اللي بيجمّد بالظبط؟»
 * ══════════════════════════════════════════════════════════════════
 *
 *  `smoke.js` بيقولك إن الشاشة قفلت الخيط الرئيسي كذا ملي — بس
 *  مابيقولش **مين**. الأداة دي بتاخد عيّنة CPU حقيقية أثناء فتح
 *  الشاشة وبترتّب الدوال بالوقت اللي قضته فعلاً.
 *
 *  من غيرها الإصلاح بيبقى تخمين، والتخمين في الأداء غالبًا غلط.
 *
 *  التشغيل:
 *      node tests_e2e/profile-screen.js leads
 *      node tests_e2e/profile-screen.js leads --cpu 6
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright-core');

const URL = process.env.E2E_URL || 'https://al-saeb-crm.online';
const SCREEN = process.argv[2] || 'leads';
const CPU = Number(process.env.E2E_CPU || argVal('--cpu') || 1);
const TOP = Number(argVal('--top') || 25);

function argVal(flag) {
  const i = process.argv.indexOf(flag);
  return i > -1 ? process.argv[i + 1] : null;
}

function creds() {
  let email = process.env.E2E_EMAIL, pass = process.env.E2E_PASSWORD;
  const envFile = path.join(__dirname, '..', '.env.e2e');
  if ((!email || !pass) && fs.existsSync(envFile)) {
    for (const line of fs.readFileSync(envFile, 'utf8').split(/\r?\n/)) {
      const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)$/);
      if (!m) continue;
      if (m[1] === 'E2E_EMAIL') email = m[2].trim();
      if (m[1] === 'E2E_PASSWORD') pass = m[2].trim();
    }
  }
  return { email, pass };
}

(async () => {
  const { email, pass } = creds();
  if (!email || !pass) {
    console.error('محتاج E2E_EMAIL و E2E_PASSWORD');
    process.exit(2);
  }

  const browser = await chromium.launch({
    channel: process.env.E2E_CHANNEL || 'msedge',
    headless: true,
  });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  if (CPU > 1) await cdp.send('Emulation.setCPUThrottlingRate', { rate: CPU });

  await page.addInitScript(() => { try { localStorage.setItem('ob_admin_done', '1'); } catch (e) {} });
  await page.goto(URL + '/admin', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('input[type=email]', { timeout: 30000 });
  await page.fill('input[type=email]', email);
  await page.fill('input[type=password]', pass);
  await page.click('button[type=submit]');
  await page.waitForFunction(() => {
    const v = document.getElementById('app-view');
    return v && !v.classList.contains('hidden');
  }, { timeout: 40000 });
  await page.waitForTimeout(4000);

  // ─── العيّنة تبدأ قبل فتح الشاشة وتقف بعد ما تستقر ───
  await cdp.send('Profiler.enable');
  await cdp.send('Profiler.setSamplingInterval', { interval: 100 });
  await cdp.send('Profiler.start');

  await page.evaluate((s) => { if (typeof navigate === 'function') navigate(s); }, SCREEN);
  await page.waitForTimeout(6000);

  const { profile } = await cdp.send('Profiler.stop');

  // ─── التجميع: وقت النفس لكل دالة ───
  const byId = new Map();
  for (const n of profile.nodes) byId.set(n.id, n);
  const self = new Map();
  const counts = new Map();
  for (const id of profile.samples || []) {
    counts.set(id, (counts.get(id) || 0) + 1);
  }
  const total = (profile.samples || []).length || 1;
  const durMs = (profile.endTime - profile.startTime) / 1000;

  for (const [id, c] of counts) {
    const n = byId.get(id);
    if (!n) continue;
    const f = n.callFrame || {};
    const name = (f.functionName || '(مجهول)') +
      '  ' + String(f.url || '').replace(/^https?:\/\/[^/]+/, '').replace(/\?.*$/, '') +
      (f.lineNumber != null ? ':' + (f.lineNumber + 1) : '');
    self.set(name, (self.get(name) || 0) + c);
  }

  const rows = [...self.entries()]
    .map(([name, c]) => ({ name, ms: Math.round(c / total * durMs), pct: c / total * 100 }))
    .sort((a, b) => b.ms - a.ms)
    .slice(0, TOP);

  console.log('\nبروفايل شاشة «' + SCREEN + '» — ' + Math.round(durMs) + 'ms مراقبة · CPU throttle ×' + CPU);
  console.log('─'.repeat(86));
  for (const r of rows) {
    if (r.pct < 0.4) continue;
    console.log(String(r.ms).padStart(6) + 'ms  ' + r.pct.toFixed(1).padStart(5) + '%  ' + r.name);
  }
  console.log('─'.repeat(86));

  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
