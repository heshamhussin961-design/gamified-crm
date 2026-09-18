#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  الشاشة ثابتة والداتا بتتحرك — العقارات والليدز
 * ══════════════════════════════════════════════════════════════════
 *
 *  ⚠️ **ليه الاختبار ده موجود**
 *
 *  ١٨ سبتمبر ٢٠٢٦: العقارات كانت «بتختفي وترجع» مع كل تحديث خلفي
 *  (كل ٤٥ ثانية). كان فيه حارس مكتوب ضد ده بالظبط في silent-refresh.js
 *  — والحارس **ماكانش بيشتغل خالص**، ومحدش عرف لأن مفيش حاجة كانت
 *  بتقيسه. الشاشة كانت بتترسم من الأول والحارس فاكر نفسه شغّال.
 *
 *  فالاختبار ده بيقيس الحاجة نفسها مش الكود: بيعلّم كل كارت بعلامة
 *  على **العنصر** (خاصية JS مش attribute)، يشغّل تحديث خلفي بنفس طريقة
 *  النظام، ويعدّ كام كارت لسه هو نفس العنصر. عنصر جديد = الصورة
 *  اتحمّلت من الأول = رعشة.
 *
 *  بيسأل:
 *    ١. تحديث من غير تغيير ← صفر كارت اتعاد إنشاؤه؟
 *    ٢. المستخدم في صفحة ٢ ← التحديث سابه في صفحة ٢؟
 *    ٣. عقار جديد نزل ← اتضاف كارت **واحد** والباقي زي ما هو؟
 *    ٤. الليدز (الحارس العام) ← التحديث من غير تغيير سايب الصفوف؟
 *
 *  ⚠️ مابيكتبش في القاعدة: «العقار الجديد» بيتحط في الذاكرة بس.
 *
 *      node tests_e2e/listings-stable.js     (بيقرا .env.e2e)
 * ══════════════════════════════════════════════════════════════════ */
'use strict';
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright-core');

try {
  for (const line of fs.readFileSync(path.join(__dirname, '..', '.env.e2e'), 'utf8').split('\n')) {
    const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/);
    if (m && !process.env[m[1]]) process.env[m[1]] = m[2].replace(/^["']|["']$/g, '');
  }
} catch (e) { /* ممكن تيجي من البيئة */ }

const URL = process.env.E2E_URL || 'https://al-saeb-crm.online';
const G = '\x1b[32m', R = '\x1b[31m', D = '\x1b[2m', B = '\x1b[1m', X = '\x1b[0m';
const res = [];
const ok = (t, e) => { res.push(1); console.log('  ' + G + '✓' + X + ' ' + t + (e ? D + '  — ' + e + X : '')); };
const bad = (t, e) => { res.push(0); console.log('  ' + R + '✗' + X + ' ' + t + (e ? D + '  — ' + e + X : '')); };

(async () => {
  const b = await chromium.launch({ channel: process.env.E2E_CHANNEL || 'msedge', headless: true });
  const p = await (await b.newContext({ viewport: { width: 1500, height: 950 } })).newPage();
  const errors = [];
  p.on('pageerror', (e) => errors.push(String(e.message || e)));

  await p.addInitScript(() => { try { localStorage.setItem('ob_admin_done', '1'); } catch (e) {} });
  await p.goto(URL + '/admin', { waitUntil: 'domcontentloaded' });
  await p.waitForSelector('input[type=email]', { timeout: 30000 });
  await p.fill('input[type=email]', process.env.E2E_EMAIL);
  await p.fill('input[type=password]', process.env.E2E_PASSWORD);
  await p.click('button[type=submit]');
  await p.waitForFunction(() => { const v = document.getElementById('app-view'); return v && !v.classList.contains('hidden'); }, { timeout: 45000 });
  await p.waitForTimeout(2500);

  // ⚠️ E2E_SELFTEST=1: بيرجّع السلوك القديم بالظبط (الشبكة بتترسم كلها،
  // والحارس العام مقفول) ولازم فحوص ١ و٣ و٤ **تقع**. لو عدّت، يبقى
  // الاختبار أعمى ومش بيقيس حاجة.
  if (process.env.E2E_SELFTEST) {
    await p.evaluate(() => {
      const f = document.createElement('iframe');
      document.body.appendChild(f);
      const native = Object.getOwnPropertyDescriptor(f.contentWindow.Element.prototype, 'innerHTML');
      Object.defineProperty(Element.prototype, 'innerHTML', native);
      f.remove();
      window.renderListingsGrid = function (ls) {
        const g = document.getElementById('listings-grid');
        g.innerHTML = ls.map((l, i) => '<div class="bh-card" data-i="' + i + '">' + (l.title || '') + '</div>').join('');
      };
    });
    console.log(D + '  (وضع الاختبار الذاتي: السلوك القديم متفعّل — المفروض يقع)' + X);
  }

  // نفس اللي بيعمله _startAutoRefresh بالظبط
  const bg = (fn) => p.evaluate(async (fn) => {
    window.__silentRefresh = true;
    try { await window[fn](); } finally { window.__silentRefresh = false; }
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  }, fn);

  console.log(B + '\n١) العقارات: تحديث خلفي من غير تغيير' + X);
  await p.evaluate(() => navigate('listings'));
  await p.waitForFunction(() => document.querySelectorAll('#listings-grid .bh-card').length > 0, { timeout: 30000 });
  await p.waitForTimeout(1500);
  const tag = () => p.evaluate(() => {
    const cards = [...document.querySelectorAll('#listings-grid .bh-card')];
    cards.forEach((c, i) => { c.__probe = 'p' + i; });
    return cards.length;
  });
  const kept = () => p.evaluate(() => {
    const cards = [...document.querySelectorAll('#listings-grid .bh-card')];
    return { total: cards.length, same: cards.filter((c) => c.__probe).length };
  });
  const n = await tag();
  await bg('loadListings');
  const k = await kept();
  (k.same === n && k.total === n)
    ? ok('كل الكروت فضلت نفس العناصر — ولا صورة اتحمّلت تاني', k.same + '/' + n)
    : bad('كروت اتعاد إنشاؤها في تحديث من غير أي تغيير', 'فضل ' + k.same + ' من ' + n);

  console.log(B + '\n٢) الصفحة ٢ بتفضل الصفحة ٢' + X);
  const hasP2 = await p.evaluate(() => {
    const btn = [...document.querySelectorAll('.rd-pager .rd-pg-btn')].find((x) => x.textContent.trim() === '2');
    if (!btn) return false;
    btn.click();
    return true;
  });
  if (!hasP2) {
    ok('أقل من ٢٠ عقار — مفيش صفحة ٢ هنا', 'اتخطّى');
  } else {
    await p.waitForTimeout(300);
    await bg('loadListings');
    await p.waitForTimeout(300);
    const pg = await p.evaluate(() => (document.querySelector('.rd-pager .rd-pg-btn.active') || {}).textContent);
    String(pg).trim() === '2' ? ok('التحديث الخلفي ساب المستخدم في صفحة ٢') : bad('التحديث رجّع المستخدم لصفحة', pg);
    await p.evaluate(() => {
      const b1 = [...document.querySelectorAll('.rd-pager .rd-pg-btn')].find((x) => x.textContent.trim() === '1');
      if (b1) b1.click();
    });
  }

  console.log(B + '\n٣) عقار جديد نزل' + X);
  await tag();
  const added = await p.evaluate(async () => {
    const all = window._listingsAll || [];
    const fresh = Object.assign({}, all[0], { id: 'e2e-fresh-' + Date.now(), title: 'E2E عقار جديد', price: 1 });
    fresh.features = Object.assign({}, fresh.features || {}, { title_ar: 'E2E عقار جديد' });
    const realApi = window.api;
    // المرة الجاية اللي الشاشة تسأل فيها، يرجع عقار زيادة — في الذاكرة بس
    window.api = async (u, o) => {
      const r = await realApi(u, o);
      if (String(u).startsWith('/api/listings')) r.listings = [fresh].concat(r.listings || []);
      return r;
    };
    window.__silentRefresh = true;
    try { await loadListings(); } finally { window.__silentRefresh = false; window.api = realApi; }
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
    const cards = [...document.querySelectorAll('#listings-grid .bh-card')];
    return {
      total: cards.length,
      fresh: cards.filter((c) => !c.__probe).length,
      hasNew: cards.some((c) => (c.textContent || '').includes('E2E عقار جديد')),
    };
  });
  (added.fresh === 1 && added.hasNew)
    ? ok('اتضاف كارت واحد بس، والباقي ماتلمسش', 'جديد ' + added.fresh + ' من ' + added.total)
    : bad('الكروت اتعاد رسمها مع العقار الجديد', 'عناصر جديدة ' + added.fresh + ' من ' + added.total + ' · الجديد ظاهر: ' + added.hasNew);
  await bg('loadListings');   // يرجّع الشاشة زي ما كانت

  console.log(B + '\n٤) الليدز: الحارس العام' + X);
  await p.evaluate(() => navigate('leads'));
  await p.waitForFunction(() => document.querySelectorAll('#leads-body tr').length > 1, { timeout: 30000 });
  await p.waitForTimeout(1500);
  const ln = await p.evaluate(() => {
    const rows = [...document.querySelectorAll('#leads-body tr')];
    rows.forEach((r) => { r.__probe = 1; });
    return rows.length;
  });
  await bg('loadLeads');
  const lk = await p.evaluate(() => {
    const rows = [...document.querySelectorAll('#leads-body tr')];
    return { total: rows.length, same: rows.filter((r) => r.__probe).length };
  });
  (lk.same === ln && lk.total === ln)
    ? ok('صفوف الليدز فضلت نفس العناصر', lk.same + '/' + ln)
    : bad('صفوف الليدز اتعاد رسمها من غير تغيير', 'فضل ' + lk.same + ' من ' + ln);

  console.log(B + '\n٥) نظافة' + X);
  errors.length ? bad('أخطاء في الصفحة', errors.slice(0, 3).join(' | ')) : ok('مفيش أخطاء في الصفحة');

  await b.close();
  const f = res.filter((x) => !x).length;
  console.log('\n' + (f ? R + B + '✗ ' + f + ' فحص وقع' : G + B + '✓ ' + res.length + ' فحص — الشاشة ثابتة') + X);
  process.exit(f ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
