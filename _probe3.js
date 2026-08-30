/* اختبار فاصل: عنصر <audio> خام من غير أي كود من مشغّلنا.
   لو ده كمان بينتهي عند صفر → المشكلة في المتصفح/البيئة.
   لو ده شغّال → المشكلة في المشغّل بتاعنا. */
const fs = require('fs');
const { chromium } = require('playwright-core');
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
  const page = await (await b.newContext()).newPage();
  const logs = [];
  page.on('console', m => { if (m.type() === 'error') logs.push(m.text().slice(0, 160)); });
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
  await page.waitForTimeout(4000);

  const out = await page.evaluate(async () => {
    const tok = (await window.supabase.auth.getSession()).data.session.access_token;
    const cj = await (await fetch('/api/chat/conversations', { headers: { Authorization: 'Bearer ' + tok } })).json();
    const peer = ((cj.data || cj).conversations || [])[0].id;
    const mj = await (await fetch('/api/chat/messages/' + peer, { headers: { Authorization: 'Bearer ' + tok } })).json();
    const msgs = ((mj.data || mj).messages || []).filter(m => m.voice_url);
    if (!msgs.length) return { why: 'مفيش رسايل صوتية' };
    const src = msgs[msgs.length - 1].voice_url;

    async function run(label, url) {
      const a = new Audio(url);
      const ev = [];
      ['play', 'playing', 'ended', 'error', 'waiting'].forEach(e =>
        a.addEventListener(e, () => ev.push(e + '@' + Math.round(a.currentTime * 100) / 100)));
      try { await a.play(); } catch (e) { ev.push('playRejected:' + e.name); }
      await new Promise(r => setTimeout(r, 4000));
      return { label, dur: String(a.duration), t: Math.round(a.currentTime * 100) / 100,
               paused: a.paused, ended: a.ended, ev };
    }

    const direct = await run('رابط مباشر', src);
    const blobUrl = URL.createObjectURL(await (await fetch(src, { credentials: 'same-origin' })).blob());
    const viaBlob = await run('blob', blobUrl);
    // نسخة طبق الأصل من خطوات مشغّلنا، مرة من غير القياس ومرة معاه
    async function ours(withProbe){
      const objUrl = URL.createObjectURL(await (await fetch(src,{credentials:'same-origin'})).blob());
      const a = new Audio(); a.preload='auto'; a.src = objUrl;
      const ev=[]; ['play','playing','ended','error','waiting'].forEach(e=>
        a.addEventListener(e,()=>ev.push(e+'@'+Math.round(a.currentTime*100)/100)));
      if (withProbe){
        const p = new Audio(objUrl);
        const onT=()=>{ if(p.duration!==Infinity){ p.removeEventListener('timeupdate',onT); try{p.src='';}catch(e){} } };
        p.addEventListener('timeupdate',onT);
        try{ p.currentTime=1e6; }catch(e){}
      }
      try{ await a.play(); }catch(e){ ev.push('rej:'+e.name); }
      await new Promise(r=>setTimeout(r,4000));
      return { withProbe, dur:String(a.duration), t:Math.round(a.currentTime*100)/100, ended:a.ended, ev };
    }
    const noProbe = await ours(false);
    const withProbe = await ours(true);
    return { src, direct, viaBlob, noProbe, withProbe };
  });
  console.log(JSON.stringify({ out, logs }, null, 2));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
