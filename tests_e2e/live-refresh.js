#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  التحديث التلقائي — البيانات، النسخة، والحارس اللي بيوقّفهم
 * ══════════════════════════════════════════════════════════════════
 *
 *  ⚠️ الفحص التالت هو أهم واحد هنا، مش الأول.
 *
 *  آخر مرة كان فيه تحديث تلقائي غير محسوب، النظام كله وقف: نبضة كل
 *  ٥ ثواني بفحص ظهور مكسور، وكل نبضة بتسحب ٢٠ ألف صف. الفريق حسّها
 *  «تهنيج». فالخطر هنا مش إن التحديث مايشتغلش — الخطر إنه يشتغل
 *  كتير أو يقاطع المستخدم وهو شغّال.
 *
 *  عشان كده الفحوصات بتسأل التلاتة مع بعض:
 *    · بيتحدّث فعلاً؟
 *    · **بيقف لما المستخدم يكتب أو يحدّد صفوف؟**
 *    · والتردد لسه معقول؟ (سقف صريح — مش «بيشتغل يبقى تمام»)
 *
 *  ─── التشغيل ───
 *      E2E_EMAIL=... E2E_PASSWORD=... node tests_e2e/live-refresh.js
 * ══════════════════════════════════════════════════════════════════ */
'use strict';
const { chromium } = require('playwright-core');
const URL = 'https://al-saeb-crm.online';
const G='\x1b[32m',R='\x1b[31m',D='\x1b[2m',B='\x1b[1m',X='\x1b[0m';
const res=[];
const ok=(t,e)=>{res.push(1);console.log('  '+G+'✓'+X+' '+t+(e?D+'  — '+e+X:''));};
const bad=(t,e)=>{res.push(0);console.log('  '+R+'✗'+X+' '+t+(e?D+'  — '+e+X:''));};

(async()=>{
  const b=await chromium.launch({channel:'msedge',headless:true});
  const ctx=await b.newContext({viewport:{width:1500,height:950}});
  const p=await ctx.newPage();
  const calls=[];
  p.on('request',r=>{const u=r.url();if(u.includes('/api/'))calls.push(u.replace(URL,''));});

  await p.addInitScript(()=>{try{localStorage.setItem('ob_admin_done','1');}catch(e){}});
  await p.goto(URL+'/admin',{waitUntil:'domcontentloaded'});
  await p.waitForSelector('input[type=email]',{timeout:30000});
  await p.fill('input[type=email]',(process.env.E2E_EMAIL || process.env.E));
  await p.fill('input[type=password]',(process.env.E2E_PASSWORD || process.env.P));
  await p.click('button[type=submit]');
  await p.waitForFunction(()=>{const v=document.getElementById('app-view');return v&&!v.classList.contains('hidden');},{timeout:45000});
  await p.waitForTimeout(4000);

  console.log(B+'\n١) ختم النسخة'+X);
  const srv = await p.evaluate(async()=>{try{return (await (await fetch('/api/build',{cache:'no-store'})).json()).build;}catch(e){return null;}});
  const mine = await p.evaluate(()=>typeof _myBuild!=='undefined'?_myBuild:null);
  srv ? ok('/api/build شغّال', srv) : bad('/api/build مش راجع');
  mine ? ok('الصفحة عارفة نسختها', mine) : bad('_myBuild فاضي — المراقبة مش متسلّحة');
  (srv&&mine&&srv===mine) ? ok('النسخة اللي على الشاشة = المنشورة') : bad('النسخ مختلفة', mine+' vs '+srv);

  console.log(B+'\n٢) شريط «فيه تحديث» بيطلع لما النسخة تتغيّر'+X);
  // نغيّر ختم الصفحة بإيدينا ونشغّل الفحص — نفس اللي بيحصل بعد نشر
  const barred = await p.evaluate(async()=>{
    _myBuild='قديم-'+Date.now();
    // نخلّي الصفحة «مشغولة» عشان مايعملش reload ويقطع الاختبار
    const t=document.createElement('input'); t.type='text'; t.value='شغل مفتوح'; t.id='__busy';
    (document.querySelector('.view:not(.hidden)')||document.body).appendChild(t);
    await _checkBuild();
    const bar=document.getElementById('rd-update-bar');
    const out = bar ? bar.innerText.replace(/\s+/g,' ').trim() : null;
    t.remove();
    return out;
  });
  barred ? ok('الشريط طلع', barred) : bad('الشريط مطلعش');

  console.log(B+'\n٣) الحارس: مابنقاطعش المستخدم وهو شغّال'+X);
  const guard = await p.evaluate(()=>{
    const view=document.querySelector('.view:not(.hidden)')||document.body;
    const clean=_safeToAutoRefresh();
    const i=document.createElement('input'); i.type='text'; i.value='بيكتب'; view.appendChild(i);
    const typing=_safeToAutoRefresh(); i.remove();
    const c=document.createElement('input'); c.type='checkbox'; c.checked=true; view.appendChild(c);
    const picking=_safeToAutoRefresh(); c.remove();
    return {clean,typing,picking};
  });
  guard.clean ? ok('شاشة نضيفة → التحديث مسموح') : bad('شاشة نضيفة → اتمنع بالغلط');
  !guard.typing ? ok('فيه نص في خانة → التحديث اتمنع') : bad('اتحدّث والمستخدم كاتب!');
  !guard.picking ? ok('صفوف متحدّدة → التحديث اتمنع') : bad('اتحدّث والمستخدم محدّد صفوف!');

  console.log(B+'\n٤) البيانات بتتحدّث لوحدها (٤٥ث)'+X);
  await p.evaluate(()=>{ if(document.getElementById('rd-update-bar'))document.getElementById('rd-update-bar').remove(); navigate('leads'); });
  await p.waitForTimeout(5000);
  calls.length=0;
  console.log(D+'   بنستنى ٥٠ ثانية على شاشة الليدز من غير ما نلمس حاجة…'+X);
  await p.waitForTimeout(50000);
  const refreshed = calls.filter(u=>u.startsWith('/api/leads')).length;
  refreshed>0 ? ok('الشاشة حدّثت نفسها', refreshed+' نداء لليدز في ٥٠ث')
              : bad('مفيش تحديث تلقائي حصل');
  // ومش كتير — الدرس القديم
  refreshed<=4 ? ok('التردد معقول — مش رجعنا للتهنيج', refreshed+' نداء بس')
               : bad('تردد عالي جداً', refreshed+' نداء');

  console.log(B+'\n٥) نظافة'+X);
  const errs=[];
  p.on('pageerror',e=>errs.push(e.message));
  await p.waitForTimeout(1000);
  errs.length?bad('فيه أخطاء',errs[0]):ok('مفيش أخطاء');

  await b.close();
  const pass=res.filter(Boolean).length,fail=res.length-pass;
  console.log(D+'\n'+'─'.repeat(60)+X);
  console.log((fail?R+B+'✗ '+fail+' سقط من '+res.length:G+B+'✓ '+pass+' فحص — التحديث التلقائي شغّال')+X);
  process.exit(fail?1:0);
})().catch(e=>{console.error(R+'وقع: '+e.message+X);process.exit(1);});
