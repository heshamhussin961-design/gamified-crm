/* يبعت صوت حقيقي من متصفح حقيقي ويتأكد إنه بيشتغل لآخره */
const fs=require('fs'),path=require('path');
const {chromium}=require('playwright-core');
const OUT='C:/Users/hussi/AppData/Local/Temp/claude/f--cyber-tools-gamified-crm/6fbe45d7-335b-403d-b5f1-c8822b1dde65/scratchpad';
function creds(){const o={};for(const l of fs.readFileSync('.env.e2e','utf8').split(/\r?\n/)){const m=l.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)$/);if(m)o[m[1]]=m[2].trim();}return o;}
(async()=>{
  const c=creds();
  const b=await chromium.launch({channel:'msedge',headless:true,args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--autoplay-policy=no-user-gesture-required']});
  const ctx=await b.newContext({viewport:{width:420,height:900},permissions:['microphone']});
  const page=await ctx.newPage();
  const errs=[];
  page.on('pageerror',e=>errs.push('ERR '+e.message.slice(0,120)));
  await page.addInitScript(()=>{try{localStorage.setItem('ob_admin_done','1');localStorage.setItem('alsaeb_lang','en');}catch(e){}});
  await page.goto('https://al-saeb-crm.online/admin',{waitUntil:'domcontentloaded'});
  await page.fill('input[type=email]',c.E2E_EMAIL);
  await page.fill('input[type=password]',c.E2E_PASSWORD);
  await page.click('button[type=submit]');
  await page.waitForFunction(()=>{const v=document.getElementById('app-view');return v&&!v.classList.contains('hidden');},{timeout:40000});
  await page.waitForTimeout(4500);

  await page.click('#livechat-btn'); await page.waitForTimeout(2500);
  const peers=await page.$$('#lc-list [data-peer], #lc-list > div');
  await page.evaluate(()=>{const el=document.querySelector('#lc-list').firstElementChild; if(el) el.click();});
  await page.waitForTimeout(2500);

  const box0 = await page.$('.lc-voice');
  if(!box0){ await page.click('#lc-record'); await page.waitForTimeout(6000);
    const sb = await page.$('#lc-rec-send, #lc-rec-stop, #lc-send-voice');
    if(sb) await sb.click(); await page.waitForTimeout(6000); }

  const meta = await page.evaluate(async()=>{
    const box=document.querySelector('.lc-voice'); if(!box) return {ok:false};
    const src=box.getAttribute('data-src');
    const h=await fetch(src,{credentials:'same-origin'}); const b=await h.blob();
    return {ok:true,src,ctype:h.headers.get('content-type'),bytes:b.size,storedDur:box.getAttribute('data-dur')};
  });
  await page.click('.lc-v-play');                 // ضغطة حقيقية = إيماءة مستخدم
  await page.waitForTimeout(9000);
  const info = Object.assign(meta, await page.evaluate(()=>{
    const a=document.querySelector('.lc-voice')._audio;
    return {played:a?Math.round(a.currentTime*10)/10:null, paused:a?a.paused:null,
            ended:a?a.ended:null, dur:a?String(a.duration):null};
  }));
  await page.screenshot({path:path.join(OUT,'chat-voice.png')});
  console.log(JSON.stringify({info,errs},null,2));
  await b.close();
})().catch(e=>{console.error(e);process.exit(1);});
