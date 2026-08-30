/* يفتح الشات، يضغط تشغيل على أول رسالة صوتية، ويرصد أحداث الصوت */
const fs = require('fs'), path = require('path');
const { chromium } = require('playwright-core');
const OUT = 'C:/Users/hussi/AppData/Local/Temp/claude/f--cyber-tools-gamified-crm/6fbe45d7-335b-403d-b5f1-c8822b1dde65/scratchpad';
function creds() {
  const o = {};
  for (const l of fs.readFileSync('.env.e2e', 'utf8').split(/\r?\n/)) {
    const m = l.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)$/); if (m) o[m[1]] = m[2].trim();
  }
  return o;
}
(async () => {
  const c = creds();
  const b = await chromium.launch({
    channel: 'msedge', headless: true,
    args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
           '--autoplay-policy=no-user-gesture-required'],
  });
  const ctx = await b.newContext({ viewport: { width: 420, height: 900 }, permissions: ['microphone'] });
  const page = await ctx.newPage();
  const logs = [];
  page.on('pageerror', e => logs.push('ERR ' + e.message.slice(0, 140)));
  page.on('console', m => { if (m.type() === 'error') logs.push('CON ' + m.text().slice(0, 140)); });
  await page.addInitScript(() => {
    try { localStorage.setItem('ob_admin_done', '1'); localStorage.setItem('alsaeb_lang', 'en'); } catch (e) {}
  });
  await page.goto('https://al-saeb-crm.online/admin', { waitUntil: 'domcontentloaded' });
  await page.fill('input[type=email]', c.E2E_EMAIL);
  await page.fill('input[type=password]', c.E2E_PASSWORD);
  await page.click('button[type=submit]');
  await page.waitForFunction(() => {
    const v = document.getElementById('app-view'); return v && !v.classList.contains('hidden');
  }, { timeout: 40000 });
  await page.waitForTimeout(4500);

  await page.click('#livechat-btn');
  await page.waitForTimeout(2500);
  await page.evaluate(() => { const el = document.querySelector('#lc-list').firstElementChild; if (el) el.click(); });
  await page.waitForTimeout(3000);

  const has = await page.$('.lc-voice');
  if (!has) {
    await page.click('#lc-record');
    await page.waitForTimeout(6000);
    const sb = await page.$('#lc-rec-send, #lc-rec-stop, #lc-send-voice');
    if (sb) await sb.click();
    await page.waitForTimeout(7000);
  }

  await page.evaluate(() => {
    window.__dbg = [];
    const a = document.querySelector('.lc-voice')._audio;
    ['loadedmetadata', 'canplay', 'error', 'play', 'playing', 'stalled', 'suspend', 'waiting', 'ended']
      .forEach(ev => a.addEventListener(ev, () => {
        window.__dbg.push(ev + ' t=' + Math.round(a.currentTime * 10) / 10 +
          ' err=' + (a.error && a.error.code) + ' src=' + (a.src || '').slice(-24));
      }));
  });

  await page.click('.lc-v-play');
  await page.waitForTimeout(10000);

  const out = await page.evaluate(() => {
    const box = document.querySelector('.lc-voice'); const a = box._audio;
    return {
      src: box.getAttribute('data-src'), storedDur: box.getAttribute('data-dur'),
      audioSrc: (a.src || '').slice(0, 50), dur: String(a.duration),
      played: Math.round(a.currentTime * 10) / 10, paused: a.paused, ended: a.ended,
      readyState: a.readyState, networkState: a.networkState,
      dbg: window.__dbg,
    };
  });
  await page.screenshot({ path: path.join(OUT, 'chat-voice.png') });
  console.log(JSON.stringify({ out, logs }, null, 2));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
