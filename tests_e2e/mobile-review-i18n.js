/* Real browser, local files and stubbed requests only: no account or DB writes. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright-core');

const root = path.join(__dirname, '..');
const origin = 'https://review-i18n.test';
const selfTest = process.env.E2E_SELFTEST === '1';
const title = 'حساب مراجعة تطبيق الصائب';
const html = fs.readFileSync(path.join(root, 'templates/mobile-review-setup.html'), 'utf8')
  .replace('{{ review_email }}', 'review@example.test');

(async () => {
  const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL || 'msedge', headless: true });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => {
      if (/Content Security Policy|Refused to execute/i.test(message.text())) errors.push(message.text());
    });
    let account = null;
    let rejectPrepare = true;
    await page.route('**/*', async route => {
      const req = route.request();
      const url = new URL(req.url());
      assert.equal(url.origin, origin);
      if (url.pathname === '/app/mobile-review-setup') {
        return route.fulfill({ contentType: 'text/html', body: html, headers: {
          'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'"
        } });
      }
      if (url.pathname.startsWith('/static/js/')) {
        assert.ok(['i18n-dict-pages.js', 'i18n.js', 'mobile-review-setup.js'].includes(path.basename(url.pathname)));
        let body = fs.readFileSync(path.join(root, url.pathname), 'utf8');
        if (selfTest && url.pathname.endsWith('/i18n-dict-pages.js')) {
          body += "\ndelete window.I18N_AR_EN['تجهيز الحساب المعزول'];";
        }
        return route.fulfill({ contentType: 'text/javascript', body });
      }
      assert.equal(url.pathname, '/api/admin/mobile-review');
      if (req.method() === 'POST' && rejectPrepare) {
        rejectPrepare = false;
        return route.fulfill({ status: 503, json: { message: 'تعذر تأكيد العملية' } });
      }
      if (req.method() === 'POST') account = { active: false };
      if (req.method() === 'PATCH') account.active = true;
      return route.fulfill({ json: { data: { account } } });
    });

    const status = text => page.waitForFunction(expected => document.getElementById('status').textContent === expected, text);
    await page.goto(origin + '/app/mobile-review-setup');
    await status('الحساب لم يُجهز بعد.');
    assert.equal(await page.title(), title);
    assert.equal(await page.locator('html').getAttribute('dir'), 'rtl');

    await Promise.all([page.waitForNavigation(), page.locator('#lang-toggle-btn').click()]);
    await status('The account has not been prepared yet.');
    assert.equal(await page.title(), 'AlSaeb app review account');
    assert.equal(await page.locator('html').getAttribute('lang'), 'en');
    assert.equal(await page.locator('html').getAttribute('dir'), 'ltr');
    const untranslated = () => page.locator('body').innerText().then(text => /[\u0600-\u06ff]/.test(text));
    assert.equal(await untranslated(), false, 'English page must not retain Arabic copy');

    await page.locator('#prepare').click();
    await status('The operation could not be confirmed');
    await page.reload();
    await status('The account has not been prepared yet.');
    await page.locator('#prepare').click();
    await status('The account is ready. Hussein can enter a password here to activate it.');
    await page.locator('#password').fill('Browser-test-only-123');
    await page.locator('#activate').click();
    await status('The account is active. Real customer data is isolated from it.');
    assert.equal(await page.locator('#password').inputValue(), '');
    assert.equal(await untranslated(), false);

    await Promise.all([page.waitForNavigation(), page.locator('#lang-toggle-btn').click()]);
    await status('الحساب مفعّل. بيانات العملاء الحقيقية معزولة عنه.');
    assert.equal(await page.title(), title);
    assert.equal(await page.locator('html').getAttribute('dir'), 'rtl');
    assert.deepEqual(errors, []);
    assert.equal(selfTest, false, 'Self-test failed to detect a missing translation');
    console.log('PASS: Arabic/English, direction, title, dynamic statuses and errors under CSP');
  } finally {
    await browser.close();
  }
})().catch(error => {
  if (selfTest && error instanceof assert.AssertionError && error.message.includes('English page must not retain Arabic copy')) {
    console.log('PASS: self-test detected the planted missing translation');
  } else {
    console.error(error);
    process.exitCode = 1;
  }
});
