#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  فحص الصفحات اللي بره /admin
 * ══════════════════════════════════════════════════════════════════
 *
 *  smoke.js بيغطّي شاشات الـSPA جوّه /admin. الصفحات دي كانت بره
 *  كل حارس: `/map` و`/skills` و`/world` و`/offer` و`/privacy`.
 *  ٤٩ معالج inline كانوا عايشين فيها تحت CSP متساهل — نفس عيلة
 *  الزرار الميت، من غير أي حاجة بتشوفها.
 *
 *  أول مرة اتشغّل الفحص ده مسك عطلين حقيقيين في /world:
 *    · مباني اللعبة بتطلع **بغير خامات** — connect-src ناقصه
 *      `blob:` فالمتصفح بيرفض تحميل التكستشرات.
 *    · «🎊 ترقيت للمستوى» كاذبة في كل فتحة + TypeError وراها.
 *
 *  ─── اللي بيتفحص على كل صفحة ───
 *   ١. بتتحمّل وبترسم محتوى.
 *   ٢. مفيش استثناء ولا خطأ كونسول.
 *   ٣. مفيش مخالفة CSP **مفروضة** (تقارير المراقبة والستايل بره).
 *   ٤. مفيش سمة inline في الـDOM.
 *   ٥. مفيش معالج مفوّض ميت.
 *
 *  التشغيل:  npm run test:pages
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright-core');

const URL = process.env.E2E_URL || 'https://al-saeb-crm.online';
const NL = '\n';
const RESET = '\x1b[0m', RED = '\x1b[31m', GREEN = '\x1b[32m', DIM = '\x1b[2m', BOLD = '\x1b[1m';

// `/landing` مش هنا: مطفية بـLANDING_ENABLED وبترجّع 404 عن قصد.
// لو اتفتحت تاني، ضيفها — القالب اتنضّف خلاص وجاهز.
const PAGES = [
  { path: '/map', name: 'خريطة المدينة', min: 500 },
  { path: '/skills', name: 'شجرة المهارات', min: 90 },
  { path: '/world', name: 'اللعبة ثلاثية الأبعاد', min: 200 },
  { path: '/privacy', name: 'سياسة الخصوصية', min: 500 },
];

const INLINE_ATTRS = ['onclick', 'onchange', 'oninput', 'onsubmit', 'onload',
  'onkeydown', 'onkeyup', 'ondblclick'];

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
    console.error(RED + 'محتاج E2E_EMAIL و E2E_PASSWORD (في البيئة أو .env.e2e)' + RESET);
    process.exit(2);
  }

  const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL || 'msedge', headless: true });

  // بعض الصفحات بتحوّل على /admin من غير جلسة — بنسجّل دخول مرة
  // وناخد الحالة، عشان نقيس الصفحة نفسها مش شاشة الدخول.
  const setup = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await require('./candidate-assets.cjs').candidateAssets(setup, URL);
  const sp = await setup.newPage();
  await sp.addInitScript(() => { try { localStorage.setItem('ob_admin_done', '1'); } catch (e) {} });
  await sp.goto(URL + '/admin?old=1', { waitUntil: 'domcontentloaded' });
  await sp.waitForSelector('input[type=email]', { timeout: 30000 });
  await sp.fill('input[type=email]', email);
  await sp.fill('input[type=password]', pass);
  await sp.click('button[type=submit]');
  await sp.waitForFunction(() => {
    const v = document.getElementById('app-view');
    return v && !v.classList.contains('hidden');
  }, { timeout: 40000 });
  const state = await setup.storageState();
  await setup.close();

  console.log(BOLD + 'فحص الصفحات اللي بره /admin — ' + URL + RESET);
  console.log(DIM + '─'.repeat(70) + RESET);

  let bad = 0;
  for (const pg of PAGES) {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, storageState: state });
    await require('./candidate-assets.cjs').candidateAssets(ctx, URL);
    const p = await ctx.newPage();
    const errs = [], csp = [];

    p.on('pageerror', e => errs.push('استثناء: ' + e.message.split(NL)[0].slice(0, 110)));
    p.on('console', m => {
      const t = m.text();
      if (/Content Security Policy|Refused to (execute|apply|load|connect)/i.test(t)) {
        // [Report Only] = سياسة مراقبة، مابتمنعش حاجة. و`style-src`
        // بره نطاق الحرّاس دي (بنتكلم عن السكربت والاتصالات).
        if (!/Report.?Only/i.test(t) && !/style-src/i.test(t)) csp.push(t.slice(0, 120));
        return;
      }
      if (m.type() === 'error' && !/favicon|csp-report|\b(401|403)\b/.test(t)) {
        errs.push('كونسول: ' + t.slice(0, 110));
      }
    });

    try {
      await p.goto(URL + pg.path, { waitUntil: 'domcontentloaded', timeout: 40000 });
      await p.waitForTimeout(6000);
    } catch (e) {
      errs.push('التحميل فشل: ' + String(e.message).slice(0, 80));
    }

    const info = await p.evaluate(attrs => {
      const inline = attrs.reduce((n, a) => n + document.querySelectorAll('[' + a + ']').length, 0);
      const H = window.__H || {};
      const nodes = [...document.querySelectorAll(
        '[data-h-click],[data-h-change],[data-h-input],[data-h-submit],[data-h-keydown]')];
      const dead = nodes.filter(el => [...el.attributes]
        .some(a => a.name.indexOf('data-h-') === 0 && !H[a.value])).length;
      return {
        chars: document.body.innerText.replace(/\s+/g, ' ').trim().length,
        inline, dead, delegated: nodes.length,
      };
    }, INLINE_ATTRS).catch(() => ({ chars: 0, inline: -1, dead: -1, delegated: -1 }));

    const problems = [];
    if (info.chars < pg.min) problems.push('رسمت ' + info.chars + ' حرف بس (المتوقع ≥ ' + pg.min + ')');
    if (info.inline) problems.push(info.inline + ' سمة inline في الـDOM — ممنوعة بالـCSP');
    if (info.dead) problems.push(info.dead + ' معالج مفوّض ميت');
    csp.forEach(c => problems.push('CSP: ' + c));
    errs.forEach(e => problems.push(e));

    if (problems.length) bad++;
    console.log((problems.length ? RED + '✗' : GREEN + '✓') + RESET + ' ' +
      (pg.path + ' · ' + pg.name).padEnd(34) + DIM +
      String(info.chars).padStart(5) + ' حرف · مفوّض ' + String(info.delegated).padStart(3) + RESET);
    problems.slice(0, 4).forEach(x => console.log('    ' + RED + x + RESET));
    await ctx.close();
  }

  await browser.close();
  console.log(DIM + '─'.repeat(70) + RESET);
  if (bad) { console.log(RED + BOLD + '✗ ' + bad + ' صفحة فيها مشكلة' + RESET); process.exit(1); }
  console.log(GREEN + BOLD + '✓ ' + PAGES.length + ' صفحة — كلها نضيفة' + RESET);
  process.exit(0);
})().catch(e => {
  console.error(RED + 'الفحص نفسه وقع: ' + (e && e.message) + RESET);
  process.exit(2);
});
