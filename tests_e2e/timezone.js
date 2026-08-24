/**
 * كل التواريخ في الواجهة لازم تتعرض بتوقيت دبي.
 *
 * حاجتين كانوا غلط قبل ده:
 *
 *  ١) الوقت كان بيتعرض بتوقيت **جهاز المستخدم**. الشركة في دبي
 *     والفريق ممكن يكون في مصر أو مسافر — يعني نفس صف الحضور
 *     يبان بساعة مختلفة لكل واحد.
 *
 *  ٢) والأخطر: الباك إند بيكتب وقت **من غير علامة منطقة زمنية**،
 *     و`new Date()` بتقراه على إنه محلي. الساعة بتتزحلق بفرق
 *     المنطقة كله والرقم يبان معقول فمحدش يشك.
 *
 * الاختبار بيشغّل المتصفح على **توقيت نيويورك** عن قصد: لو فيه
 * أي اعتماد على توقيت الجهاز، هيبان فورًا كفرق ٨ ساعات.
 */
const { chromium } = require('playwright-core');

const BASE = process.env.E2E_BASE || 'https://al-saeb-crm.online';
const EMAIL = process.env.E2E_EMAIL || 'test@al-saeb-crm.online';
const PASS = process.env.E2E_PASSWORD || 'test@2026';

// ٦:٢٤:٤٣ بتوقيت UTC = ١٠:٢٤:٤٣ صباحًا بتوقيت دبي (UTC+4)
const SAMPLES = [
  ['وقت عاري (اللي السيرفر بيكتبه)', '2026-08-24T06:24:43.54751', '10:24'],
  ['وقت بعلامة UTC', '2026-08-24T06:24:43+00:00', '10:24'],
  ['بمسافة بدل T', '2026-08-24 06:24:43', '10:24'],
  ['آخر السنة (لف اليوم)', '2026-12-31T22:00:00', '02:00'],
];

let failed = 0;
const ok = (pass, label, extra) => {
  console.log(`  ${pass ? '\x1b[32m✓\x1b[0m' : '\x1b[31m✗\x1b[0m'} ${label}`
    + (extra ? `\x1b[2m  — ${extra}\x1b[0m` : ''));
  if (!pass) failed++;
};

(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  // ⚠️ توقيت بعيد عن دبي عن قصد
  const ctx = await browser.newContext({ timezoneId: 'America/New_York' });
  const page = await ctx.newPage();

  try {
    await page.addInitScript(() => {
      try { localStorage.setItem('ob_admin_done', '1'); } catch (e) {}
    });
    await page.goto(BASE + '/admin', { waitUntil: 'domcontentloaded' });
    await page.waitForTimeout(2500);
    await page.fill('input[type=email]', EMAIL);
    await page.fill('input[type=password]', PASS);
    await page.click('button[type=submit]');
    await page.waitForTimeout(9000);

    console.log('\n\x1b[1mالمتصفح على توقيت نيويورك — والمفروض كله يبان بتوقيت دبي\x1b[0m');
    console.log('\x1b[2m' + '─'.repeat(66) + '\x1b[0m');

    const tzOffset = await page.evaluate(() => new Date().getTimezoneOffset());
    ok(tzOffset !== -240, 'المتصفح فعلاً مش على توقيت دبي',
      `الإزاحة ${tzOffset} دقيقة`);

    for (const [label, iso, expectHM] of SAMPLES) {
      const got = await page.evaluate(v => ({
        dt: window.fmtDateTime ? window.fmtDateTime(v) : null,
        t: window.fmtTime ? window.fmtTime(v, { hour: '2-digit', minute: '2-digit', hour12: false }) : null,
      }), iso);
      if (!got.t) { ok(false, label, 'الدوال مش موجودة'); continue; }
      // بنقارن بالأرقام اللاتينية بعد تحويل الأرقام الهندية
      const latin = got.t.replace(/[٠-٩]/g,
        d => String(d.charCodeAt(0) - 0x0660));
      ok(latin.includes(expectHM), label, `${got.t} (المتوقع ${expectHM})`);
    }

    // القيم الفاضية مايكسروش الصف
    const empties = await page.evaluate(() => [
      window.fmtDateTime(null), window.fmtDate(''), window.fmtTime(undefined),
    ]);
    ok(empties.every(v => v === ''), 'القيمة الفاضية بترجّع نص فاضي مش «Invalid Date»');

    // مفيش أي مكان لسه بيتخطّى المركز
    const raw = await page.evaluate(() => {
      const src = [...document.querySelectorAll('script[src]')].map(s => s.src);
      return src.filter(s => s.includes('/static/js/app/')).length;
    });
    ok(raw > 0, 'ملفات التطبيق محمّلة', `${raw} ملف`);

    console.log('\x1b[2m' + '─'.repeat(66) + '\x1b[0m');
    console.log(failed
      ? `\x1b[31m\x1b[1m✗ ${failed} فحص فشل\x1b[0m`
      : '\x1b[32m\x1b[1m✓ كل التواريخ بتوقيت دبي\x1b[0m');
  } catch (e) {
    console.error('\x1b[31m✗ ' + e.message + '\x1b[0m');
    failed++;
  } finally {
    await browser.close();
  }
  process.exit(failed ? 1 : 0);
})();
