/* ══════════════════════════════════════════════════════════════════
 *  تذبذب قياس القفلة — «الرقم ده حقيقي ولا صدفة؟»
 * ══════════════════════════════════════════════════════════════════
 *
 *  ⚠️ ليه الأداة دي موجودة:
 *
 *  `smoke.js` بيقيس **أطول قفلة واحدة** بعدّاد كل ١٠٠ملي. المقياس
 *  ده حسّاس جدًا لأي حاجة لمرة واحدة: جمع قمامة، رد شبكة بيوصل في
 *  لحظة الرسم، أو السيرفر مشغول. يعني قراءة واحدة **مش** كافية
 *  عشان تقول إن الأداء اتحسّن أو اتدهور.
 *
 *  حصل فعلاً: نفس البناء قرا ١٥٧٧ملي مرة و٢٠٤٦ملي مرة تانية، وبينهم
 *  تحسين مقاس بالبروفايل بنسبة ٥٥٪. الفرق كان تذبذب مش تدهور.
 *
 *  الأداة دي بتعيد القياس كذا مرة وبتطلّع الوسيط والمدى — عشان
 *  القرار يبقى على توزيع مش على عيّنة واحدة.
 *
 *  التشغيل:
 *      node tests_e2e/stall-spread.js leads 5
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright-core');

const URL = process.env.E2E_URL || 'https://al-saeb-crm.online';
const SCREEN = process.argv[2] || 'leads';
const RUNS = Number(process.argv[3] || 5);
const CPU = Number(process.env.E2E_CPU || 6);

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
  if (!email || !pass) { console.error('محتاج E2E_EMAIL و E2E_PASSWORD'); process.exit(2); }

  const browser = await chromium.launch({
    channel: process.env.E2E_CHANNEL || 'msedge', headless: true,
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

  const readings = [];
  for (let i = 0; i < RUNS; i++) {
    // نرجع للداشبورد الأول عشان كل قياس يبدأ من نفس المكان
    await page.evaluate(() => { if (typeof navigate === 'function') navigate('dashboard'); });
    await page.waitForTimeout(1500);

    await page.evaluate(() => {
      window.__stalls = [];
      window.__last = performance.now();
      window.__t = setInterval(() => {
        const now = performance.now();
        const d = now - window.__last - 100;
        if (d > 250) window.__stalls.push(Math.round(d));
        window.__last = now;
      }, 100);
    });
    await page.evaluate((s) => { if (typeof navigate === 'function') navigate(s); }, SCREEN);
    await page.waitForTimeout(6000);
    const worst = await page.evaluate(() => {
      clearInterval(window.__t);
      return window.__stalls.length ? Math.max(...window.__stalls) : 0;
    });
    readings.push(worst);
    process.stdout.write('  قياس ' + (i + 1) + ': ' + worst + 'ms\n');
  }

  const sorted = readings.slice().sort((a, b) => a - b);
  const median = sorted[Math.floor(sorted.length / 2)];
  console.log('\nشاشة «' + SCREEN + '» · ' + RUNS + ' قياسات · CPU ×' + CPU);
  console.log('  الوسيط : ' + median + 'ms');
  console.log('  المدى  : ' + sorted[0] + 'ms → ' + sorted[sorted.length - 1] + 'ms');
  console.log('  الفرق  : ' + (sorted[sorted.length - 1] - sorted[0]) + 'ms');

  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
