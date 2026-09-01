#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  اختبار المسارات — الشغل الحقيقي، مش بس إن الشاشة بتفتح
 * ══════════════════════════════════════════════════════════════════
 *
 *  فحص الدخان (smoke.js) بيسأل: الشاشة رسمت؟ الأزرار موصولة؟
 *  السؤال اللي مكانش حد بيسأله: **الشغل نفسه بيتم؟**
 *
 *  المسار اللي الشركة كلها ماشية عليه — يضيف رقم، يعدّله، يغيّر
 *  حالته، يمسحه — مكانش عليه أي حارس. كل باگ فيه كان بيتكشف لما
 *  موظف يشتكي. الملف ده بيعمل المسار ده كامل بمتصفح حقيقي على
 *  بيانات حقيقية، وبينضّف وراه.
 *
 *  ─── المسارات ───
 *   • الليدز: إضافة → مكرر → تعديل → حالة → مسح
 *   • العمليات: إضافة → تظهر في القايمة → مسح
 *   • الحضور: الشاشة + حالة اليوم + الأزرار موصولة
 *     (الكتابة الفعلية بـE2E_ATTENDANCE_WRITE=1 بس — تحت)
 *
 *  ─── اللي بيتفحص في مسار الليدز ───
 *   ١. الإضافة بتنجح والليد بيظهر **في أول القايمة**
 *   ٢. الرقم المكرر بيقول رسالة صح (مش «تم الإنشاء ✅» كدب)
 *   ٣. التعديل بيتحفظ فعلاً (الاسم والرقم)
 *   ٤. تغيير الحالة بيتحفظ والشيب بيتحدّث
 *   ٥. المسح بيشيله من القايمة
 *   ٦. مفيش خطأ كونسول ولا طلب ≥400 ولا قفلة في الخيط طول المسار
 *
 *  ⚠️ بيكتب في قاعدة بيانات حقيقية. الأسماء كلها ببادئة `E2E_`
 *  والأرقام في مدى محجوز (+9715099888xx)، وبينضّف في الآخر —
 *  حتى لو الاختبار وقع في النص (finally).
 *
 *  التشغيل:  npm run test:flows
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright-core');

const URL = process.env.E2E_URL || 'https://al-saeb-crm.online';
const HEADED = process.env.E2E_HEADED === '1';
const MAX_STALL = Number(process.env.E2E_MAX_STALL || 1500);
const TAG = 'E2E_' + Date.now().toString(36);      // بادئة فريدة لكل تشغيلة
const NL = '\n';

const RESET = '\x1b[0m', RED = '\x1b[31m', GREEN = '\x1b[32m', DIM = '\x1b[2m', BOLD = '\x1b[1m';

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

const results = [];
const check = (name, ok, detail) => {
  results.push({ name, ok, detail });
  console.log('  ' + (ok ? GREEN + '✓' : RED + '✗') + RESET + ' ' + name +
    (detail ? DIM + '  — ' + detail + RESET : ''));
};

(async () => {
  const { email, pass } = creds();
  if (!email || !pass) {
    console.error(RED + 'محتاج E2E_EMAIL و E2E_PASSWORD (في البيئة أو .env.e2e)' + RESET);
    process.exit(2);
  }

  const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL || 'msedge', headless: !HEADED });
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();

  const noise = [];
  page.on('pageerror', e => noise.push('استثناء: ' + e.message.split(NL)[0].slice(0, 120)));
  page.on('console', m => {
    if (m.type() !== 'error') return;
    const t = m.text();
    if (/favicon|csp-report/.test(t)) return;
    noise.push('كونسول: ' + t.slice(0, 120));
  });
  page.on('response', r => {
    if (!r.url().includes('/api/') || r.status() < 400 || r.status() === 403) return;
    noise.push('HTTP ' + r.status() + ' ' + r.url().replace(URL, ''));
  });

  const createdIds = [];
  let failed = false;

  try {
    // ─── دخول ───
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

    await page.evaluate(() => {
      window.__stalls = [];
      let last = performance.now();
      setInterval(() => {
        const now = performance.now();
        const d = now - last - 100;
        if (d > 250) window.__stalls.push(Math.round(d));
        last = now;
      }, 100);
    });

    await page.evaluate(() => navigate('leads'));
    await page.waitForTimeout(5000);

    const NAMES = [1, 2, 3].map(i => TAG + ' ليد ' + i);
    const PHONES = ['+97150998881', '+97150998882', '+97150998883'];

    console.log(BOLD + NL + '١) إضافة ٣ أرقام' + RESET);
    for (let i = 0; i < 3; i++) {
      await page.evaluate(() => showAddLeadModal());
      await page.waitForTimeout(1500);
      await page.evaluate(o => {
        document.getElementById('al-name').value = o.n;
        document.getElementById('al-phone').value = o.p;
        document.getElementById('add-lead-submit-btn').click();
      }, { n: NAMES[i], p: PHONES[i] });
      await page.waitForTimeout(4500);

      const top = await page.evaluate(() => {
        const r = document.querySelector('#leads-body tr');
        return r ? r.textContent.replace(/\s+/g, ' ').trim() : '';
      });
      check('الليد «' + NAMES[i] + '» اتعمل وظهر في أول القايمة',
        top.includes(NAMES[i]), top ? 'أول صف: ' + top.slice(0, 40) : 'القايمة فاضية');
    }

    // ─── ٢) رقم مكرر ───
    console.log(BOLD + NL + '٢) رقم موجود خلاص' + RESET);
    await page.evaluate(() => navigate('leads'));
    await page.waitForTimeout(3000);
    await page.evaluate(() => showAddLeadModal());
    await page.waitForTimeout(1500);
    await page.evaluate(o => {
      document.getElementById('al-name').value = o.n + ' مكرر';
      document.getElementById('al-phone').value = o.p;
      document.getElementById('add-lead-submit-btn').click();
    }, { n: NAMES[0], p: PHONES[0] });
    await page.waitForTimeout(4000);
    const dupToast = await page.evaluate(() =>
      [...document.querySelectorAll('#toast-host .toast')].map(t => t.textContent).join(' | '));
    const openedDetail = await page.evaluate(() => {
      const v = [...document.querySelectorAll('.view')].find(x => !x.classList.contains('hidden'));
      return v ? v.dataset.view : '';
    });
    check('الرقم المكرر مابيدّعيش إنشاء جديد',
      !/تم إنشاء الليد بنجاح/.test(dupToast),
      dupToast ? dupToast.slice(0, 55) : 'راح على «' + openedDetail + '»');

    // ─── ٣) تعديل ───
    console.log(BOLD + NL + '٣) تعديل' + RESET);
    await page.evaluate(() => navigate('leads'));
    await page.waitForTimeout(3500);
    const newName = NAMES[0] + ' معدّل';
    const opened = await page.evaluate(nm => {
      const r = [...document.querySelectorAll('#leads-body tr')].find(x => x.textContent.includes(nm));
      if (!r) return 'الصف مش موجود';
      const b = r.querySelector('button[title="تعديل"]');
      if (!b) return 'زرار التعديل مش موجود';
      b.click(); return 'ok';
    }, NAMES[0]);
    if (opened === 'ok') {
      await page.waitForTimeout(3000);
      await page.evaluate(nm => {
        document.getElementById('al-name').value = nm;
        document.getElementById('add-lead-submit-btn').click();
      }, newName);
      await page.waitForTimeout(4000);
      await page.evaluate(() => loadLeads());
      await page.waitForTimeout(3500);
      const saved = await page.evaluate(nm =>
        [...document.querySelectorAll('#leads-body tr')].some(x => x.textContent.includes(nm)), newName);
      check('التعديل اتحفظ وبان في القايمة', saved);
    } else {
      check('التعديل اتحفظ وبان في القايمة', false, opened);
    }

    // ─── ٤) تغيير الحالة ───
    console.log(BOLD + NL + '٤) تغيير الحالة' + RESET);
    const clicked = await page.evaluate(nm => {
      const r = [...document.querySelectorAll('#leads-body tr')].find(x => x.textContent.includes(nm));
      if (!r) return false; r.click(); return true;
    }, NAMES[1]);
    if (clicked) {
      await page.waitForTimeout(4000);
      await page.evaluate(() => {
        document.getElementById('ld-status-select').value = 'interested';
        changeLeadStatus();
      });
      await page.waitForTimeout(4000);
      const chip = await page.evaluate(() =>
        ((document.getElementById('ld-status-chip') || {}).textContent || '').trim());
      const inTimeline = await page.evaluate(() =>
        /الحالة:/.test((document.getElementById('ld-timeline') || {}).textContent || ''));
      check('الحالة اتغيّرت والشيب اتحدّث', chip.includes('مهتم'), 'الشيب: ' + chip);
      check('التغيير اتسجّل في السجل بالعربي', inTimeline);
    } else {
      check('الحالة اتغيّرت والشيب اتحدّث', false, 'الليد مش موجود في القايمة');
    }

    // ─── ٥) مسح ───
    console.log(BOLD + NL + '٥) مسح' + RESET);
    await page.evaluate(() => navigate('leads'));
    await page.waitForTimeout(3500);
    const picked = await page.evaluate(tag => {
      let n = 0;
      [...document.querySelectorAll('#leads-body tr')].forEach(r => {
        if (!r.textContent.includes(tag)) return;
        const cb = r.querySelector('input[type=checkbox]');
        if (cb) { cb.click(); n++; }
      });
      return n;
    }, TAG);
    if (picked > 0) {
      await page.evaluate(() => { window.confirm = () => true; });
      await page.evaluate(() => deleteSelectedLeads());
      await page.waitForTimeout(5000);
      const left = await page.evaluate(tag =>
        [...document.querySelectorAll('#leads-body tr')].filter(r => r.textContent.includes(tag)).length, TAG);
      check('المسح شال الليدز من القايمة', left === 0, 'اتحدد ' + picked + '، فاضل ' + left);
    } else {
      check('المسح شال الليدز من القايمة', false, 'مفيش صفوف اتحددت');
    }

    // ══════════════════════════════════════════════════════════
    //  مسار العمليات — أهم شاشة بعد الليدز
    // ══════════════════════════════════════════════════════════
    console.log(BOLD + NL + '٦) العمليات: إضافة → مسح' + RESET);
    await page.evaluate(() => navigate('transactions'));
    await page.waitForTimeout(4000);

    const txnBefore = await page.evaluate(() => document.querySelectorAll('#txn-body tr').length);
    await page.evaluate(() => showTransactionModal());
    await page.waitForTimeout(2000);
    const modalOpen = await page.evaluate(() =>
      !document.getElementById('transaction-modal').classList.contains('hidden'));
    check('مودال العملية بيفتح', modalOpen);

    let txnId = null;
    if (modalOpen) {
      await page.evaluate(tag => {
        const set = (id, v) => { const el = document.getElementById(id); if (el) el.value = v; };
        set('tx-type', 'sale');
        set('tx-amount', '123456');
        set('tx-commission', '2');
        set('tx-party-name', tag + ' مشتري');
        set('tx-party-phone', '+97150998889');
        set('tx-prop-title', tag + ' عقار');
        document.getElementById('transaction-form')
          .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
      }, TAG);
      await page.waitForTimeout(5000);

      const found = await page.evaluate(async tag => {
        const r = await api('/api/transactions?');
        const list = r.transactions || [];
        const hit = list.find(t => (t.property_title || '').includes(tag) || (t.party_name || '').includes(tag));
        return hit ? { id: hit.id, amount: hit.amount, comm: hit.commission_amount } : null;
      }, TAG);
      check('العملية اتسجّلت بالمبلغ والعمولة الصح',
        !!found && Number(found.amount) === 123456 && Number(found.comm) === 2469.12,
        found ? 'مبلغ ' + found.amount + ' · عمولة ' + found.comm : 'مالقيتهاش في القايمة');
      if (found) txnId = found.id;

      // ⚠️ جدول العمليات **مابيعرضش** اسم العقار ولا اسم الطرف —
      // بيعرض التاريخ والنوع والمبلغ والعمولة والحالة. فالتأكيد
      // بيبقى على المبلغ والعمولة مش على البادئة.
      const shown = await page.evaluate(() => {
        const rows = [...document.querySelectorAll('#txn-body tr')];
        return {
          n: rows.length,
          hit: rows.some(r => r.textContent.includes('123,456') && r.textContent.includes('2,469.12')),
        };
      });
      check('العملية بانت في الجدول بالمبلغ والعمولة', shown.hit,
        'كان ' + txnBefore + ' صف، بقى ' + shown.n);
    }

    if (txnId) {
      await page.evaluate(async id => { await api('/api/transactions/' + id, { method: 'DELETE' }); }, txnId);
      await page.evaluate(() => loadTransactions());
      await page.waitForTimeout(3500);
      const gone = await page.evaluate(tag =>
        ![...document.querySelectorAll('#txn-body tr')].some(r => r.textContent.includes(tag)), TAG);
      check('المسح شال العملية', gone);
    }

    // ══════════════════════════════════════════════════════════
    //  مسار الحضور
    //
    //  ⚠️ الكتابة مطفية افتراضيًا **عن قصد**: الحضور مرة واحدة في
    //  اليوم ومفيش مسار بيمسح السجل. فتشغيل الاختبار كذا مرة كان
    //  هيلوّث تقارير الحضور بصفوف اختبار مالهاش لازمة.
    //  اللي بيتفحص من غير كتابة هو بالظبط اللي بيقع عادةً:
    //  الشاشة رسمت؟ حالة اليوم بترجع؟ الزراير **موصولة بكود حي**؟
    //  للكتابة الفعلية:  E2E_ATTENDANCE_WRITE=1 npm run test:flows
    // ══════════════════════════════════════════════════════════
    console.log(BOLD + NL + '٧) الحضور' + RESET);
    await page.evaluate(() => navigate('attendance'));
    await page.waitForTimeout(4000);

    const att = await page.evaluate(async () => {
      const out = { drawn: 0, status: null, err: null, wired: {} };
      const v = [...document.querySelectorAll('.view')].find(x => !x.classList.contains('hidden'));
      out.drawn = v ? v.textContent.replace(/\s+/g, ' ').trim().length : 0;
      try { const r = await api('/api/attendance/status'); out.status = r.status || JSON.stringify(r).slice(0, 60); }
      catch (e) { out.err = e.message; }
      for (const id of ['my-att-checkin', 'my-att-checkout']) {
        const el = document.getElementById(id);
        const h = el && el.getAttribute('data-h-click');
        out.wired[id] = !!(h && window.__H && window.__H[h]);
      }
      return out;
    });
    check('شاشة الحضور رسمت', att.drawn > 200, att.drawn + ' حرف');
    check('حالة اليوم بترجع من السيرفر', !!att.status && !att.err, att.err || att.status);
    check('زرار «سجّل حضور» موصول بكود حي', att.wired['my-att-checkin']);
    check('زرار «سجّل انصراف» موصول بكود حي', att.wired['my-att-checkout']);

    if (process.env.E2E_ATTENDANCE_WRITE === '1') {
      const before = att.status;
      if (before === 'not_checked_in') {
        await page.evaluate(() => doCheckin());
        await page.waitForTimeout(4000);
        const after = await page.evaluate(async () => (await api('/api/attendance/status')).status);
        check('تسجيل الحضور غيّر الحالة', after && after !== 'not_checked_in', before + ' → ' + after);
        await page.evaluate(() => doCheckout());
        await page.waitForTimeout(4000);
        const out2 = await page.evaluate(async () => (await api('/api/attendance/status')).status);
        check('تسجيل الانصراف غيّر الحالة', out2 && out2 !== 'checked_in', after + ' → ' + out2);
      } else {
        console.log('  ' + DIM + '(اتخطّى الكتابة: الحالة دلوقتي «' + before + '» — الحضور مرة في اليوم)' + RESET);
      }
    }

    /* ─── ٨) قفل وفتح حساب موظف ───
     *
     * ⚠️ الفحص ده موجود عشان عطل حقيقي فضل شغّال شهور من غير ما
     * حد يلاحظ: زرار القفل مكانش بيقفل **خالص**. اتنين عطل فوق بعض:
     *   ١. الصف كان بيبعت `'true'`/`'false'` **كنص**، و`!'false'`
     *      بتساوي false، فالزرار كان بينده `/unlock` على طول.
     *   ٢. `/api/admin/employees` مكانش بيرجّع `is_locked` أصلاً،
     *      فالواجهة مكانش عندها طريقة تعرف الحالة ولا تعكسها.
     * والسيرفر كان بيرد ٢٠٠ في الحالتين — يعني ولا رسالة خطأ واحدة.
     *
     * الحُرّاس الساكنة (اللينت وفحص الأسماء والمعالجات) **مش**
     * بيمسكوا النوع ده: الزرار موجود، ومعالجه موجود، والدالة موجودة،
     * والنداء بينجح. الحاجة الوحيدة اللي بتمسكه إننا نضغط بجد
     * ونتأكد إن **الحالة اتغيّرت فعلاً في القاعدة**. */
    console.log(BOLD + NL + '٨) قفل وفتح حساب موظف' + RESET);
    // ⚠️ لازم نفتح شاشة الفريق الأول — الأزرار مش موجودة في الـDOM
    // غير لما الشاشة دي ترسم. من غير السطرين دول الفحص بيسقط وهو
    // بيدوّر على زرار مش مرسوم أصلاً، مش عشان فيه عطل حقيقي.
    await page.evaluate(() => navigate('team'));
    await page.waitForTimeout(5000);
    const lockedNow = () => page.evaluate(async () => {
      const r = await api('/api/admin/employees');
      const list = r.employees || (r.data && r.data.employees) || [];
      return list.filter(x => x.is_locked).map(x => x.id);
    });
    const victim = await page.evaluate(async () => {
      const r = await api('/api/admin/employees');
      const list = r.employees || (r.data && r.data.employees) || [];
      const me = (window.currentUser && currentUser.employee && currentUser.employee.id) || '';
      const e = list.find(x => x.id !== me && x.role === 'sales_agent' && !x.is_locked);
      return e ? { id: e.id, name: e.full_name, hasField: 'is_locked' in e } : null;
    });
    if (!victim) {
      console.log('  ' + DIM + '(اتخطّى: مفيش مندوب مبيعات مفتوح)' + RESET);
    } else {
      // العمود لازم يرجع من الـAPI — من غيره الزرار أعمى مهما كان سليم
      check('is_locked راجع من /api/admin/employees', victim.hasField, victim.name);

      const clickLock = (title, name) => page.evaluate((o) => {
        const btns = [...document.querySelectorAll('button[title="' + o.title + '"]')];
        for (const b of btns) {
          let n = b.parentElement;
          for (let i = 0; i < 6 && n; i++, n = n.parentElement) {
            if (n.textContent && n.textContent.includes(o.name)) { b.click(); return true; }
          }
        }
        return false;
      }, { title, name });

      const hitLock = await clickLock('اقفل دخول الموظف', victim.name);
      await page.waitForTimeout(4000);
      const afterLock = await lockedNow();
      check('الضغط على 🔓 قفل الحساب فعلاً', hitLock && afterLock.includes(victim.id), victim.name);

      await page.evaluate(() => navigate('team'));
      await page.waitForTimeout(4000);
      const hitUnlock = await clickLock('مقفول — اضغط لفتح الموظف', victim.name);
      await page.waitForTimeout(4000);
      const afterUnlock = await lockedNow();
      check('الضغط على 🔒 فتح الحساب فعلاً', hitUnlock && !afterUnlock.includes(victim.id), victim.name);

      // أمان: نفتحه غصب لو الاختبار سقط في النص
      if (afterUnlock.includes(victim.id)) {
        await page.evaluate(async (id) => {
          await api('/api/admin/employees/' + id + '/unlock', { method: 'POST', body: {} });
        }, victim.id);
      }
    }

    // ─── ٩) نظافة المسار ───
    console.log(BOLD + NL + '٩) نظافة المسار كله' + RESET);
    const stalls = await page.evaluate(() => window.__stalls || []);
    const worst = stalls.length ? Math.max(...stalls) : 0;
    check('مفيش أخطاء ولا طلبات فاشلة', noise.length === 0,
      noise.length ? [...new Set(noise)].slice(0, 3).join(' · ') : '');
    check('مفيش قفلة في الخيط الرئيسي فوق ' + MAX_STALL + 'ms', worst <= MAX_STALL, 'أطول قفلة ' + worst + 'ms');

  } catch (e) {
    failed = true;
    console.log(RED + 'الاختبار وقع: ' + (e && e.message ? e.message.split(NL)[0] : e) + RESET);
  } finally {
    // ─── التنظيف: لازم يحصل حتى لو الاختبار وقع في النص ───
    try {
      const left = await page.evaluate(async tag => {
        let n = 0;
        const r = await api('/api/leads?per_page=200&page=1&search=' + encodeURIComponent(tag));
        const ids = (r.leads || []).filter(l => (l.name || '').includes(tag)).map(l => l.id);
        if (ids.length) { await api('/api/leads/delete-multiple', { method: 'POST', body: { ids } }); n += ids.length; }
        // العمليات كمان — لو الاختبار وقع بعد الإنشاء وقبل المسح
        try {
          const t = await api('/api/transactions?');
          for (const x of (t.transactions || [])) {
            if ((x.property_title || '').includes(tag) || (x.party_name || '').includes(tag)) {
              await api('/api/transactions/' + x.id, { method: 'DELETE' }); n++;
            }
          }
        } catch (e) {}
        return n;
      }, TAG);
      if (left) console.log(DIM + NL + 'تنظيف: اتمسح ' + left + ' صف اختبار فاضل' + RESET);
    } catch (e) {
      console.log(RED + 'تحذير: التنظيف فشل — دوّر على «' + TAG + '» وامسحه بإيدك' + RESET);
    }
    await browser.close();
  }

  const bad = results.filter(r => !r.ok).length;
  console.log(DIM + NL + '─'.repeat(66) + RESET);
  if (bad || failed) {
    console.log(RED + BOLD + '✗ سقط ' + (bad || 1) + ' من ' + results.length + RESET);
    process.exit(1);
  }
  console.log(GREEN + BOLD + '✓ ' + results.length + ' فحص — المسار كامل شغّال' + RESET);
  process.exit(0);
})().catch(e => {
  console.error(RED + 'الاختبار نفسه وقع: ' + (e && e.message) + RESET);
  process.exit(2);
});
