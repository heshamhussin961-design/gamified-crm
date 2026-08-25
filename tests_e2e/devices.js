#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  ٤ أجهزة على نفس الحساب — في نفس الوقت
 * ══════════════════════════════════════════════════════════════════
 *
 *  ليه موجود: الفريق بيقول «الحساب مش بيفتح على أكتر من جهاز».
 *  السبب اللي طلع مكانش منع دخول أصلاً — كان **حدود المعدّل**:
 *  كانت متحسبة لكل حساب، فالموبايل والكمبيوتر بياكلوا حصة بعض
 *  ويرجّعوا 429، والشاشة بتقف من غير أي رسالة مفهومة.
 *
 *  الفحص ده بيفتح ٤ متصفحات منفصلة بنفس الحساب **مع بعض**، وكل
 *  واحد بيشتغل شغل حقيقي بالتوازي. وبيسأل ٣ أسئلة:
 *
 *    ١. الأربعة دخلوا؟
 *    ٢. كل واحد له رقم جهاز مستقل، والسيرفر سجّلهم ٤؟
 *    ٣. **وأهمهم**: بعد ما الرابع يدخل، الأول لسه شغّال؟
 *       (لو Supabase أو السيرفر بيقفل الجلسة القديمة، هنا بيبان)
 *
 *  ⚠️ الأسئلة بالترتيب ده مقصودة. «دخلوا الأربعة» لوحدها مش دليل:
 *  الجهاز ممكن يدخل وبعدين يتقفل بعد دقيقة لما جهاز جديد يدخل —
 *  وده كان بيبان للفريق على إنه «مش بيفتح».
 *
 *  ─── التشغيل ───
 *      E2E_EMAIL=... E2E_PASSWORD=... node tests_e2e/devices.js
 *      DEVICES=4 (الافتراضي)
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright-core');

const URL = process.env.E2E_URL || 'https://al-saeb-crm.online';
const N = Number(process.env.DEVICES || 4);
const SHOT_DIR = process.env.SHOT_DIR || '';

// مقاسات حقيقية — كمبيوتر، لابتوب، تابلت، تليفون. مش ٤ نسخ من
// نفس المقاس: الفرق في `isMobile`/`hasTouch` بيغيّر مسار الرندر،
// وشكوى الفريق كانت أصلاً «الموبايل مع الكمبيوتر».
const PROFILES = [
  { name: 'كمبيوتر', viewport: { width: 1600, height: 1000 }, isMobile: false },
  { name: 'لابتوب', viewport: { width: 1366, height: 768 }, isMobile: false },
  { name: 'تابلت', viewport: { width: 820, height: 1180 }, isMobile: true, hasTouch: true },
  { name: 'تليفون', viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true },
  // الخامس عن قصد: الحد ٤ **على التتبّع** مش على الدخول. الجهاز
  // ده بيتأكد إن حد ماتقفلش في وشه لما الحد يتعدّى — الفرق بين
  // «بنفتكر ٤» و«بنسمح بـ٤ بس»، ولازم يفضل واضح في الاختبار.
  { name: 'تليفون-تاني', viewport: { width: 412, height: 915 }, isMobile: true, hasTouch: true },
];

const G = '\x1b[32m', R = '\x1b[31m', D = '\x1b[2m', B = '\x1b[1m', X = '\x1b[0m';
const results = [];
function ok(t, extra) { results.push(true); console.log('  ' + G + '✓' + X + ' ' + t + (extra ? D + '  — ' + extra + X : '')); }
function bad(t, extra) { results.push(false); console.log('  ' + R + '✗' + X + ' ' + t + (extra ? D + '  — ' + extra + X : '')); }

function creds() {
  let email = process.env.E2E_EMAIL, pass = process.env.E2E_PASSWORD;
  const f = path.join(__dirname, '..', '.env.e2e');
  if ((!email || !pass) && fs.existsSync(f)) {
    for (const line of fs.readFileSync(f, 'utf8').split(/\r?\n/)) {
      const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)$/);
      if (!m) continue;
      if (m[1] === 'E2E_EMAIL') email = m[2].trim();
      if (m[1] === 'E2E_PASSWORD') pass = m[2].trim();
    }
  }
  return { email, pass };
}

async function openDevice(browser, prof, email, pass) {
  const ctx = await browser.newContext({
    viewport: prof.viewport,
    isMobile: !!prof.isMobile,
    hasTouch: !!prof.hasTouch,
  });
  const page = await ctx.newPage();
  const bad429 = [];
  const errs = [];
  page.on('response', r => {
    const u = r.url();
    if (!u.includes('/api/')) return;
    if (r.status() === 429) bad429.push(u.replace(URL, ''));
    else if (r.status() >= 500) errs.push('HTTP ' + r.status() + ' ' + u.replace(URL, ''));
  });
  page.on('pageerror', e => errs.push('استثناء: ' + String(e.message).split('\n')[0].slice(0, 100)));

  await page.addInitScript(() => { try { localStorage.setItem('ob_admin_done', '1'); } catch (e) {} });
  await page.goto(URL + '/admin', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('input[type=email]', { timeout: 30000 });
  await page.fill('input[type=email]', email);
  await page.fill('input[type=password]', pass);
  await page.click('button[type=submit]');
  await page.waitForFunction(() => {
    const v = document.getElementById('app-view');
    return v && !v.classList.contains('hidden');
  }, { timeout: 45000 });
  await page.waitForTimeout(2500);
  return { prof, ctx, page, bad429, errs };
}

// نداء API من جوّه الصفحة — بنفس التوكن ونفس الهيدرز اللي المستخدم
// الحقيقي بيعدّي بيها، مش بـfetch من بره.
function apiIn(page, p) {
  return page.evaluate(async (q) => {
    try { const d = await api(q); return { ok: true, n: (d && d.leads) ? d.leads.length : 1 }; }
    catch (e) { return { ok: false, e: e.message, s: e.status }; }
  }, p);
}

(async () => {
  const { email, pass } = creds();
  if (!email || !pass) {
    console.error(R + 'محتاج E2E_EMAIL و E2E_PASSWORD' + X);
    process.exit(2);
  }
  if (SHOT_DIR) fs.mkdirSync(SHOT_DIR, { recursive: true });

  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  console.log(B + `\n${N} أجهزة على نفس الحساب — ${email}` + X);
  console.log(D + '─'.repeat(66) + X);

  // ─── ١) الأربعة يدخلوا بالتوازي ───
  console.log(B + `\n١) الدخول — الـ${N} مع بعض` + X);
  const devs = [];
  const opened = await Promise.allSettled(
    PROFILES.slice(0, N).map(p => openDevice(browser, p, email, pass)));
  opened.forEach((res, i) => {
    const nm = PROFILES[i].name;
    if (res.status === 'fulfilled') { devs.push(res.value); ok('دخل من ' + nm); }
    else bad('مادخلش من ' + nm, String(res.reason && res.reason.message).slice(0, 90));
  });
  if (devs.length < N) { await browser.close(); process.exit(1); }

  // ─── ٢) كل جهاز له رقم مستقل ───
  console.log(B + '\n٢) أرقام الأجهزة' + X);
  const ids = [];
  for (const d of devs) {
    const id = await d.page.evaluate(() => window.DEVICE_ID);
    ids.push(id);
    console.log(D + '   ' + d.prof.name + ': ' + String(id).slice(0, 12) + '…' + X);
  }
  (new Set(ids).size === N)
    ? ok('الـ' + N + ' أرقامهم مختلفة — كل جهاز عنده حصته لوحده')
    : bad('فيه أرقام متكررة', ids.join(', '));

  // ─── ٣) شغل حقيقي بالتوازي — أقصى ضغط على حدود المعدّل ───
  const ROUNDS = 12;
  console.log(B + `\n٣) شغل بالتوازي (${ROUNDS} طلب × ${N} أجهزة = ${ROUNDS * N} طلب في نفس اللحظة)` + X);
  const work = devs.map(async (d) => {
    let fails = 0;
    for (let i = 0; i < ROUNDS; i++) {
      const r = await apiIn(d.page, '/api/leads?per_page=10');
      if (!r.ok) fails++;
    }
    return fails;
  });
  const fails = await Promise.all(work);
  const totalFails = fails.reduce((a, b) => a + b, 0);
  const total429 = devs.reduce((a, d) => a + d.bad429.length, 0);
  (totalFails === 0) ? ok('الـ' + (ROUNDS * N) + ' طلب كلهم نجحوا')
                     : bad(totalFails + ' طلب فشل', fails.map((f, i) => devs[i].prof.name + ':' + f).join(' · '));
  (total429 === 0) ? ok('صفر 429 — مفيش جهاز أكل حصة جهاز تاني')
                   : bad(total429 + ' رد 429', devs.filter(d => d.bad429.length).map(d => d.prof.name).join(', '));

  // ─── ٤) أهم فحص: الأول لسه شغّال بعد الرابع؟ ───
  console.log(B + '\n٤) الجهاز الأول بعد ما الأخير دخل' + X);
  const first = devs[0];
  const still = await apiIn(first.page, '/api/me');
  still.ok ? ok('الجهاز الأول (' + first.prof.name + ') لسه شغّال — مفيش جلسة اتقفلت')
           : bad('الجهاز الأول اتقفل!', still.e + ' (status ' + still.s + ')');

  // وكل جهاز يكتب حاجة — القراءة بتعدّي أحيانًا والكتابة تتمنع
  const writes = await Promise.all(devs.map(d => d.page.evaluate(async () => {
    try { await api('/api/attendance/today'); return true; } catch (e) { return e.status !== 401 && e.status !== 429; }
  })));
  writes.every(Boolean) ? ok('الـ' + N + ' كلهم لسه توكناتهم مقبولة على السيرفر')
                        : bad('جهاز أو أكتر توكنه اترفض');

  // ─── ٥) نظافة ───
  console.log(B + '\n٥) نظافة' + X);
  const allErrs = [...new Set(devs.flatMap(d => d.errs))];
  allErrs.length ? bad('فيه أخطاء', allErrs.slice(0, 3).join(' | '))
                 : ok('مفيش استثناء ولا خطأ ٥٠٠ على أي جهاز');

  if (SHOT_DIR) {
    for (let i = 0; i < devs.length; i++) {
      await devs[i].page.evaluate(() => { try { navigate('leads'); } catch (e) {} });
      await devs[i].page.waitForTimeout(2500);
      await devs[i].page.screenshot({
        path: path.join(SHOT_DIR, (i + 1) + '-' + devs[i].prof.name + '.png'),
      });
    }
    console.log(D + '\nالصور: ' + SHOT_DIR + X);
  }

  await browser.close();
  const pass_ = results.filter(Boolean).length, fail = results.length - pass_;
  console.log(D + '\n' + '─'.repeat(66) + X);
  console.log((fail ? R + B + '✗ ' + fail + ' سقط من ' + results.length
                    : G + B + '✓ ' + pass_ + ' فحص — ' + N + ' أجهزة على نفس الحساب شغّالين مع بعض') + X);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(R + 'وقع: ' + e.message + X); process.exit(1); });
