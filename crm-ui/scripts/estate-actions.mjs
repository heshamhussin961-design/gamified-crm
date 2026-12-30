// Browser interactions for the 30 legacy destinations that only had navigation
// coverage. No listening port, real login, storage, provider or mutation is used.
// Run from crm-ui with node scripts/estate-actions.mjs <built dist> [report.json].
import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';
import { readFileSync, existsSync, writeFileSync } from 'node:fs';
import { resolve, sep } from 'node:path';
import { pages } from './screens.mjs';
import { legacyDestination } from '../src/pageAccess.ts';

const dist = resolve(process.argv[2] || 'dist');
assert.ok(existsSync(resolve(dist, 'index.html')));
const origin = 'http://127.0.0.1:17808';
const me = {role:'owner', id:'sample', full_name:'QA Owner', perms:{marketing:true}};
const staff = {id:'rep', full_name:'QA Sales', role:'sales_agent', is_active:true};
const stamp = '2026-12-22T10:00:00Z';
const team = Array.from({length: 12}, (_,i) => ({id:'employee'+i, full_name:'QA User '+(i+1),
  name:'QA User '+(i+1), role:'sales_agent', total_leads:101+i, calls:15+i, messages:5+i,
  deals:i, by_status:{new:i+1}, up_to_date:i<10, last_seen_at:stamp}));
const fixture = {
  '/api/me': {employee:me, perms:me.perms},
  '/api/employees/names': {employees:[me,staff]},
  '/api/admin/employees': {employees:[staff]},
  '/api/admin/employees/report': {report:team},
  '/api/admin/client-versions': {employees:team, up_to_date:10, outdated:2},
  '/api/admin/database/stats': {tables:[{name:'qa_tasks', count:17},{name:'qa_employees',count:81}]},
  '/api/admin/ads/live-summary': {ok:true,configured:true},
  '/api/admin/ads': {campaigns:[{id:'campaign', name:'QA Tracked', status:'active'}]},
  '/api/wa/accounts': {accounts:[{id:'wa', status:'disconnected'}]},
  '/api/webhooks': {webhooks:[{id:'hook',is_active:true,url:'https://example.invalid/qa-events',events:[]}]},
  '/api/documents': {documents:[{id:'doc1',title:'QA Budget',file_name:'budget.pdf'},
    {id:'doc2',title:'QA Lease',file_name:'lease.pdf'}]},
  '/api/admin/attendance': {records:[{id:'entry',employees:staff,total_hours:7.25,gps_verified:true}]},
  '/api/admin/attendance/monthly': {summary:[{employee_id:'rep',full_name:staff.full_name,days_present:18,total_hours:125.5}]},
  '/api/admin/audit-log': {entries:[{id:'entry',created_at:stamp,admin:me,action:'qa_event',details:{note:'QA Detail'}}]},
  '/api/admin/bot/conversations': {conversations:[{id:'bot',customer_name:'QA Chat',state:'active',last_message_at:stamp}]},
  '/api/admin/bot/conversations/bot/messages': {messages:[{role:'user',content:'QA Question'},{role:'assistant',content:'QA Answer'}]},
  '/api/developers': {developers:[{id:'dev',name:'QA Builder',default_commission_rate:7}]},
  '/api/feed': {events:[{id:'new',title:'QA Closed',message:'QA transaction',created_at:stamp}]},
  '/api/admin/job-applications': {applications:[{id:'application', applicant_name:'QA Applicant',status:'pending'}]},
  '/api/lead-pool': {leads:[{id:'lead', name:'QA Prospect',full_name:'QA Prospect',status:'new'}],total:1},
  '/api/lead-pool/mine': {leads:[],total:0},
  '/api/rotation-rules': {rules:[{id:'rule',name:'QA Rule',agents:['rep'],active:true}]},
  '/api/owners': {owners:[]},
  '/api/custom-fields': {fields:[]},
  '/api/external-sales': {external_sales:[]},
  '/api/projects': {projects:[]},
  '/api/offplan/catalog/map': {projects:[],total:0},
};
const queue = [{id:'flow1', title:'QA Approval',status:'pending',requester:staff},
               {id:'flow2', title:'QA Reject',status:'pending',requester:staff}];
const mutations = {
  'PATCH /api/developers/dev/commission-rate': v => Object.assign(fixture['/api/developers'].developers[0],v),
  'PATCH /api/webhooks/hook': v => Object.assign(fixture['/api/webhooks'].webhooks[0],v),
  'PATCH /api/rotation-rules/rule': v => Object.assign(fixture['/api/rotation-rules'].rules[0],v),
  'PATCH /api/admin/job-applications/application/status': v => Object.assign(fixture['/api/admin/job-applications'].applications[0],v),
  'PATCH /api/me/profile': v => Object.assign(me,v),
  'POST /api/custom-fields': v => fixture['/api/custom-fields'].fields.push({id:'field',...v}),
  'POST /api/external-sales': v => fixture['/api/external-sales'].external_sales.push({id:'broker',...v}),
  'POST /api/owners': v => fixture['/api/owners'].owners.push({id:'owner',...v}),
  'POST /api/projects': v => fixture['/api/projects'].projects.push({id:'proj',...v}),
  'DELETE /api/projects/proj': () => {fixture['/api/projects'].projects=[];},
  'POST /api/leads/bulk-assign': () => {},
  'POST /api/lead-pool/claim': () => {
    fixture['/api/lead-pool/mine']=fixture['/api/lead-pool'];
    fixture['/api/lead-pool']={leads:[],total:0};
  },
  'POST /api/partnerships/invite': () => {},
  'POST /api/power-hours/activate': () => {},
  'POST /api/workflows/flow1/approve': () => {queue[0].status='approved';},
  'POST /api/workflows/flow2/reject': () => {queue[1].status='rejected';},
};
function response(url) {
  const path=url.pathname, param=name=>url.searchParams.get(name);
  if(path==='/api/workflows')return {workflows:queue.filter(x=>x.status===param('status'))};
  if(path==='/api/admin/activity/overview')return {employees:[{employee_id:'rep', employee_name:'QA Activity '+param('days')}]};
  if(path==='/api/leaderboard')return {leaderboard:[{employee_id:'rep',rank:1,employees:{full_name:'QA '+param('period'),level:5}}]};
  return fixture[path] || {};
}
const report=[];
const browser=await chromium.launch({channel: process.env.CHROME_CHANNEL || 'chrome'});
async function exercise(key, label, check) {
  const url=legacyDestination('#'+key,pages);
  const screen=[...pages].find(([,p])=>p===url.split('?')[0])[0];
  const ctx=await browser.newContext({viewport:{width:1510,height:997},serviceWorkers:'block'});
  await ctx.addCookies([{name:'sa_li',value:'1',url:origin}]);
  await ctx.addInitScript(()=>localStorage.setItem('barq-lang','ar'));
  const issues=[], writes=[];
  const routeName='/app'+url;
  await ctx.route('**/*',async route=>{
    const req=route.request(),u=new URL(req.url()),path=u.pathname;
    if(u.origin!==origin){
      // Local, blank map tiles. No connection to a third-party tile server.
      if(req.resourceType()==='image' && u.hostname.endsWith('.tile.openstreetmap.org'))
        return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>'});
      return route.abort();
    }
    if(path.startsWith('/api/')){
      if(path==='/api/config') return route.fulfill({json:{branding:{company_name:'QA'}}});
      if(req.method()!=='GET'){
        const tag=req.method()+' '+path;
        if(!Object.hasOwn(mutations,tag)) {
          issues.push('unexpected write '+tag+(path==='/api/_clientlog'?' '+String(req.postData()).slice(0,180):''));
          return route.fulfill({status:400,json:{message:'Write outside test scope'}});
        }
        const body=req.postData()?req.postDataJSON():{};
        writes.push({tag,body});
        mutations[tag](body);
        return route.fulfill({json:{status:'success',data:{}}});
      }
      return route.fulfill({json:{status:'success',data:response(u)}});
    }
    const file=resolve(dist,req.isNavigationRequest()?'index.html':path.replace(/^\/app\//,''));
    if(!file.startsWith(dist+sep)||!existsSync(file))return route.abort();
    return route.fulfill({path:file});
  });
  const page=await ctx.newPage();
  page.setDefaultTimeout(4000);
  page.on('pageerror',e=>issues.push(String(e.message).slice(0,200)));
  const root=page.locator('[data-screen="'+screen+'"]');
  const view=(value,scope=root)=>scope.getByText(value,{exact:true}).first();
  const see=(value,scope=root)=>view(value,scope).waitFor();
  const click=(value,scope=root)=>view(value,scope).click();
  const modal=page.locator('.ant-modal:visible');
  const submit=async fields=>{
    await modal.waitFor();
    for(const [name,value] of Object.entries(fields)) await modal.locator('#'+name).fill(value);
    await modal.locator('.ant-modal-footer .ant-btn-primary').click();
    await modal.waitFor({state:'hidden'});
  };
  const post=async(tag,action,expected={})=>{
    const count=writes.length;
    const [res]=await Promise.all([page.waitForResponse(r=>r.request().method()+' '+new URL(r.url()).pathname===tag),action()]);
    assert.equal(res.status(),200);
    assert.equal(writes.length,count+1);
    assert.equal(writes.at(-1).tag,tag);
    for(const [k,v] of Object.entries(expected))assert.deepEqual(writes.at(-1).body[k],v,k);
  };
  const read=async(path,action)=>{
    const [res]=await Promise.all([page.waitForResponse(r=>{
      const u=new URL(r.url());
      return r.request().method()==='GET'&&(u.pathname+u.search).startsWith(path);
    }),action()]);
    assert.equal(res.status(),200);
  };
  try {
    await page.goto(origin+routeName,{waitUntil:'domcontentloaded',timeout:10000});
    await root.waitFor({timeout:7500});
    await check({page,root,see,click,view,post,read,submit,modal,writes});
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true)))));
  } catch(e){
    issues.push(String(e.message).slice(0,285));
    console.error(key,'DOM',await page.locator('body').innerText().then(t=>t.slice(-310)));
  } finally {
    await ctx.close();
  }
  console.log(issues.length?'FAIL':'PASS',key,...issues);
  report.push({key,route:routeName,label,writes:writes.map(x=>x.tag),issues});
}
const cases=[
 ['activity','Change the period and open employee sessions',async({see,click,read})=>{
   await see('QA Activity 7');
   await click('شهر'); await see('QA Activity 30');
   await read('/api/admin/activity/sessions/rep?days=30',()=>click('QA Activity 30'));
 }],
 ['ads','Switch from the Meta account to tracked campaigns',async({click,see})=>{
   await click('الحملات المتتبّعة'); await see('QA Tracked');
 }],
 ['archive','Filter files and restore the hidden entry',async({root,view,see})=>{
   const box=root.getByPlaceholder('دوّر في الملفات');
   await see('QA Budget'); await see('QA Lease');
   await box.fill('lease'); await view('QA Budget').waitFor({state:'hidden'});
   await see('QA Lease'); await box.clear(); await see('QA Budget');
 }],
 ['att-monthly','Check the monthly total and switch to the day view',async({click,see})=>{
   await see('125.5'); await click('يوم'); await see('7.3');
 }],
 ['attendance','Check the day hours and switch to the month view',async({click,see})=>{
   await see('7.3'); await click('الشهر'); await see('125.5');
 }],
 ['audit','Expand the admin audit row and check its event data',async({root,see})=>{
   await see('qa_event'); await root.locator('.ant-table-row-expand-icon').first().click();
   await root.locator('pre').filter({hasText:'QA Detail'}).waitFor();
 }],
 ['bot-chats','Read both sides of a test conversation without sending',async({page,click,see})=>{
   await click('QA Chat'); await page.locator('.chat-bubble').filter({hasText:'QA Question'}).waitFor();
   await page.locator('.chat-bubble').filter({hasText:'QA Answer'}).waitFor();
 }],
 ['client-versions','Page to older app versions and check the status',async({root,see})=>{
   await see('QA User 1'); await root.locator('.ant-pagination-next button').click();
   await see('QA User 11'); await root.locator('tr').filter({hasText:'QA User 11'}).locator('.ant-tag-red').waitFor();
 }],
 ['customfields','Validate a missing field then create and read the field',async({click,modal,submit,see,post,writes})=>{
   await click('حقل جديد'); await modal.locator('.ant-modal-footer .ant-btn-primary').click();
   await modal.locator('.ant-form-item-explain-error').first().waitFor(); assert.equal(writes.length,0);
   const fields={field_label:'QA Custom',field_name:'qa_custom'};
   await post('POST /api/custom-fields',()=>submit(fields),fields); await see('qa_custom');
 }],
 ['database','Check row totals, cancel a backup request, then open monitoring',async({root,page,click,see,writes})=>{
   await see('98'); await click('نسخة احتياطية');
   await page.locator('.ant-popconfirm:visible .ant-btn-default').click();
   assert.equal(writes.length,0); await root.locator('a[href="/app/health"]').click();
   await page.waitForURL(origin+'/app/health');
 }],
 ['developers','Edit commission percentage and verify the write payload',async({root,post,see})=>{
   await see('QA Builder'); const box=root.getByRole('spinbutton').first();
   await box.fill('9'); await post('PATCH /api/developers/dev/commission-rate',()=>box.press('Tab'),{rate:9,default_commission_rate:9});
 }],
 ['distribute','Submit a round-robin limit of seven',async({root,post,click})=>{
   await root.locator('#limit').fill('7');
   await post('POST /api/leads/bulk-assign',()=>click('وزّع دلوقتي'),{limit:7});
 }],
 ['emp-report','Page to the next employee and check assigned leads',async({root,see})=>{
   await see('QA User 1'); await root.locator('.ant-pagination-next button').click();await see('QA User 11');
   await see('111',root.locator('tr').filter({hasText:'QA User 11'}));
 }],
 ['external-sales','Add an external broker and read it back',async({post,submit,click,see})=>{
   await click('إضافة');const fields={name:'QA Broker',company_name:'QA Company'};
   await post('POST /api/external-sales',()=>submit(fields),fields);await see('QA Broker');
 }],
 ['feed','Verify latest activity data, then reload changed data',async({page,root,see})=>{
   await see('QA Closed'); await root.getByText('QA transaction',{exact:false}).first().waitFor();
   fixture['/api/feed'].events=[{id:'next',title:'QA Next',created_at:stamp}];await page.reload();await see('QA Next');
 }],
 ['game-events','Set the duration for an event and trigger activation',async({root,post,click})=>{
   await root.getByRole('spinbutton').first().fill('35');
   await post('POST /api/power-hours/activate',()=>click('شغّل'),{duration:35});
 }],
 ['integrations','Display mixed Meta, WhatsApp and webhook statuses; refresh after reconnect',async({page,root,see})=>{
   const wa=root.locator('.ant-card').filter({hasText:'واتساب QR'}).first();
   await see('مش متوصّل',wa);
   await see('متوصّل',root.locator('.ant-card').filter({hasText:'إعلانات ميتا'}).first());
   await see('متوصّل',root.locator('.ant-card').filter({hasText:'Zapier'}).first());
   fixture['/api/wa/accounts'].accounts[0].status='connected'; await page.reload(); await see('متوصّل',wa);
 }],
 ['job-apps','Open an applicant and move the application into screening',async({root,page,click,post})=>{
   await click('QA Applicant'); await page.locator('.ant-drawer:visible .ant-drawer-close').click();
   await root.locator('.ant-select-selector').click();
   await post('PATCH /api/admin/job-applications/application/status',()=>click('بيتراجع',page.locator('.ant-select-dropdown:visible')),{status:'screening'});
 }],
 ['lead-pool','Claim the selected lead and open the personal pool',async({root,post,click,see})=>{
   await root.locator('tr[data-row-key="lead"] .ant-checkbox-input').check();
   await post('POST /api/lead-pool/claim',()=>click('استلم المحدد'),{lead_ids:['lead']});
   await click('اللي استلمتها'); await see('QA Prospect');
 }],
 ['leaderboard','Switch from monthly standings to weekly standings',async({click,see})=>{
   await see('QA monthly'); await click('الأسبوع'); await see('QA weekly');
 }],
 ['map','Use rental listing controls and change map zoom',async({click,root})=>{
   await click('العقارات');await root.locator('.ant-segmented-item-selected').filter({hasText:'العقارات'}).waitFor();
   const map=root.locator('.leaflet-container');
   await map.locator('.leaflet-control-zoom-in').click();await map.locator('.leaflet-control-zoom-out').waitFor();
 }],
 ['my-account','Change the test profile job title',async({root,post,click})=>{
   await root.locator('#job_title').fill('QA Sales Lead');
   await post('PATCH /api/me/profile',()=>click('حفظ'),{job_title:'QA Sales Lead'});
 }],
 ['owners','Check spreadsheet link, add a landlord, open its card',async({root,page,click,post,submit,see})=>{
   await root.locator('a[href="/api/owners/template"]').waitFor();
   await click('مالك جديد');const fields={name:'QA Landlord',email:'owner@example.invalid'};
   await post('POST /api/owners',()=>submit(fields),fields);
   await click('QA Landlord');await see('owner@example.invalid',page.locator('.ant-drawer:visible'));
 }],
 ['partnerships','Check required partner, then submit equal commission shares',async({page,root,post,click,writes})=>{
   await click('ابعت الدعوة');await root.locator('.ant-form-item-explain-error').waitFor();assert.equal(writes.length,0);
   await root.locator('.ant-select-selector').click();await click(staff.full_name,page.locator('.ant-select-dropdown:visible'));
   await post('POST /api/partnerships/invite',()=>click('ابعت الدعوة'),{partner_id:staff.id,partner_share:50,requester_share:50});
 }],
 ['projects','Reject bad campaign slug, then create and delete a test campaign',async({page,root,click,post,submit,modal,see,view,writes})=>{
   await click('حملة جديدة');await modal.locator('#slug').fill('BAD SLUG');await modal.locator('.ant-modal-footer .ant-btn-primary').click();
   await modal.locator('#slug_help').waitFor();assert.equal(writes.length,0);
   const fields={name:'QA Campaign',slug:'qa-campaign'};
   await post('POST /api/projects',()=>submit(fields),fields);await see('QA Campaign');
   await root.locator('tbody button.ant-btn-dangerous').click();
   await post('DELETE /api/projects/proj',()=>click('مسح',page.locator('.ant-popconfirm:visible')));
   await view('QA Campaign').waitFor({state:'hidden'});
 }],
 ['rotation','Deactivate one rule and verify its resulting switch',async({root,post,see})=>{
   await see('QA Rule');const toggle=root.getByRole('switch').first();
   await post('PATCH /api/rotation-rules/rule',()=>toggle.click(),{active:false});
   await root.locator('[role="switch"][aria-checked=false]').waitFor();
 }],
 ['solutions','Open IT and verify table counts and app versions',async({click,see})=>{
   await click('تقنية المعلومات');await see('qa_tasks');await see('QA User 1');
 }],
 ['team','Inspect employee profile and attendance; check new-hire validation',async({page,root,see,click,read,modal,writes})=>{
   await see(staff.full_name);
   await read('/api/admin/attendance/employee/rep?',()=>root.locator('button[title="الملف"]').click());
   await page.locator('.ant-drawer:visible .ant-drawer-close').click();
   await click('موظف جديد'); await modal.locator('.ant-modal-footer .ant-btn-primary').click();
   await modal.locator('.ant-form-item-explain-error').first().waitFor();assert.equal(writes.length,0);
 }],
 ['webhooks','Disable a dummy webhook, validate a malformed URL',async({click,post,root,modal,writes})=>{
   await post('PATCH /api/webhooks/hook',()=>root.getByRole('switch').click(),{is_active:false});
   await click('وصلة جديدة');await modal.locator('#url').fill('invalid-url');await modal.locator('.ant-modal-footer .ant-btn-primary').click();
   await modal.locator('.ant-form-item-explain-error').first().waitFor();assert.equal(writes.length,1);
 }],
 ['workflow','Approve one test request, reject another and recheck both filters',async({click,post,see,view})=>{
   await see('QA Approval');await post('POST /api/workflows/flow1/approve',()=>click('موافقة'));
   await view('QA Approval').waitFor({state:'hidden'});await post('POST /api/workflows/flow2/reject',()=>click('رفض'));
   await click('اتوافق عليها');await see('QA Approval');await click('اترفضت');await see('QA Reject');
 }],
];
try {
 assert.equal(new Set(cases.map(([name])=>name)).size,30);
 for(let i=0;i<cases.length;i+=2) await Promise.all(cases.slice(i,i+2).map(args=>exercise(...args)));
} finally {await browser.close();}
if(process.argv[3])writeFileSync(process.argv[3],JSON.stringify(report,null,2)+'\n');
assert.equal(report.filter(r=>r.issues.length).length,0,'Failed screen actions');
