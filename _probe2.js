/* يبني ملف WAV سليم (٣ ثواني نغمة)، يبعته كرسالة صوتية، ويشغّله.
   الهدف: نفصل «المشغّل بتاعنا» عن «تسجيل الميك الوهمي في الاختبار». */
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
  const b = await chromium.launch({ channel: 'msedge', headless: false,
    args: ['--autoplay-policy=no-user-gesture-required'] });
  const ctx = await b.newContext({ viewport: { width: 420, height: 900 } });
  const page = await ctx.newPage();
  const logs = [];
  page.on('pageerror', e => logs.push('ERR ' + e.message.slice(0, 140)));
  page.on('console', m => { if (m.type() === 'error') logs.push('CON ' + m.text().slice(0, 160)); });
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
  const peer = await page.evaluate(() => {
    const el = document.querySelector('#lc-list').firstElementChild;
    if (el) el.click();
    return el ? el.textContent.trim().slice(0, 30) : null;
  });
  await page.waitForTimeout(3000);

  // WAV سليم: ٣ ثواني، ٤٤٠ هرتز — فيه هيدر بمدة حقيقية، عكس webm
  const sent = await page.evaluate(async () => {
    const sr = 22050, sec = 3, n = sr * sec;
    const buf = new ArrayBuffer(44 + n * 2), dv = new DataView(buf);
    const wr = (o, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(o + i, s.charCodeAt(i)); };
    wr(0, 'RIFF'); dv.setUint32(4, 36 + n * 2, true); wr(8, 'WAVEfmt ');
    dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
    dv.setUint32(24, sr, true); dv.setUint32(28, sr * 2, true);
    dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
    wr(36, 'data'); dv.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) dv.setInt16(44 + i * 2, Math.sin(i / sr * 440 * 6.283) * 12000, true);
    const blob = new Blob([buf], { type: 'audio/wav' });

    const fd = new FormData();
    fd.append('file', blob, 'probe.wav');

    fd.append('duration_sec', '3');
    const tok = (await window.supabase.auth.getSession()).data.session.access_token;
    const cj = await (await fetch('/api/chat/conversations',{headers:{Authorization:'Bearer '+tok}})).json();
    const peerId = ((cj.data||cj).conversations||[])[0].id;
    fd.set('receiver_id', peerId);
    const r = await fetch('/api/chat/voice', {
      method: 'POST', headers: { Authorization: 'Bearer ' + tok }, body: fd,
    });
    return { status: r.status, body: (await r.text()).slice(0, 200) };
  });

  await page.waitForTimeout(5000);

  const out = await page.evaluate(async () => {
    const boxes = [...document.querySelectorAll('.lc-voice')];
    const box = boxes[boxes.length - 1];
    if (!box) return { why: 'مفيش مشغّل' };
    window.__dbg = [];
    const a = box._audio;
    ['play','playing','ended','error','waiting','stalled','suspend','emptied','abort']
      .forEach(ev => a.addEventListener(ev, () =>
        window.__dbg.push(ev + ' t=' + Math.round(a.currentTime * 100) / 100)));
    const _p = a.pause.bind(a);
    a.pause = function(){ window.__dbg.push('PAUSE@'+Math.round(a.currentTime*100)/100+' | '+(new Error().stack||'').split(String.fromCharCode(10)).slice(1,5).join(' << ')); return _p(); };
    box.querySelector('.lc-v-play').click();
    await new Promise(r => setTimeout(r, 5000));
    return { src: box.getAttribute('data-src'), dur: String(a.duration),
             played: Math.round(a.currentTime * 100) / 100, paused: a.paused,
             ended: a.ended, dbg: window.__dbg };
  });
  await page.screenshot({ path: path.join(OUT, 'chat-wav.png') });
  console.log(JSON.stringify({ peer, sent, out, logs }, null, 2));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
