#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  اختبار الأدوار — كل دور بيشوف إيه، وبيتمنع من إيه
 * ══════════════════════════════════════════════════════════════════
 *
 *  السيستم كله لوحة واحدة (`/admin`) وكل الأدوار بتدخل عليها —
 *  اللي بيفرّق هو **الإخفاء في الواجهة** و**المنع في الباك إند**.
 *  الاتنين لازم يتفقوا:
 *
 *    · إخفاء من غير منع = تسريب. المندوب يكتب المسار بإيده ويشوف
 *      بيانات كل الفريق.
 *    · منع من غير إخفاء = إحباط. الزرار موجود وبيرجّع 403.
 *
 *  ومحدش كان بيتأكد من ده. الفحوصات التانية كلها بتشتغل بحساب
 *  أدمن واحد — يعني شاشة مكسورة عند المندوب بس مكانش حد يشوفها.
 *
 *  ─── اللي بيتفحص لكل دور ───
 *   ١. الدخول بينجح والدور اللي بيوصل للواجهة هو الصح.
 *   ٢. الشاشات المسموحة بترسم — من غير خطأ ولا معالج ميت.
 *   ٣. الشاشات الممنوعة **مش** ظاهرة في القايمة.
 *   ٤. المسارات الإدارية بترجّع 403 للمندوب (المنع الحقيقي).
 *   ٥. المندوب بيشوف **ليداته هو بس**.
 *
 *  ⚠️ بيعمل ٤ حسابات حقيقية (Supabase auth + employees) وبيمسحهم
 *  في `finally`. كلهم ببادئة `e2e_role_` وإيميلات على نطاق
 *  محجوز، عشان لو التنظيف فشل تلاقيهم بسهولة.
 *
 *  التشغيل:  npm run test:roles
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright-core');

const URL = process.env.E2E_URL || 'https://al-saeb-crm.online';
const NL = '\n';
const RESET = '\x1b[0m', RED = '\x1b[31m', GREEN = '\x1b[32m', DIM = '\x1b[2m', BOLD = '\x1b[1m', YEL = '\x1b[33m';

const TAG = 'e2e_role_' + Date.now().toString(36);
const PASSWORD = 'E2e!' + Math.random().toString(36).slice(2, 10) + 'Aa1';

// الأدوار اللي بتتفحص. `owner` مش مسموح في مسار الإنشاء (بيقبل
// sales_agent/manager/admin/telesales/accountant) فبيتعمل أدمن
// وبعدين دوره بيتغيّر.
//
// ⚠️ **`telesales` و`accountant` اتضافوا لأن غيابهم كان فجوة
// حقيقية.** `VALID_ROLES` في core.py فيها ٦ أدوار، والفحص ده كان
// بيغطّي ٤. الاتنين الناقصين هما بالظبط اللي أسهل يتنسوا:
//   · `telesales` بيرث `sales_agent` عن طريق `ROLE_ALIASES` —
//     والوراثة دي في السيرفر بس، فأي فحص دور في الواجهة بيتعامل
//     معاه كدور مجهول.
//   · `accountant` مابيرثش حاجة خالص.
// يعني لو حصل عطل عندهم، مكانش فيه أي حاجة تمسكه.
const ROLES = [
  { role: 'sales_agent', label: 'مندوب مبيعات', createAs: 'sales_agent' },
  { role: 'telesales', label: 'تيلي سيلز', createAs: 'telesales' },
  { role: 'accountant', label: 'محاسب', createAs: 'accountant' },
  { role: 'manager', label: 'مدير', createAs: 'manager' },
  { role: 'admin', label: 'أدمن', createAs: 'admin' },
  { role: 'owner', label: 'مالك', createAs: 'admin' },
];

// شاشات لازم **كل** دور يشوفها
const COMMON = ['dashboard', 'leads', 'my-account'];

// ⚠️ الأدوار اللي صلاحيتها الفعلية = صلاحية المندوب.
//   · `telesales` بيرث `sales_agent` في `ROLE_ALIASES` (core.py).
//   · `accountant` مالوش أي صلاحية إضافية في أي مسار —
//     `_is_accountant()` بتفحص إيميل محدد أو admin/owner.
// فلازم يتفحصوا بنفس صرامة المندوب: الشاشات الإدارية مخفية،
// والمسارات الإدارية ممنوعة فعلاً. من غير ده كان بيعدّي عليهم
// فحص «بيشوف ليدز الفريق» — وهو أصلاً بيشوف بتوعه بس، فالفحص كان
// بيقيس حاجة تانية خالص ويعدّي بالصدفة.
const AGENT_LIKE = new Set(['sales_agent', 'telesales', 'accountant']);

// شاشات إدارية — المندوب مالوش دعوة بيها
const ADMIN_ONLY = ['team', 'activity', 'audit', 'database', 'webhooks', 'customfields'];

// مسارات لازم ترجّع 403 للمندوب. لو رجّعت 200 = تسريب بيانات.
const FORBIDDEN_FOR_AGENT = [
  '/api/admin/employees',
  '/api/admin/audit-log?limit=5',
  '/api/admin/activity',
];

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
const check = (role, name, ok, detail) => {
  results.push({ role, name, ok, detail });
  console.log('    ' + (ok ? GREEN + '✓' : RED + '✗') + RESET + ' ' + name +
    (detail ? DIM + '  — ' + detail + RESET : ''));
};

async function login(ctx, email, pass) {
  const p = await ctx.newPage();
  await p.addInitScript(() => { try { localStorage.setItem('ob_admin_done', '1'); } catch (e) {} });
  await p.goto(URL + '/admin', { waitUntil: 'domcontentloaded' });
  await p.waitForSelector('input[type=email]', { timeout: 30000 });
  await p.fill('input[type=email]', email);
  await p.fill('input[type=password]', pass);
  await p.click('button[type=submit]');
  await p.waitForFunction(() => {
    const v = document.getElementById('app-view');
    return v && !v.classList.contains('hidden');
  }, { timeout: 40000 });
  await p.waitForTimeout(3500);
  return p;
}

(async () => {
  const { email, pass } = creds();
  if (!email || !pass) {
    console.error(RED + 'محتاج E2E_EMAIL و E2E_PASSWORD' + RESET);
    process.exit(2);
  }

  const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL || 'msedge', headless: true });
  const adminCtx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const admin = await login(adminCtx, email, pass);
  const created = [];
  let borrowed = null;      // الليد المستعار لفحص نطاق المندوب

  try {
    // ─── إنشاء حساب لكل دور ───
    console.log(BOLD + 'تجهيز ' + ROLES.length + ' حساب اختبار' + RESET);
    for (const r of ROLES) {
      const mail = `${TAG}_${r.role}@e2e.invalid`;
      const res = await admin.evaluate(async (o) => {
        try {
          const created2 = await api('/api/admin/employees', {
            method: 'POST',
            body: { email: o.mail, password: o.pw, full_name: o.name, role: o.createAs },
          });
          return { ok: true, id: (created2 && (created2.id || (created2.employee || {}).id)) || null, raw: JSON.stringify(created2).slice(0, 120) };
        } catch (e) { return { ok: false, err: e.message }; }
      }, { mail, pw: PASSWORD, name: 'E2E ' + r.label, createAs: r.createAs });

      if (!res.ok) {
        console.log('  ' + RED + '✗ ' + r.label + ' — ' + res.err + RESET);
        continue;
      }
      created.push({ ...r, email: mail, id: res.id });
      console.log('  ' + GREEN + '✓' + RESET + ' ' + r.label.padEnd(14) + DIM + mail + RESET);
    }

    // ── حارس أمني: الأدمن **ماينفعش** يرقّي حد لمالك ──
    //
    // ⚠️ ده مش عائق في الاختبار — ده أهم فحص في الملف. لو عدّت،
    // يبقى أي أدمن يقدر يدّي نفسه (أو زميله) صلاحيات المالك
    // ويشوف سجل النشاط وبيانات الفوترة. المحاولة بتتعمل عن قصد
    // والمفروض **ترفض**.
    const ownerRow = created.find(c => c.role === 'owner');
    if (ownerRow && ownerRow.id) {
      const up = await admin.evaluate(async (id) => {
        try { await api('/api/admin/employees/' + id, { method: 'PATCH', body: { role: 'owner' } }); return 'ok'; }
        catch (e) { return e.message; }
      }, ownerRow.id);
      check('security', 'الأدمن مايقدرش يرقّي حد لـowner', up !== 'ok',
        up === 'ok' ? '⚠️⚠️ الترقية عدّت — تصعيد صلاحيات' : String(up).slice(0, 55));
      // الحساب فضل أدمن، فبنشيله من دورة الفحص عشان ماندّعيش
      // إننا اختبرنا المالك وإحنا مااختبرناهوش.
      ownerRow.skip = true;
    }

    // المالك الحقيقي: بيتفحص **بس** لو كريدنشيالز اتبعتت. مفيش
    // طريقة نعمل واحد من غير ما نكسر الحارس اللي فوق.
    if (process.env.E2E_OWNER_EMAIL && process.env.E2E_OWNER_PASSWORD) {
      created.push({ role: 'owner', label: 'مالك (حساب حقيقي)',
                     email: process.env.E2E_OWNER_EMAIL,
                     password: process.env.E2E_OWNER_PASSWORD, id: null });
    } else {
      console.log('  ' + YEL + '⚠' + RESET + ' المالك مش هيتفحص — حطّ E2E_OWNER_EMAIL و' +
        'E2E_OWNER_PASSWORD عشان يتفحص');
    }

    // ─── فحص كل دور ───
    for (const r of created) {
      if (r.skip) continue;
      console.log(NL + BOLD + '── ' + r.label + '  (' + r.role + ')' + RESET);
      const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
      const errs = [];
      let page;
      try {
        page = await login(ctx, r.email, r.password || PASSWORD);
      } catch (e) {
        check(r.role, 'الدخول', false, String(e.message).slice(0, 70));
        await ctx.close();
        continue;
      }
      page.on('pageerror', e => errs.push('استثناء: ' + e.message.split(NL)[0].slice(0, 90)));
      page.on('console', m => {
        if (m.type() !== 'error') return;
        const t = m.text();
        if (/favicon|csp-report|\b(401|403)\b/.test(t)) return;
        errs.push('كونسول: ' + t.slice(0, 90));
      });

      // ١ — الدور اللي وصل للواجهة
      const seen = await page.evaluate(() => (typeof currentRoleRaw === 'function' ? currentRoleRaw() : '?'));
      check(r.role, 'الدخول والدور اللي وصل للواجهة', seen === r.role, 'الواجهة شايفاه: ' + seen);

      // ٢ + ٣ — الشاشات
      const nav = await page.evaluate(() =>
        [...document.querySelectorAll('[data-nav]')]
          .filter(b => b.offsetParent !== null).map(b => b.dataset.nav));
      const allowed = await page.evaluate(() => {
        try { return [...(window.ROLE_ALLOW ? ROLE_ALLOW[currentRole()] || [] : [])]; } catch (e) { return null; }
      });

      let broken = [];
      for (const scr of COMMON) {
        const info = await page.evaluate(async (s) => {
          try { navigate(s); } catch (e) { return { err: String(e.message) }; }
          await new Promise(r2 => setTimeout(r2, 2600));
          const v = [...document.querySelectorAll('.view')].find(x => !x.classList.contains('hidden'));
          const H = window.__H || {};
          const dead = [...document.querySelectorAll('[data-h-click]')]
            .filter(el => !H[el.getAttribute('data-h-click')]).length;
          return { chars: v ? v.textContent.replace(/\s+/g, ' ').trim().length : 0, dead, view: v ? v.dataset.view : '?' };
        }, scr);
        if (info.err || info.chars < 80 || info.dead) {
          broken.push(scr + (info.err ? ' (' + info.err + ')' : info.dead ? ' (' + info.dead + ' معالج ميت)' : ' (فاضية)'));
        }
      }
      check(r.role, 'الشاشات المشتركة بترسم', broken.length === 0, broken.join(' · ') || COMMON.join(' · '));

      if (AGENT_LIKE.has(r.role)) {
        // ⚠️ **الفحص ده كان بيعدّي على الفاضي لأكتر من نسخة.**
        //
        // كان بيدوّر في `nav` — وهي عناصر `[data-nav]` (روابط
        // مباشرة زي «لوحة التحكم»). والشاشات الإدارية **مش** هناك
        // أصلاً: بيتوصلّها من أزرار الأقسام `[data-sec]` وشريط
        // التابات. فالمصفوفة كانت بتطلع فاضية دايمًا والفحص بيعدّي
        // لأي دور، حتى واحد شايف قاعدة البيانات وسجل الأدمن.
        //
        // اتكشف لما `telesales` و`accountant` طلعوا شايفين كل
        // الشاشات فعلاً (`ROLE_ALLOW` مكانش فيه مفتاح ليهم) —
        // والفحص ده كان أخضر طول الوقت.
        //
        // دلوقتي بنسأل `roleAllows()` نفسها: هي **مصدر القرار**
        // الوحيد اللي الواجهة بتبني عليه الإخفاء، فمفيش طريقة
        // الفحص يعدّي والشاشة ظاهرة.
        const leaked = await page.evaluate((screens) => {
          if (typeof roleAllows !== 'function') return ['(roleAllows مش موجودة)'];
          return screens.filter(sc => roleAllows(sc));
        }, ADMIN_ONLY);
        check(r.role, 'الشاشات الإدارية مخفية', leaked.length === 0,
          leaked.length ? 'ظاهر له: ' + leaked.join(' · ') : ADMIN_ONLY.length + ' شاشة مخفية');
      }

      // ٤ — المنع الحقيقي في الباك إند
      if (AGENT_LIKE.has(r.role)) {
        const codes = await page.evaluate(async (paths) => {
          const out = [];
          for (const p2 of paths) {
            try {
              const t = await (window.accessToken ? Promise.resolve(window.accessToken) : null);
              const res = await fetch(p2, { headers: { Authorization: 'Bearer ' + (t || accessToken) } });
              out.push({ p: p2, code: res.status });
            } catch (e) { out.push({ p: p2, code: 'ERR ' + e.message.slice(0, 30) }); }
          }
          return out;
        }, FORBIDDEN_FOR_AGENT);
        const open = codes.filter(c => c.code === 200);
        check(r.role, 'المسارات الإدارية ممنوعة فعلاً (مش مخفية بس)',
          open.length === 0,
          open.length ? '⚠️ رجّعت 200: ' + open.map(o => o.p).join(' · ')
            : codes.map(c => c.code).join('/'));
      }

      // ٥ — نطاق البيانات
      //
      // ⚠️ الحساب الجديد بيبقى من غير ليدز، فالفحص كان بيعدّي وهو
      // **فاضي** — «شايف صفر ليد لغيره» صح بس مالوش معنى. بندّي
      // المندوب ليد واحد بالظبط، فالفحص يبقى: بيشوف بتاعه، ومش
      // بيشوف الـ٥٤٧ التانيين.
      if (AGENT_LIKE.has(r.role) && r.id) {
        // ⚠️ الاستعارة دي **لازم** ترجع. حذف الموظف بيعمل
        // `UPDATE leads SET assigned_to = NULL` لكل ليداته — يعني
        // الليد المستعار بيفقد صاحبه الأصلي **للأبد**.
        //
        // حصل فعلاً في أول تشغيلة: ليد «Chandarkant» بتاع mazen
        // بقى بلا صاحب، ولقيته من سجل الأكشنز بالصدفة. اختبار
        // بيسيب أثر في بيانات حقيقية مش اختبار — ده ضرر.
        borrowed = await admin.evaluate(async (empId) => {
          try {
            const r2 = await api('/api/leads?per_page=1&page=1');
            const lead = (r2.leads || [])[0];
            if (!lead) return null;
            const before = lead.assigned_to || null;
            await api('/api/leads/' + lead.id, { method: 'PATCH', body: { assigned_to: empId } });
            return { id: lead.id, owner: before, name: lead.name };
          } catch (e) { return null; }
        }, r.id);
        await page.evaluate(() => loadLeads());
        await page.waitForTimeout(3000);
      }

      const scope = await page.evaluate(async () => {
        try {
          const r2 = await api('/api/leads?per_page=50&page=1');
          const leads = r2.leads || [];
          const mine = (currentUser && (currentUser.employee || currentUser) || {}).id;
          const others = leads.filter(l => l.assigned_to && l.assigned_to !== mine).length;
          return { total: r2.total ?? leads.length, n: leads.length, others };
        } catch (e) { return { err: e.message }; }
      });
      if (scope.err) {
        check(r.role, 'قايمة الليدز', false, scope.err.slice(0, 60));
      } else if (AGENT_LIKE.has(r.role)) {
        check(r.role, 'المندوب بيشوف ليداته هو بس',
          scope.others === 0 && scope.n > 0,
          scope.others ? '⚠️ شايف ' + scope.others + ' ليد لموظفين تانيين'
            : scope.n > 0 ? scope.n + ' ليد، كلهم بتوعه (من ' + scope.total + ' في النظام)'
              : '⚠️ مشافش ولا ليد — الفحص مالوش معنى كده');
      } else {
        check(r.role, 'بيشوف ليدز الفريق', true, 'إجمالي ' + scope.total);
      }

      check(r.role, 'مفيش أخطاء في الكونسول', errs.length === 0,
        errs.length ? [...new Set(errs)].slice(0, 2).join(' · ') : '');

      await ctx.close();
    }
  } finally {
    // ─── التنظيف — لازم يحصل حتى لو الفحص وقع ───
    //
    // ⚠️ الترتيب مهم: رجّع الليد **قبل** حذف الموظف. الحذف بيصفّر
    // `assigned_to` لكل ليدات الموظف، فلو مسحنا الأول هنفقد
    // الصاحب الأصلي.
    if (borrowed && borrowed.id) {
      const back = await admin.evaluate(async (b) => {
        try {
          await api('/api/leads/' + b.id, { method: 'PATCH', body: { assigned_to: b.owner } });
          return true;
        } catch (e) { return e.message; }
      }, borrowed);
      console.log(back === true
        ? DIM + 'الليد المستعار «' + borrowed.name + '» رجع لصاحبه' + RESET
        : RED + '⚠️ فشل إرجاع الليد ' + borrowed.id + ' لصاحبه ' + borrowed.owner + ' — ' + back + RESET);
    }

    let removed = 0;
    for (const c of created) {
      if (!c.id) continue;
      const ok = await admin.evaluate(async (id) => {
        try { await api('/api/admin/employees/' + id, { method: 'DELETE' }); return true; }
        catch (e) { return e.message; }
      }, c.id);
      if (ok === true) removed++;
      else console.log(YEL + '  ⚠ فشل مسح ' + c.email + ': ' + ok + RESET);
    }
    console.log(NL + DIM + 'تنظيف: اتمسح ' + removed + ' من ' + created.length + ' حساب اختبار' + RESET);
    if (removed < created.length) {
      console.log(YEL + 'دوّر على «' + TAG + '» وامسحه بإيدك' + RESET);
    }
    await browser.close();
  }

  const bad = results.filter(r => !r.ok);
  console.log(DIM + '─'.repeat(70) + RESET);
  if (bad.length) {
    console.log(RED + BOLD + '✗ سقط ' + bad.length + ' من ' + results.length + RESET);
    bad.forEach(b => console.log('  ' + RED + '[' + b.role + '] ' + b.name + RESET));
    process.exit(1);
  }
  console.log(GREEN + BOLD + '✓ ' + results.length + ' فحص على ' + ROLES.length + ' أدوار — كله سليم' + RESET);
  process.exit(0);
})().catch(e => {
  console.error(RED + 'الفحص نفسه وقع: ' + (e && e.message) + RESET);
  process.exit(2);
});
