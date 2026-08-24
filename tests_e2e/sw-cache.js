/**
 * الـservice worker لازم يمسح الكاش القديم لوحده بعد أي نشر.
 *
 * ⚠️ العطل اللي الاختبار ده بيمنع رجوعه:
 *
 * اسم الكاش كان رقم مكتوب بالإيد ('alsaeb-vendor-local-1786920000')
 * وفوقه تعليق «لازم يتغيّر مع أي تعديل في /admin». ومحدش غيّره.
 * والتسجيل كان من غير نسخة، فالمتصفح شايف نفس الملف للأبد.
 *
 * النتيجة: التحديثات بتوصل السيرفر ومابتوصلش المستخدم. وده **عطل
 * صامت تمامًا** — الكود مصلّح، الاختبارات خضرا، والمستخدم شايف
 * سلوك قديم ومفيش أي رسالة تقول إن فيه حاجة قديمة.
 *
 * الاختبار بيزرع الحالة القديمة (SW من غير نسخة + كاش بالاسم
 * القديم) وبيفتح الصفحة عادي — والكاش القديم لازم يختفي.
 */
const { chromium } = require('playwright-core');

const BASE = process.env.E2E_BASE || 'https://al-saeb-crm.online';
const EMAIL = process.env.E2E_EMAIL || 'test@al-saeb-crm.online';
const PASS = process.env.E2E_PASSWORD || 'test@2026';

const log = (...a) => console.log(...a);

(async () => {
  const b = await chromium.launch({ channel: 'msedge', headless: true });
  const ctx = await b.newContext({ timezoneId: 'America/New_York' });
  const p = await ctx.newPage();
  let okAll = true;

  try {
    await p.addInitScript(() => { try { localStorage.setItem('ob_admin_done', '1'); } catch (e) {} });
    await p.goto(BASE + '/admin', { waitUntil: 'domcontentloaded' });
    await p.waitForTimeout(3000);

    // ── ١) نلغي أي تسجيل جديد ونحط الحالة القديمة ──
    await p.evaluate(async () => {
      const regs = await navigator.serviceWorker.getRegistrations();
      await Promise.all(regs.map(r => r.unregister()));
      const keys = await caches.keys();
      await Promise.all(keys.map(k => caches.delete(k)));
    });
    await p.waitForTimeout(1500);

    await p.evaluate(() => navigator.serviceWorker.register('/static/sw.js'));
    await p.waitForTimeout(6000);
    await p.evaluate(async () => {
      const c = await caches.open('alsaeb-vendor-local-1786920000');
      await c.put('/fake-old-asset', new Response('OLD'));
    });

    const before = await p.evaluate(async () => ({
      keys: await caches.keys(),
      regs: (await navigator.serviceWorker.getRegistrations())
        .map(r => ((r.active || r.installing || r.waiting) || {}).scriptURL || '?'),
    }));
    log('١) الحالة القديمة اتزرعت:');
    log('   كاشات:', before.keys.join(' · '));
    log('   SW    :', before.regs.map(u => u.replace(BASE, '')).join(' · '));

    // ── ٢) دلوقتي يفتح الصفحة عادي (زي ما هو بيعمل) ──
    await p.goto(BASE + '/admin', { waitUntil: 'domcontentloaded' });
    await p.waitForTimeout(3000);
    const needLogin = await p.$('input[type=email]');
    if (needLogin) {
      await p.fill('input[type=email]', EMAIL);
      await p.fill('input[type=password]', PASS);
      await p.click('button[type=submit]');
    }
    await p.waitForTimeout(15000);

    const after = await p.evaluate(async () => ({
      keys: await caches.keys(),
      regs: (await navigator.serviceWorker.getRegistrations())
        .map(r => ((r.active || r.installing || r.waiting) || {}).scriptURL || '?'),
      build: window.__BUILD,
      t: window.fmtDateTime ? window.fmtDateTime('2026-08-24T06:24:43') : 'مفيش',
    }));
    log('\n٢) بعد ما فتح الصفحة عادي:');
    log('   كاشات:', after.keys.join(' · ') || '(فاضي)');
    log('   SW    :', after.regs.map(u => u.replace(BASE, '')).join(' · '));
    log('   نسخة  :', after.build);
    log('   ٦:٢٤ UTC →', after.t);

    const gone = !after.keys.includes('alsaeb-vendor-local-1786920000');
    const versioned = after.regs.some(u => /sw\.js\?v=\d+/.test(u));
    log('');
    log(gone ? '✅ الكاش القديم اتمسح لوحده' : '❌ الكاش القديم لسه موجود');
    log(versioned ? '✅ الـSW اتسجّل بنسخة' : '❌ الـSW لسه من غير نسخة');
    okAll = gone && versioned;
  } catch (e) {
    log('✗ ' + e.message.slice(0, 200));
    okAll = false;
  } finally {
    await b.close();
  }
  process.exit(okAll ? 0 : 1);
})();
