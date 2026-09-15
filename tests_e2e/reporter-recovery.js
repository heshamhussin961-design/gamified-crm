/* ══════════════════════════════════════════════════════════════════
 *  error-reporter.js: ملف أساسي ماتحملش → الصفحة بتتعافى لوحدها
 * ══════════════════════════════════════════════════════════════════
 *
 *  ١٥ سبتمبر ٢٠٢٦: `01-config-supabase.js` اتقفل في نص التحميل، والشاشة
 *  وقفت عند موظف من غير رسالة، وديسكورد وصله ٤ إنذارات بالنتيجة.
 *
 *  بيشغّل متصفح حقيقي على صفحة صغيرة (مفيش سيرفر ولا حساب — كل الطلبات
 *  متردّ عليها من `page.route`) ويتأكد من:
 *    ١. أول فشل → إعادة تحميل تلقائية، ومفيش شريط
 *    ٢. فشل تاني خلال دقيقتين → شريط «تحديث الصفحة» + بلاغ page-dead واحد
 *    ٣. الأخطاء اللي بعد الفشل متعلّمة cascade
 *    ٤. فشل ملف مش أساسي (صورة/قاموس) → ولا إعادة تحميل ولا شريط
 *    ٥. (self-test) لو الملف الأساسي اتحمّل عادي → ولا حاجة من دول
 *
 *  node tests_e2e/reporter-recovery.js     (E2E_CHANNEL=chrome لو مفيش Edge)
 * ══════════════════════════════════════════════════════════════════ */
'use strict';
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright-core');

const ORIGIN = 'https://reporter.test';
const REPORTER = fs.readFileSync(path.join(__dirname, '..', 'static', 'js', 'error-reporter.js'), 'utf8');

function html(scripts) {
  return '<!doctype html><html><head><meta charset="utf-8">'
    + '<script src="/static/js/error-reporter.js"></script>'
    + scripts.map((s) => `<script src="${s}"></script>`).join('')
    + '</head><body><h1>test</h1></body></html>';
}

async function scenario(browser, { scripts, missing, loads = 1 }) {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  const logs = [];
  let navigations = 0;
  page.on('framenavigated', (f) => { if (f === page.mainFrame()) navigations++; });
  await page.route('**/*', (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === '/api/_clientlog') {
      logs.push(JSON.parse(route.request().postData() || '{}'));
      return route.fulfill({ status: 204, body: '' });
    }
    if (url.pathname === '/page') return route.fulfill({ contentType: 'text/html', body: html(scripts) });
    if (url.pathname === '/static/js/error-reporter.js') return route.fulfill({ contentType: 'text/javascript', body: REPORTER });
    if (missing.includes(url.pathname)) return route.abort('connectionreset');
    if (url.pathname === '/static/js/app/02-uses-dollar.js') {
      return route.fulfill({ contentType: 'text/javascript', body: '$("#x");' });
    }
    return route.fulfill({ contentType: 'text/javascript', body: 'window.$ = function(){};' });
  });
  await page.goto(ORIGIN + '/page');
  await page.waitForTimeout(1500);
  const banner = await page.$('#er-dead-banner');
  const out = { navigations, logs, banner: !!banner };
  await ctx.close();
  return out;
}

(async () => {
  const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL || 'msedge', headless: true });
  const failures = [];
  const check = (name, cond, detail) => {
    console.log((cond ? '  ✅ ' : '  ❌ ') + name);
    if (!cond) failures.push(name + ' — ' + JSON.stringify(detail));
  };

  // ١+٢+٣: الملف الأساسي بيفشل دايمًا → reload مرة، وبعدها شريط
  const dead = await scenario(browser, {
    scripts: ['/static/js/app/01-config.js', '/static/js/app/02-uses-dollar.js'],
    missing: ['/static/js/app/01-config.js'],
  });
  check('فشل أساسي → الصفحة عادت تحميل نفسها مرة واحدة', dead.navigations === 2, dead.navigations);
  check('الفشل التاني → شريط «تحديث الصفحة» ظاهر', dead.banner, dead);
  const deadReports = dead.logs.filter((l) => l.kind === 'page-dead');
  check('بلاغ page-dead واحد بس بالملف السبب',
    deadReports.length === 1 && /01-config/.test(deadReports[0].source), deadReports);
  const errs = dead.logs.filter((l) => l.kind === 'error');
  check('أخطاء «$ is not defined» اللي بعده متعلّمة cascade',
    errs.length >= 1 && errs.every((l) => l.cascade === true), errs);

  // ٤: ملف مش أساسي
  const minor = await scenario(browser, {
    scripts: ['/static/js/i18n-dict-extra.js'],
    missing: ['/static/js/i18n-dict-extra.js'],
  });
  check('فشل ملف مش أساسي → ولا reload ولا شريط', minor.navigations === 1 && !minor.banner, minor);

  // ٥: self-test — كل حاجة اتحمّلت
  const ok = await scenario(browser, {
    scripts: ['/static/js/app/01-config.js', '/static/js/app/02-uses-dollar.js'],
    missing: [],
  });
  check('(self-test) تحميل سليم → مفيش reload ولا شريط ولا page-dead',
    ok.navigations === 1 && !ok.banner && !ok.logs.some((l) => l.kind === 'page-dead'), ok);

  await browser.close();
  if (failures.length) {
    console.error('\n' + failures.join('\n'));
    process.exit(1);
  }
  console.log('\nكله تمام');
})().catch((e) => { console.error(e); process.exit(1); });
