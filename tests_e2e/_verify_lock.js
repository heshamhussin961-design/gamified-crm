/* تأكيد بعد الإصلاح: ضغط حقيقي على زرار قفل مندوب مبيعات */
const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright-core');
const URL = process.env.E2E_URL || 'https://al-saeb-crm.online';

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

const lockedNames = (page) => page.evaluate(async () => {
  const r = await api('/api/admin/employees');
  const list = r.employees || (r.data && r.data.employees) || [];
  return list.filter(x => x.is_locked).map(x => x.full_name);
});

(async () => {
  const { email, pass } = creds();
  const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL || 'msedge', headless: true });
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  const toasts = [];
  page.on('console', m => { if (m.type() === 'error') toasts.push('كونسول: ' + m.text().slice(0, 150)); });
  page.on('response', r => {
    if (r.url().includes('/lock') || r.url().includes('/unlock')) {
      toasts.push('HTTP ' + r.status() + ' ' + r.url().split('/employees/')[1]);
    }
  });

  try {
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
    await page.waitForTimeout(2500);
    await page.evaluate(() => navigate('team'));
    await page.waitForTimeout(5000);

    const agent = await page.evaluate(async () => {
      const r = await api('/api/admin/employees');
      const list = r.employees || (r.data && r.data.employees) || [];
      const me = (window.currentUser && currentUser.employee && currentUser.employee.id) || '';
      const e = list.find(x => x.id !== me && x.role === 'sales_agent' && !x.is_locked);
      return e ? { id: e.id, name: e.full_name } : null;
    });
    if (!agent) { console.log('مفيش مندوب مبيعات مفتوح'); return; }
    console.log('الهدف: ' + agent.name + ' (sales_agent)');

    const before = await lockedNames(page);
    console.log('مقفولين قبل:', before.length ? before.join(', ') : 'ولا حد');

    // ندوّر على زرار القفل اللي في نفس الكارت بتاع الموظف ده
    console.log('\n١) ضغط حقيقي على زرار القفل بتاعه');
    const clicked = await page.evaluate((name) => {
      const btns = [...document.querySelectorAll('button[title="اقفل دخول الموظف"]')];
      for (const b of btns) {
        let n = b.parentElement;
        for (let i = 0; i < 6 && n; i++, n = n.parentElement) {
          if (n.textContent && n.textContent.includes(name)) { b.click(); return true; }
        }
      }
      return false;
    }, agent.name);
    console.log('   لقى الزرار وضغطه؟', clicked ? 'اه' : 'لأ');
    await page.waitForTimeout(4000);

    const after = await lockedNames(page);
    console.log('   مقفولين بعد:', after.length ? after.join(', ') : 'ولا حد');
    const ok1 = after.includes(agent.name);
    console.log('   النتيجة:', ok1 ? '✓ اتقفل' : '✗ ماتقفلش');

    // ── ٢) الفتح ──
    console.log('\n٢) ضغطة تانية — المفروض يفتح');
    await page.evaluate(() => navigate('team'));
    await page.waitForTimeout(4500);
    const clicked2 = await page.evaluate((name) => {
      const btns = [...document.querySelectorAll('button[title="مقفول — اضغط لفتح الموظف"]')];
      for (const b of btns) {
        let n = b.parentElement;
        for (let i = 0; i < 6 && n; i++, n = n.parentElement) {
          if (n.textContent && n.textContent.includes(name)) { b.click(); return true; }
        }
      }
      return false;
    }, agent.name);
    console.log('   لقى زرار الفتح؟', clicked2 ? 'اه' : 'لأ');
    await page.waitForTimeout(4000);
    const end = await lockedNames(page);
    console.log('   مقفولين في الآخر:', end.length ? end.join(', ') : 'ولا حد');
    console.log('   النتيجة:', !end.includes(agent.name) ? '✓ اتفتح' : '✗ فضل مقفول');

    if (toasts.length) { console.log('\nنداءات الشبكة:'); [...new Set(toasts)].forEach(t => console.log('  ' + t)); }
  } catch (e) {
    console.error('فشل:', e.message);
  } finally {
    try {
      const still = await page.evaluate(async () => {
        const r = await api('/api/admin/employees');
        const list = r.employees || (r.data && r.data.employees) || [];
        const locked = list.filter(x => x.is_locked);
        for (const e of locked) {
          await api('/api/admin/employees/' + e.id + '/unlock', { method: 'POST', body: {} });
        }
        return locked.map(x => x.full_name);
      });
      console.log('\nتنضيف:', still.length ? 'اتفتح ' + still.join(', ') : 'مفيش حاجة مقفولة');
    } catch (e) { console.log('\nتنضيف فشل:', e.message); }
    await browser.close();
  }
})();
