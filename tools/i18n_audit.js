#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  فحص تغطية الترجمة — بيقيس اللي **المستخدم بيشوفه** فعلاً
 * ══════════════════════════════════════════════════════════════════
 *
 *  ليه بالمتصفح مش باستخراج ثابت: نص عربي كتير في الكود
 *  (تعليقات، رسائل لوج، فروع مابتترسمش) عمره ما بيوصل لعين
 *  المستخدم. الاستخراج الثابت بيطلّع آلاف الإنذارات الكاذبة.
 *  الحكم الوحيد الصادق: افتح الصفحة بالإنجليزي، وشوف فضل عربي
 *  في الـDOM ولا لأ.
 *
 *  بيجمع:
 *    · عُقد النص (nodeType 3) اللي لسه فيها حروف عربية
 *    · سمات placeholder / title / aria-label
 *    · نصوص <option>
 *  وبيطلّع JSON فيه كل نص فريد + الشاشة اللي ظهر فيها + عدد مراته.
 *
 *      node tools/i18n_audit.js                  # الإنتاج
 *      E2E_URL=http://localhost:5000 node tools/i18n_audit.js
 *      I18N_OUT=x.json node tools/i18n_audit.js
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright-core');

const URL = process.env.E2E_URL || 'https://al-saeb-crm.online';
const ROOT_SCRIPTS = path.join(__dirname, '..', 'scripts');
const OUT = process.env.I18N_OUT || path.join(ROOT_SCRIPTS, 'i18n_missing.json');
const HEADED = process.env.E2E_HEADED === '1';
const WAIT = Number(process.env.I18N_WAIT || 3500);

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

const SCREENS = [
  'dashboard', 'leads', 'lead-pool', 'offers', 'owners', 'listings',
  'offplan', 'developers', 'external-sales', 'archive', 'distribute',
  'accounts', 'transactions', 'ads', 'projects',
  'whatsapp', 'bot-chats', 'integrations',
  'team', 'attendance', 'leaderboard', 'partnerships',
  'kpi', 'staff-report', 'activity', 'audit',
  'my-account', 'weekly-report', 'master-report', 'reports-center',
  'client-versions',
];

const RESET = '\x1b[0m', RED = '\x1b[31m', GREEN = '\x1b[32m',
      DIM = '\x1b[2m', BOLD = '\x1b[1m', YEL = '\x1b[33m';

// الدالة اللي بتلقط العربي الفاضل. بتتنفّذ جوّه الصفحة.
function SCAN() {
  const AR = /[؀-ۿݐ-ݿ]/;
  const SKIP = { SCRIPT: 1, STYLE: 1, NOSCRIPT: 1, CODE: 1, PRE: 1 };
  const found = [];
  const norm = s => s.replace(/\s+/g, ' ').trim();

  // بيانات المستخدمين (أسماء عملاء، ملاحظات) عربي بطبيعتها ومش
  // المفروض تتترجم. بنتخطّى الحاويات المتعلّمة بيها.
  function isData(el) {
    for (let n = el; n && n !== document.body; n = n.parentElement) {
      if (n.hasAttribute && (n.hasAttribute('data-i18n-skip') ||
          (n.classList && n.classList.contains('user-content')))) return true;
    }
    return false;
  }

  // ⚠️ **مابنتخطّاش المخفي.** المودالز والتبويبات والقوايم المنسدلة
  // كلها موجودة في الـDOM ومخفية لحد ما المستخدم يفتحها — ولو
  // عدّيناها، الفحص بيقول «صفر» والمستخدم بيفتح المودال ويلاقيه
  // عربي. ده بالظبط اللي حصل في أول نسخة من الأداة دي.
  // بنسجّل الحالة عشان التقرير يفرّق، بس الاتنين بيتحاسبوا.
  function visible(el) {
    for (let n = el; n && n !== document.body; n = n.parentElement) {
      if (n.classList && n.classList.contains('hidden')) return false;
      const st = getComputedStyle(n);
      if (st.display === 'none' || st.visibility === 'hidden') return false;
    }
    return true;
  }

  // مسار مختصر للعنصر — بيقول جاي منين، عشان نعرف ده واجهة ولا بيانات
  function pathOf(el) {
    const parts = [];
    for (let n = el; n && n !== document.body && parts.length < 4; n = n.parentElement) {
      let s = n.tagName.toLowerCase();
      if (n.id) { parts.unshift(s + '#' + n.id); break; }
      const cls = (n.className && typeof n.className === 'string')
        ? n.className.trim().split(/\s+/).slice(0, 2).join('.') : '';
      if (cls) s += '.' + cls;
      parts.unshift(s);
    }
    return parts.join(' > ');
  }

  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walk.nextNode())) {
    const p = node.parentElement;
    if (!p || SKIP[p.nodeName]) continue;
    // ⚠️ حاجتين مختلفتين هنا، وخلطهم بيبوّظ الفحص في الاتجاهين:
    //   · **الحكم** بيتاخد على النص المعروض دلوقتي. لو مفيهوش عربي
    //     يبقى اتترجم خلاص — حتى لو الأصل كان عربي.
    //   · **المُبلَّغ عنه** هو الأصل (node.__ar). القواعد التجميلية
    //     (، → , و د.إ → AED) بتشتغل حتى لو باقي السطر عربي، فالنص
    //     المعروض مابيصلحش مفتاح قاموس — مش هيطابق الأصل أبدًا.
    const shown = norm(node.nodeValue || '');
    if (!shown || !AR.test(shown)) continue;
    const t = norm(node.__ar || shown);
    if (!t) continue;
    if (isData(p)) continue;
    found.push({ text: t, where: p.tagName.toLowerCase(), kind: 'text',
                 path: pathOf(p), hidden: !visible(p) });
  }

  ['placeholder', 'title', 'aria-label'].forEach(a => {
    document.querySelectorAll('[' + a + ']').forEach(el => {
      const v = norm(el.getAttribute(a) || '');
      if (!v || !AR.test(v)) return;
      if (isData(el)) return;
      found.push({ text: v, where: el.tagName.toLowerCase(), kind: a,
                   path: pathOf(el), hidden: !visible(el) });
    });
  });

  document.querySelectorAll('option').forEach(o => {
    const v = norm(o.textContent || '');
    if (v && AR.test(v) && !isData(o)) {
      found.push({ text: v, where: 'option', kind: 'option', path: pathOf(o) });
    }
  });

  return found;
}

(async () => {
  const { email, pass } = creds();
  if (!email || !pass) {
    console.error(RED + 'محتاج E2E_EMAIL و E2E_PASSWORD (في البيئة أو .env.e2e)' + RESET);
    process.exit(2);
  }

  const browser = await chromium.launch({
    channel: process.env.E2E_CHANNEL || 'msedge',
    headless: !HEADED,
  });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();

  // ندخل بالإنجليزي من أول لحظة — الوضع محفوظ في localStorage
  await page.addInitScript(() => {
    try {
      localStorage.setItem('ob_admin_done', '1');
      localStorage.setItem('alsaeb_lang', 'en');
    } catch (e) {}
  });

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

  const lang = await page.evaluate(() => localStorage.getItem('alsaeb_lang'));
  console.log(BOLD + 'فحص الترجمة — ' + URL + ' · الوضع: ' + lang + RESET);
  console.log(DIM + '─'.repeat(74) + RESET);
  if (lang !== 'en') {
    console.error(RED + 'الصفحة مش في الوضع الإنجليزي — الفحص ملوش معنى' + RESET);
    await browser.close(); process.exit(2);
  }

  const all = new Map();   // نص → { count, kinds:Set, screens:Set }
  function record(items, screen) {
    for (const it of items) {
      let e = all.get(it.text);
      if (!e) { e = { count: 0, kinds: new Set(), screens: new Set(), paths: new Set() }; all.set(it.text, e); }
      e.count++; e.kinds.add(it.kind); e.screens.add(screen);
      if (it.path) e.paths.add(it.path);
    }
  }

  // ─── فصل بيانات المستخدمين عن ثغرات الواجهة ───
  // الاستثناء بالمكان مش بالنص — أسماء العملاء بتتغيّر كل يوم،
  // والحاوية لأ. كده الفحص يفضل يمسك أي نص واجهة جديد.
  const allowPath = path.join(ROOT_SCRIPTS, 'i18n_data_allowlist.json');
  let ALLOW = [];
  if (fs.existsSync(allowPath)) {
    ALLOW = (JSON.parse(fs.readFileSync(allowPath, 'utf8')).paths || []);
  }
  const isAllowed = r => (r.paths || []).length > 0 &&
    r.paths.every(p => ALLOW.some(a => p.includes(a.match)));

  record(await page.evaluate(SCAN), '_shell');

  for (const screen of SCREENS) {
    const navOk = await page.evaluate(s => {
      try { navigate(s); return true; } catch (e) { return String(e.message || e); }
    }, screen);
    if (navOk !== true) {
      console.log(YEL + '  ⚠ ' + screen + ' — ما اتفتحتش: ' + navOk + RESET);
      continue;
    }
    await page.waitForTimeout(WAIT);
    const items = await page.evaluate(SCAN);
    record(items, screen);
    // ⚠️ التصنيف مابيتعملش هنا. نفس النص بيظهر مرة كعقدة نص (وليها
    // مسار) ومرة كسمة title (ومالهاش مسار)، فالحكم على الظهور
    // الواحد بيطلّع أرقام بتناقض الإجمالي. التصنيف بيتعمل مرة
    // واحدة بعد ما كل الشاشات تتجمّع، والجدول بيتطبع من هناك.
    console.log(DIM + '  · ' + screen.padEnd(18) +
      new Set(items.map(i => i.text)).size + ' نص عربي' + RESET);
  }

  const rows = [...all.entries()]
    .map(([text, e]) => ({
      text,
      count: e.count,
      kinds: [...e.kinds],
      screens: [...e.screens],
      paths: [...e.paths].slice(0, 3),
    }))
    .sort((a, b) => b.count - a.count);

  const gaps = rows.filter(r => !isAllowed(r));   // ثغرات واجهة — دي بتفشّل
  const data = rows.filter(r => isAllowed(r));    // بيانات مستخدمين — للعلم بس

  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, JSON.stringify({ gaps, data }, null, 2), 'utf8');

  console.log(DIM + '─'.repeat(74) + RESET);

  // جدول لكل شاشة — من التصنيف النهائي، فمجموعه بيطابق الإجمالي
  const perScreen = new Map();
  for (const r of rows) {
    for (const s of r.screens) {
      const e = perScreen.get(s) || { gaps: 0, data: 0 };
      if (isAllowed(r)) e.data++; else e.gaps++;
      perScreen.set(s, e);
    }
  }
  for (const s of ['_shell', ...SCREENS]) {
    const e = perScreen.get(s);
    if (!e) { console.log('  ' + GREEN + '✓' + RESET + ' ' + s.padEnd(18) + DIM + 'نضيفة' + RESET); continue; }
    const mark = e.gaps === 0 ? GREEN + '✓' : RED + '✗';
    console.log('  ' + mark + RESET + ' ' + s.padEnd(18) + DIM + e.gaps + ' ثغرة واجهة' +
      (e.data ? ' · ' + e.data + ' بيانات' : '') + RESET);
  }
  console.log(DIM + '─'.repeat(74) + RESET);
  console.log(DIM + data.length + ' نص بيانات مستخدمين (أسماء/ملفات/تصنيفات) — مالهاش ترجمة' + RESET);

  if (!gaps.length) {
    console.log(GREEN + BOLD + '✓ مفيش ولا حرف واجهة عربي — التغطية كاملة' + RESET);
  } else {
    console.log(RED + BOLD + '✗ ' + gaps.length + ' نص واجهة لسه مترجمش' + RESET);
    console.log(DIM + '  التفاصيل في ' + path.relative(process.cwd(), OUT) + RESET);
    for (const r of gaps.slice(0, 25)) {
      console.log('   ' + String(r.count).padStart(4) + '×  ' +
        r.text.slice(0, 56) + '   ' + DIM + '[' + r.screens.slice(0, 3).join(',') + ']' + RESET);
    }
    if (gaps.length > 25) console.log(DIM + '   … و' + (gaps.length - 25) + ' غيرهم' + RESET);
    console.log(DIM + '  لو واحد منهم بيانات مستخدم، زوّد مساره في ' +
      'scripts/i18n_data_allowlist.json' + RESET);
  }

  await browser.close();
  process.exit(gaps.length ? 1 : 0);
})().catch(e => { console.error(RED + (e && e.stack || e) + RESET); process.exit(2); });
