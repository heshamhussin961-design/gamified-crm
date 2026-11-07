/* ══════════════════════════════════════════════════════════════════
 *  كنس الأزرار — كل زرار في النظام يتضغط فعلاً
 * ══════════════════════════════════════════════════════════════════
 *
 *  `smoke.js` بيتأكد إن كل عنصر عليه `data-h-click` له دالة في
 *  الجدول. ده بيمسك «الزرار الميت» — بس مابيمسكش الزرار اللي
 *  **بيتضغط ويرمي**. الدالة موجودة، ومكتوب فيها غلط.
 *
 *  الملف ده بيضغط كل زرار فعليًا ويشوف لو رمى.
 *
 *  ─── الأمان: ليه ده مش خطر على الداتا ───
 *
 *  الفحص بيشتغل على **الإنتاج**، وفيه أزرار حذف حقيقية. عشان كده
 *  كل طلب شبكة **مغيّر** (POST/PUT/PATCH/DELETE) بيتقفل على مستوى
 *  المتصفح قبل ما يخرج أصلاً — بيترد عليه برد وهمي.
 *
 *  يعني الزرار بيتنفّذ، والكود بيجري، والأخطاء بتتقط — والسيرفر
 *  مايشوفش ولا طلب واحد بيغيّر حاجة.
 *
 *  ⚠️ لو حد شال القفل ده، الفحص بيبقى بيمسح داتا الفريق. متشلوش.
 *
 *  ─── والتنقّل كمان مقفول ───
 *
 *  زرار «خروج» أو أي رابط بيخرج من `/admin` بيوقّف الكنس. القفل
 *  بيخلّي الصفحة تفضل مكانها.
 *
 *  التشغيل:
 *      node tests_e2e/buttons.js
 *      node tests_e2e/buttons.js leads          # شاشة واحدة
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright-core');

const URL = process.env.E2E_URL || 'https://al-saeb-crm.online';
const ONLY = process.argv[2] || null;
const CPU = Number(process.env.E2E_CPU || 1);
const PER_CLICK_MS = Number(process.env.E2E_CLICK_WAIT || 220);

// evaluate() has no default timeout. A frozen handler must fail with its name,
// not leave the release gate running indefinitely.
async function bounded(promise, label) {
  let timer;
  try {
    return await Promise.race([promise, new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error('Browser did not finish: ' + label)), 15000);
    })]);
  } finally { clearTimeout(timer); }
}

const RESET = '\x1b[0m', RED = '\x1b[31m', GREEN = '\x1b[32m',
      DIM = '\x1b[2m', BOLD = '\x1b[1m', YELLOW = '\x1b[33m';

const SCREENS = [
  'dashboard', 'leads', 'lead-pool', 'offers', 'owners', 'listings',
  'offplan', 'developers', 'external-sales', 'archive', 'distribute',
  'accounts', 'transactions', 'ads', 'projects',
  'whatsapp', 'bot-chats', 'integrations',
  'team', 'attendance', 'leaderboard', 'partnerships',
  'kpi', 'staff-report', 'activity', 'audit',
  'my-account',
  // ⚠️ شاشة الوكيل كانت **بره كل فحوصات المتصفح** — وهي
  // الشاشة الوحيدة اللي وراها موديل، يعني أكترهم عرضة
  // للأعطال وأقلهم تغطية.
  'agent-chat',
];

// أزرار مالهاش لازمة تتضغط: بتخرج من النظام أو بتفتح تاب برّه.
const SKIP_TEXT = ['خروج', 'logout', 'تسجيل الخروج'];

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
    channel: process.env.E2E_CHANNEL || 'msedge',
    headless: process.env.E2E_HEADED !== '1',
  });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await require('./candidate-assets.cjs').candidateAssets(ctx, URL);
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  if (CPU > 1) await cdp.send('Emulation.setCPUThrottlingRate', { rate: CPU });

  // ─── تسجيل الدخول (قبل القفل — محتاج POST حقيقي) ───
  await page.addInitScript(() => { try { localStorage.setItem('ob_admin_done', '1'); } catch (e) {} });
  await page.goto(URL + '/admin?old=1', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('input[type=email]', { timeout: 45000 });
  await page.fill('input[type=email]', email);
  await page.fill('input[type=password]', pass);
  await page.click('button[type=submit]');
  await page.waitForFunction(() => {
    const v = document.getElementById('app-view');
    return v && !v.classList.contains('hidden');
  }, { timeout: 60000 });
  await page.waitForTimeout(4000);

  const role = await page.evaluate(() => (typeof currentRole === 'function' ? currentRole() : '?'));

  // ══════════════════════════════════════════════════════════════
  //  🔒 القفل — من هنا ومفيش أي طلب بيغيّر حاجة بيخرج
  // ══════════════════════════════════════════════════════════════
  let blocked = 0;
  await page.route('**/*', async (route) => {
    const req = route.request();
    const m = req.method().toUpperCase();
    if (m === 'GET' || m === 'HEAD' || m === 'OPTIONS') return route.continue();
    blocked++;
    // رد وهمي على شكل رد النظام عشان الواجهة تكمل طبيعي
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        status: 'success', message: 'محجوب في الاختبار',
        data: {}, timestamp: new Date().toISOString(),
      }),
    });
  });

  // نوافذ التأكيد الأصلية — بنرفض دايمًا
  page.on('dialog', d => d.dismiss().catch(() => {}));

  // ─── تجميع الأخطاء ───
  let errors = [];
  page.on('pageerror', e => errors.push(String(e.message || e)));
  page.on('console', msg => {
    if (msg.type() === 'error') {
      const t = msg.text();
      // ضجيج معروف مالوش علاقة بالأزرار
      if (/favicon|net::ERR|Failed to load resource|manifest/i.test(t)) return;
      errors.push(t);
    }
  });

  console.log(BOLD + `كنس الأزرار — ${URL} · الدور: ${role}` + RESET);
  console.log(DIM + 'كل طلب مغيّر محجوب — الداتا مابتتلمسش' + RESET);
  console.log(DIM + '─'.repeat(74) + RESET);

  const screens = ONLY ? [ONLY] : SCREENS;
  const failures = [];
  let totalClicked = 0;

  for (const screen of screens) {
    console.log(DIM + 'Inspecting ' + screen + RESET);
    const ok = await bounded(page.evaluate(s => {
      try { navigate(s); return true; } catch (e) { return String(e.message || e); }
    }, screen), screen + ' navigation');
    if (ok !== true) { failures.push([screen, '—', 'ما اتفتحتش: ' + ok]); continue; }
    await page.waitForTimeout(2200);

    // بصمة كل زرار ظاهر في الشاشة الحالية
    const targets = await bounded(page.evaluate(({skip,screen}) => {
      const view = document.querySelector('.view:not(.hidden)');
      if (!view) return [];
      const out = [];
      const els = view.querySelectorAll(
        'button, [data-h-click], .btn, [role=button]');
      els.forEach((el, i) => {
        const r = el.getBoundingClientRect();
        if (!r.width || !r.height) return;                 // مخفي
        if (el.disabled) return;
        const label = (el.title || el.getAttribute('aria-label') ||
                       el.textContent || '').trim().slice(0, 34);
        if (skip.some(s => label.toLowerCase().includes(s.toLowerCase()))) return;
        // A reused numeric index selected hidden buttons from earlier screens.
        // Keep each target unique across the whole document.
        const idx = screen + '-' + i;
        el.setAttribute('data-btnsweep', idx);
        out.push({ idx, label: label || '(بدون نص)' });
      });
      return out;
    }, {skip:SKIP_TEXT,screen}), screen + ' button inventory');

    let screenErrors = 0;
    for (const t of targets) {
      if (screen === 'ads') console.log(DIM + 'ads button: ' + t.idx + ' ' + t.label + RESET);
      errors = [];
      try {
        await bounded(page.evaluate((i) => {
          const el = document.querySelector('[data-btnsweep="' + i + '"]');
          if (el && el.scrollIntoView) el.scrollIntoView({ block: 'center' });
          if (el) el.click();
        }, t.idx), screen + ': ' + t.label);
        totalClicked++;
        await page.waitForTimeout(PER_CLICK_MS);
      } catch (e) {
        errors.push('الضغط نفسه فشل: ' + String(e.message || e));
      }

      // اقفل أي نافذة اتفتحت عشان الزرار اللي بعده يبقى واصل
      await bounded(page.keyboard.press('Escape'), screen + ': ' + t.label + ' Escape cleanup');
      await bounded(page.evaluate(() => {
        document.querySelectorAll('.modal, [id$="-modal"], .cmdk-backdrop')
          .forEach(m => { try { m.classList.add('hidden'); } catch (e) {} });
      }), screen + ' modal cleanup');
      await page.waitForTimeout(60);

      if (errors.length) {
        screenErrors++;
        failures.push([screen, t.label, errors[0].slice(0, 120)]);
      }
    }

    const mark = screenErrors ? RED + '✗' + RESET : GREEN + '✓' + RESET;
    console.log(`${mark} ${screen.padEnd(16)} ${DIM}${String(targets.length).padStart(3)} زرار` +
      (screenErrors ? RED + ` · ${screenErrors} رمى` + RESET : '') + RESET);
  }

  console.log(DIM + '─'.repeat(74) + RESET);
  console.log(`${totalClicked} زرار اتضغط · ${blocked} طلب مغيّر اتحجب`);

  if (failures.length) {
    console.log(RED + BOLD + `\n✗ ${failures.length} زرار رمى خطأ:` + RESET);
    for (const [s, label, err] of failures.slice(0, 40)) {
      console.log(RED + `  [${s}] «${label}»` + RESET);
      console.log(DIM + `      ${err}` + RESET);
    }
    await browser.close();
    process.exit(1);
  }

  console.log(GREEN + BOLD + `\n✓ كل الأزرار اتضغطت — مفيش ولا خطأ` + RESET);
  await browser.close();
})().catch(e => { console.error(RED + 'الفحص نفسه وقع: ' + e.message + RESET); process.exit(1); });
