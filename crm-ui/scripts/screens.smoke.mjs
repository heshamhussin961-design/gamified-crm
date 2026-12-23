// Offline browser sweep. Serve the built assets from disk and fulfill every
// request locally. No live CRM, login, notifications or external providers.
import assert from 'node:assert/strict';
import {chromium} from 'playwright-core';
import {readFileSync, existsSync} from 'node:fs';
import {resolve, sep} from 'node:path';
import {pages, views} from './screens.mjs';
import {roleAllows, legacyDestination} from '../src/pageAccess.ts';

const dist = resolve(process.argv[2] || 'dist');
assert.ok(existsSync(resolve(dist, 'index.html')));
const origin = 'http://127.0.0.1:17804';
const rules = JSON.parse(readFileSync(new URL('../../tests/route_table.golden.json',import.meta.url),'utf8'));
const roles = ['owner','admin','manager','sales_agent','telesales','accountant'];
const problems = new Set();
const browser = await chromium.launch({channel: process.env.CHROME_CHANNEL || 'chrome'});
const now = '2026-12-23T11:00:00Z';
const sharedData = {
  '/api/reports/master': {period_days:30, period_start:'2026-11-24', period_end:'2026-12-23',
    leads:{total:1234}, financial:{deals:37, sales_total:123456, commission_total:3456, revenue_total:123, expense_total:25, net_profit:98}},
  '/api/reports/sections': {sections:[]},
  '/api/leads/sample': {lead:{id:'sample',name:'QA',full_name:'QA',status:'new'}, messages:[]},
  '/api/offplan/sample': {project:{id:'sample', name:'QA'}},
  '/api/agent/workflows': {desks:[],workflows:[]},
  '/api/agent/workflows/readiness': {unlimited_spend:true},
  '/api/accounts/overview': {kpis:{revenue:3456,collected:1200,outstanding:2256,net_profit:1175,expenses:25,deal_volume:123456}},
  '/api/admin/system-health': {
  generated_at: now,
  operations: {
    sources: {
      dari: { state: 'failed', reason: 'dari_counter_missing', last_attempt: now, last_success: '2026-12-20T06:15:00Z' },
      dxbinteract: { state: 'disabled', reason: 'source_access_warning' },
      reelly: { state: 'current', last_attempt: now, last_success: now },
    },
    agents: { known: true, blocked: 1, needs_review: 2, waiting: 11, in_progress: 3, available: true, last_seen: now },
  },
  whatsapp: { known: true, accounts: [], cloud_configured: true, last_timeline_outbound: now },
  backup: { known: true, ok: true, at: now, stale: false, remote: true, remote_uploaded: null, copies: 7 },
  server_errors: { known: true, last_24h: 245, recent: [{ message: 'private-info' }] },
  client_errors: { errors: 2, page_dead: 0, resource: 1 },
},
};
async function sweep(role, width, lang, legacy) {
  const context = await browser.newContext({viewport:{width,height:890},serviceWorkers:'block'});
  await context.addCookies([{name:'sa_li',value:'1',url:origin}]);
  await context.addInitScript(({origin,lang})=>{
    if(location.origin===origin) localStorage.setItem('barq-lang',lang);
  },{origin,lang});
  const me = {role,id:'sample',full_name:'QA',perms:{marketing:['owner','admin'].includes(role)}};
  let screen='', reads=[], ran=0, blocked=0, firstLoad;
  const issue = msg=>problems.add(role+' '+screen+' '+String(msg).slice(0,140));
  await context.route('**/*',async route=>{
    const req=route.request(), url=new URL(req.url()), path=url.pathname;
    if (url.origin!==origin) return route.abort();
    if (path.startsWith('/api/')) {
      if (req.method()==='GET') {
        reads.push(path);
        const rule=rules.find(item=>item.rule===path && item.methods.includes('GET'));
        const guard=rule?.guards.find(g=>g.startsWith('@check_role('));
        const alias=role==='owner'?'admin':role==='telesales'?'sales_agent':role;
        if (guard && ![alias,role].some(r=>guard.includes("'"+r+"'") || guard.includes('"'+r+'"'))) issue(path+' '+guard);
      }
      if(path==='/api/config') return route.fulfill({json:{branding:{company_name:'QA'}}});
      const data=path==='/api/me'?{employee:me,perms:me.perms}:sharedData[path]||{};
      return route.fulfill({json:{status:'success',data}});
    }
    const file=resolve(dist,req.isNavigationRequest()?'index.html':path.replace(/^\/app\//,''));
    if (!file.startsWith(dist+sep)||!existsSync(file)) return route.abort();
    return route.fulfill({path:file});
  });
  const page=await context.newPage();
  page.on('pageerror',err=>issue(err.message));
  page.on('console',msg=>{if(msg.type()==='error' && !/Failed to load resource|ERR_FAILED|ERR_ABORTED/.test(msg.text())) issue(msg.text());});
  const routes=legacy ? views.map(name=>[name,'/#'+(name==='lead-detail'?'lead-detail/sample':name)])
    : [...pages,['notifications','/notifications'],['leads','/leads/sample'],['offplan','/offplan/sample']];
  let first=true, previousAllowed=false;
  for(const [name,link] of routes) {
    const uri='/app'+link;
    const path=legacy?legacyDestination(link.slice(1),pages):link;
    const expected=legacy?[...pages].find(([,p])=>p===path.split('?')[0] || p==='/leads'&&path.startsWith('/leads/'))[0]:name;
    const allowed=roleAllows(me,expected);
    // A nested accounts tab can still be loading when we leave an allowed screen.
    // Start each run of refused links with a clean document, including a real deep link.
    const coldDenied = previousAllowed && !allowed;
    if (coldDenied) await page.goto('about:blank');
    screen=name;
    reads=[];
    const start=Date.now();
    if(first || coldDenied) await page.goto(origin+uri,{waitUntil:'domcontentloaded'});
    else await page.evaluate(uri=>{
      history.pushState({},'',uri);
      dispatchEvent(new PopStateEvent('popstate'));
    },uri);
    try {
      await page.waitForFunction(({target,expected,allowed})=>{
        const dest=new URL(target,location.origin);
        if(location.pathname.replace(/\/$/,'')!==dest.pathname.replace(/\/$/,'') || location.hash ||
           (dest.search && location.search!==dest.search))return false;
        const root=document.querySelector(allowed?'[data-screen="'+expected+'"]':'[data-screen-denied="'+expected+'"]');
        return !!root && !!root.getClientRects().length && !!root.firstElementChild;
      },{target:'/app'+path,expected,allowed},{timeout:first||coldDenied?8500:3500});
      if(first) firstLoad=Date.now()-start;
      if ((expected==='accounts' && allowed) || (role==='accountant' && expected==='dashboard')) {
        await page.locator('[data-screen] .ant-tabs').first().waitFor({timeout:3000});
      }
      await page.waitForTimeout(95);
      if(allowed) {
        ran++;
        if(expected==='master-report') {
          const body=await page.locator('[data-screen="master-report"]').innerText();
          for(const text of ['2026-11-24','2026-12-23','37']) if(!body.includes(text)) issue('missing report value '+text+' '+body.slice(0,70));
        }
      } else {
        blocked++;
        const invalid=reads.filter(p=>!['/api/me','/api/config','/api/my/notifications','/api/workflows','/api/me/today','/api/company/brand-logo','/api/live','/api/access'].includes(p));
        if(invalid.length) issue('denied screen made reads '+invalid.join(','));
      }
      if(role==='accountant' && reads.some(p=>p==='/api/me/today'||p.startsWith('/api/leads')||p==='/api/admin/dashboard/stats')) issue('accountant requested lead data');
    } catch(e) {
      issue('failed '+page.url()+' '+await page.locator('body').innerText().then(t=>t.slice(-65))+' '+e.message);
      if(await page.locator('#root').innerText().then(t=>!t.length)) {first=true;continue;}
    }
    previousAllowed=allowed;
    first=false;
  }
  console.log({role,width,lang,legacy,ran,blocked,firstLoad});
  if(ran+blocked!==routes.length) issue('incomplete route coverage');
  await context.close();
}
try {
  const targets=[...roles.map((role,i)=>[role,i%2?390:1440,i%2?'en':'ar',false]),['owner',390,'en',true]];
  for(let i=0;i<targets.length;i+=2) await Promise.all(targets.slice(i,i+2).map(t=>sweep(...t)));
} finally { await browser.close(); }
for(const problem of problems) console.error(problem);
assert.equal(problems.size,0,'browser screen or access errors');
