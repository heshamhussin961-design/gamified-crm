#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  فحص دخان للواجهة — بيمشي على كل شاشة ويشوفها بعين متصفح حقيقي
 * ══════════════════════════════════════════════════════════════════
 *
 *  ليه موجود: الباك إند عنده ٨٩ ملف اختبار. الواجهة مكانش عندها
 *  **ولا واحد** — وكل باگ وصل من الفريق في أغسطس ٢٠٢٦ كان من عيلة
 *  واحدة: **زرار ميت من غير أي خطأ في الكونسول**.
 *
 *    · الكنّاس في handlers.js كان بيمسح معالجات لسه هتتحقن
 *      → ليد يفتح وليد مايفتحش.
 *    · معالجات onclick جوّه ماركب بيتولّد من الجافاسكربت
 *      → الـCSP بيمنعها، الدوسة مابتعملش حاجة.
 *    · زرار التعديل مخفي تحت 760px والفريق شغال من التليفون.
 *
 *  العيلة دي **مابتظهرش** في اختبار بايثون ولا في الكونسول. لازم
 *  متصفح حقيقي يفتح الصفحة ويسأل: هل كل زرار في الصفحة ليه كود
 *  شغّال ورا؟
 *
 *  ─── الفحوصات الخمسة على كل شاشة ───
 *   ١. مفيش استثناء في الصفحة ولا خطأ في الكونسول.
 *   ٢. مفيش طلب API راجع ≥400.
 *   ٣. **مفيش معالج ميت** — أي عنصر عليه data-h-click ولازم
 *      يكون الـid بتاعه لسه موجود في window.__H.
 *   ٤. **مفيش سمة inline** (onclick/onchange/…) في الـDOM —
 *      دي ممنوعة بالـCSP يعني زرار ميت مضمون.
 *   ٥. مفيش قفلة في الخيط الرئيسي أطول من الحد المسموح.
 *
 *  ─── التشغيل ───
 *      npm run test:e2e                       # على الإنتاج
 *      E2E_URL=http://localhost:5000 npm run test:e2e
 *      E2E_MOBILE=1 npm run test:e2e          # مقاس تليفون
 *
 *  محتاج E2E_EMAIL و E2E_PASSWORD في البيئة (أو .env.e2e).
 *  بيرجّع خروج ≠ 0 لو أي فحص سقط — يعني ينفع في CI وقبل النشر.
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright-core');

// ─── إعدادات ───
const URL = process.env.E2E_URL || 'https://al-saeb-crm.online';
const MOBILE = process.env.E2E_MOBILE === '1';
const MAX_STALL = Number(process.env.E2E_MAX_STALL || 1500);   // ملي ثانية
const HEADED = process.env.E2E_HEADED === '1';
const CPU = Number(process.env.E2E_CPU || 1);   // تبطئة المعالج: 4 أو 6 = جهاز ضعيف
// اختبار الاختبار: بيزرع الأعطال التلاتة بإيدينا ويتأكد إن الفحص
// شافهم. فحص بيعدّي دايمًا = فحص مالوش لازمة، والوضع ده هو الدليل
// إن الأداة شغّالة فعلاً.
const SELFTEST = process.env.E2E_SELFTEST === '1';

// كريدنشيالز: من البيئة أو من .env.e2e (مش في git)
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

// الشاشات اللي بتتفحص. الترتيب مقصود: الليدز الأول لأنها أكتر
// شاشة بتتفتح، وبعدها الباقي بالتقسيمة اللي في الشريط الجانبي.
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

// سمات المعالجات الـinline — وجودها في الـDOM = زرار ميت تحت الـCSP
const INLINE_ATTRS = ['onclick', 'onchange', 'oninput', 'onsubmit',
  'onkeydown', 'onkeyup', 'ondblclick', 'onmouseover', 'onmouseout'];

const RESET = '\x1b[0m', RED = '\x1b[31m', GREEN = '\x1b[32m', DIM = '\x1b[2m', BOLD = '\x1b[1m';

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
  const ctx = await browser.newContext({
    viewport: MOBILE ? { width: 390, height: 844 } : { width: 1440, height: 900 },
    isMobile: MOBILE,
    hasTouch: MOBILE,
  });
  const page = await ctx.newPage();
  const candidateServed = await require('./candidate-assets.cjs').candidateAssets(ctx, URL);
  if (CPU > 1) {
    const cdp = await ctx.newCDPSession(page);
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: CPU });
  }

  // ─── تجميع الأخطاء اللحظية ───
  let bucket = [];
  page.on('pageerror', e => bucket.push('استثناء: ' + e.message.split('\n')[0].slice(0, 140)));
  page.on('console', m => {
    if (m.type() !== 'error') return;
    const t = m.text();
    // فشل تحميل مورد بيتقفل عليه فحص منفصل؛ وتقارير الـCSP بتتسجّل
    // على السيرفر — مش لازم تفشّل الفحص هنا.
    if (/favicon|csp-report/.test(t)) return;
    bucket.push('كونسول: ' + t.slice(0, 140));
  });
  page.on('response', r => {
    const u = r.url();
    if (!u.includes('/api/') || r.status() < 400) return;
    // 403 على مسار مش من دور المستخدم ده متوقع — بنسجّله كتحذير بس
    bucket.push((r.status() === 403 ? 'تحذير ' : '') + 'HTTP ' + r.status() + ' ' + u.replace(URL, ''));
  });

  const failures = [];
  const warnings = [];

  // ─── تسجيل الدخول ───
  await page.addInitScript(() => { try { localStorage.setItem('ob_admin_done', '1'); } catch (e) {} });
  // Nginx redirects /admin to React; old=1 selects the existing legacy surface.
  await page.goto(URL + '/admin?old=1', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('input[type=email]', { timeout: 30000 });
  await page.fill('input[type=email]', email);
  await page.fill('input[type=password]', pass);
  await page.click('button[type=submit]');
  await page.waitForFunction(() => {
    const v = document.getElementById('app-view');
    return v && !v.classList.contains('hidden');
  }, { timeout: 40000 });
  await page.waitForTimeout(4000);
  if (process.env.E2E_LOCAL_ASSETS === '1' && candidateServed.size !== 3) throw new Error('Candidate JavaScript was not loaded');

  const role = await page.evaluate(() => (typeof currentRole === 'function' ? currentRole() : '?'));
  console.log(BOLD + `فحص الواجهة — ${URL} · ${MOBILE ? 'موبايل 390px' : 'ديسكتوب 1440px'} · الدور: ${role}` + RESET);
  console.log(DIM + '─'.repeat(74) + RESET);

  // عدّاد قفلات الخيط الرئيسي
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

  // ─── زرع الأعطال (وضع اختبار الاختبار) ───
  if (SELFTEST) {
    await page.evaluate(() => {
      const host = document.querySelector('.view:not(.hidden)') || document.body;
      const b1 = document.createElement('button');
      b1.setAttribute('onclick', 'alert(1)');        // ممنوع بالـCSP
      b1.id = '__selftest_inline'; b1.textContent = 'عطل مزروع ١';
      const b2 = document.createElement('button');
      b2.setAttribute('data-h-click', 'd_selftest_missing');   // معالج ميت
      b2.id = '__selftest_dead'; b2.textContent = 'عطل مزروع ٢';
      host.appendChild(b1); host.appendChild(b2);
      window.__selftestStall = true;
    });
    console.log(DIM + 'وضع اختبار الاختبار: اتزرعت ٣ أعطال — المفروض الفحص يمسكهم كلهم' + RESET);
  }

  for (const screen of SCREENS) {
    bucket = [];

    // ⚠️ **تسخين قبل القياس** — من غيره الفحص ده متذبذب لدرجة
    // إنه ماينفعش كبوابة.
    //
    // القياس بيتم بعدّاد كل ١٠٠ملي، فأي حاجة لمرة واحدة بتدخل فيه:
    // أول تحميل للشاشة بيجيب بياناتها من الشبكة، ويبني كاشات
    // (أسماء الموظفين، قوايم الفلاتر)، ويرسم من الصفر.
    //
    // قياس فعلي على شاشة الليدز (`tests_e2e/stall-spread.js`، ٦
    // قراءات):
    //     أول قراءة (باردة): 1761ms  ← دايمًا الأعلى
    //     الوسيط:            1057ms
    //     المدى:         926 → 1761ms  (فرق 835ms!)
    //
    // يعني نفس البناء بالظبط كان بيعدّي أو يسقط حسب الحظ. وده
    // حصل فعلاً: قراءتين متتاليتين لنفس الكود طلّعوا 1577 و2046،
    // وبينهم تحسين حقيقي مقاس بالبروفايل ٥٥٪.
    //
    // الفتحة الأولى بتسخّن، والقياس بيتم على التانية. اللي بنحرسه
    // هو **رسم الشاشة**، مش أول جلب من الشبكة — والمستخدم بيفتح
    // نفس الشاشة عشرات المرات في اليوم.
    const warmOk = await page.evaluate(s => {
      try { navigate(s); return true; } catch (e) { return String(e.message || e); }
    }, screen);
    if (warmOk !== true) { failures.push([screen, 'ما اتفتحتش: ' + warmOk]); continue; }
    await page.waitForTimeout(2500);
    await page.evaluate(() => { if (typeof navigate === 'function') navigate('dashboard'); });
    await page.waitForTimeout(800);

    await page.evaluate(() => { window.__stalls = []; });

    const navOk = await page.evaluate(s => {
      try { navigate(s); return true; } catch (e) { return String(e.message || e); }
    }, screen);
    if (navOk !== true) { failures.push([screen, 'ما اتفتحتش: ' + navOk]); continue; }
    if (SELFTEST && screen === 'leads') {
      // العطل التالت: قفلة حقيقية في الخيط الرئيسي — **بعد** تصفير
      // العدّاد، وإلا بتتمسح قبل ما تتقاس.
      await page.evaluate(() => { const t = Date.now(); while (Date.now() - t < 2200); });
    }
    await page.waitForTimeout(3500);

    const probe = await page.evaluate(inlineAttrs => {
      // ٣ — معالجات ميتة: عنصر شايل id مش موجود في الجدول
      const dead = [];
      document.querySelectorAll('[data-h-click],[data-h-change],[data-h-input],[data-h-submit]').forEach(el => {
        for (const a of el.attributes) {
          if (a.name.indexOf('data-h-') !== 0) continue;
          if (!window.__H || !window.__H[a.value]) {
            if (dead.length < 6) {
              dead.push(a.value + ':' + el.tagName.toLowerCase() +
                (el.title ? '[' + el.title + ']' : '') +
                (el.textContent ? ' «' + el.textContent.trim().slice(0, 18) + '»' : ''));
            }
          }
        }
      });
      // ٤ — سمات inline (ممنوعة بالـCSP)
      const inline = [];
      inlineAttrs.forEach(a => {
        document.querySelectorAll('[' + a + ']').forEach(el => {
          if (inline.length < 6) {
            inline.push(a + ' على ' + el.tagName.toLowerCase() +
              (el.id ? '#' + el.id : '') +
              (el.textContent ? ' «' + el.textContent.trim().slice(0, 18) + '»' : ''));
          }
        });
      });
      // ٥ — الشاشة رسمت فعلاً؟ شاشة فاضية أو واقفة على «جاري
      // التحميل» بتعدّي كل الفحوصات اللي فوق وهي مكسورة.
      const view = [...document.querySelectorAll('.view')].find(v => !v.classList.contains('hidden'));
      const text = view ? view.textContent.replace(/s+/g, ' ').trim() : '';
      const interactive = document.querySelectorAll(
        '.view:not(.hidden) button, .view:not(.hidden) [data-h-click], .view:not(.hidden) a').length;
      return {
        dead: [...new Set(dead)],
        inline: [...new Set(inline)],
        interactive,
        chars: text.length,
        stuck: /جار[ٍيى]? التحميل/.test(text) && text.length < 400,
        stalls: window.__stalls.slice(),
      };
    }, INLINE_ATTRS);

    const errs = bucket.filter(x => !x.startsWith('تحذير'));
    const warns = bucket.filter(x => x.startsWith('تحذير'));
    const worst = probe.stalls.length ? Math.max(...probe.stalls) : 0;
    const problems = [];
    if (errs.length) problems.push(...errs.map(e => 'خطأ — ' + e));
    if (probe.dead.length) problems.push('معالجات ميتة (' + probe.dead.length + '): ' + probe.dead.join(' · '));
    if (probe.inline.length) problems.push('سمات inline ممنوعة بالـCSP: ' + probe.inline.join(' · '));
    if (worst > MAX_STALL) problems.push('قفلة في الخيط الرئيسي ' + worst + 'ms (الحد ' + MAX_STALL + ')');
    if (probe.chars < 80) problems.push('الشاشة رسمت فاضية (' + probe.chars + ' حرف)');
    if (probe.stuck) problems.push('الشاشة واقفة على «جاري التحميل»');

    warns.forEach(w => warnings.push([screen, w]));

    const tag = problems.length ? RED + '✗' + RESET : GREEN + '✓' + RESET;
    console.log(`${tag} ${screen.padEnd(16)} ${DIM}${String(probe.interactive).padStart(4)} عنصر · ${String(probe.chars).padStart(5)} حرف · أطول قفلة ${String(worst).padStart(4)}ms${RESET}`);
    problems.forEach(pr => {
      console.log('    ' + RED + pr + RESET);
      failures.push([screen, pr]);
    });
  }

  console.log(DIM + '─'.repeat(74) + RESET);
  if (warnings.length) {
    console.log(`${warnings.length} تحذير (403 متوقعة حسب الدور):`);
    [...new Set(warnings.map(w => w[1]))].slice(0, 8).forEach(w => console.log(DIM + '  ' + w + RESET));
  }
  if (failures.length) {
    console.log(RED + BOLD + `\n✗ سقط ${failures.length} فحص على ${new Set(failures.map(f => f[0])).size} شاشة` + RESET);
  } else {
    console.log(GREEN + BOLD + `\n✓ ${SCREENS.length} شاشة — كلها نضيفة` + RESET);
  }

  await browser.close();

  if (SELFTEST) {
    const all = failures.map(f2 => f2[1]).join(' | ');
    const caught = {
      'سمة inline': /inline/.test(all),
      'معالج ميت': /معالجات ميتة/.test(all),
      'قفلة في الخيط': /قفلة في الخيط/.test(all),
    };
    console.log('\nنتيجة اختبار الاختبار:');
    let ok = true;
    for (const k in caught) {
      console.log('  ' + (caught[k] ? GREEN + '✓ مسك ' : RED + '✗ فَوّت ') + k + RESET);
      if (!caught[k]) ok = false;
    }
    console.log(ok ? GREEN + BOLD + '\n✓ الأداة بتمسك الأعطال فعلاً' + RESET
                   : RED + BOLD + '\n✗ الأداة فَوّتت عطل مزروع — يعني مش موثوقة' + RESET);
    process.exit(ok ? 0 : 2);
  }

  process.exit(failures.length ? 1 : 0);
})().catch(e => {
  console.error(RED + 'الفحص نفسه وقع: ' + (e && e.message) + RESET);
  process.exit(2);
});
