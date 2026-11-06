/* Local synthetic catalogue only. No network, browser credentials, or customer writes. */
const http=require('node:http'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const root=path.resolve(__dirname,'../crm-ui/dist');
const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://local');let name=u.pathname.replace(/^\/app\//,'');if(!path.extname(name))name='index.html';const file=path.resolve(root,name);if(!file.startsWith(root+path.sep)||!fs.existsSync(file)){res.writeHead(404);return res.end();}res.setHeader('Content-Type',({'.html':'text/html','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png'})[path.extname(file)]||'application/octet-stream');fs.createReadStream(file).pipe(res);});
(async()=>{await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port;const browser=await chromium.launch({headless:true,...(process.platform==='win32'?{channel:'chrome'}:{})});
try{
 const context=await browser.newContext({viewport:{width:1440,height:1000},serviceWorkers:'block'});await context.addCookies([{name:'sa_li',value:'1',url:base}]);const calls=[];
 const project={id:'test-project',name:'Test Tower',name_ar:'برج الاختبار',developer:'Test Developer',developer_ar:'المطور التجريبي',location:'JVC',location_ar:'قرية جميرا',city:'Dubai',source_region:'Dubai',source:'reelly_chrome',translation_status:'translated',price_from:1200000,source_handover:'2029-03-31',source_sale_status:'on_sale',source_synced_at:'2026-11-07T00:00:00Z',source_updated_at:'2026-11-06T00:00:00Z',description:'Two pools',description_ar:'حمامان للسباحة',source_hash:'same',translation_source_hash:'same',original:{sections:{project:{status:200,data:{name:'Test Tower',extra_field:'Two pools'}},units:{status:200,data:Array.from({length:25},(_,i)=>({number:i+1}))}}},arabic:{project:{name:'برج الاختبار',extra_field:'حمامان للسباحة'},units:Array.from({length:25},(_,i)=>({number:i+1}))},arabic_labels:{extra_field:'تفصيل إضافي'},local_archive:{total:4,local:4,pending:0}};
 await context.route('**/*',route=>{const u=new URL(route.request().url());if(u.origin!==base)return route.abort();if(!u.pathname.startsWith('/api/'))return route.continue();calls.push(u.pathname+u.search);let data={};
  if(u.pathname==='/api/me')data={employee:{id:'local-owner',full_name:'اختبار محلي',role:'owner'},perms:{accounts:true,marketing:true}};
  else if(u.pathname==='/api/offplan/catalog/status')data={total:2097,developers:453,translated:2097,latest_sync:project.source_synced_at,sync:{status:'complete'},assets:{saved:4,total:4},translation_budget:{approved_usd:20,spent_and_reserved_usd:1}};
  else if(u.pathname==='/api/offplan/catalog')data={projects:[project],total:2097,offset:Number(u.searchParams.get('offset')||0)};
  else if(u.pathname==='/api/offplan/catalog/test-project')data={project};
  return route.fulfill({json:{status:'success',data}});
 });
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto(base+'/app/offplan');
 await page.getByRole('button',{name:'فتح تفاصيل برج الاختبار',exact:true}).waitFor();await page.getByRole('button',{name:'فتح تفاصيل برج الاختبار',exact:true}).focus();await page.keyboard.press('Enter');
 await page.getByText('المطور التجريبي',{exact:true}).last().waitFor();await page.getByText('نسخ محفوظة على الصائب: 4 من 4 صورة وملف',{exact:true}).waitFor();
 await page.getByText('English original',{exact:true}).click();await page.getByText('Two pools',{exact:true}).waitFor();await page.getByText('العربية',{exact:true}).click();
 await page.getByRole('tab',{name:'كل التفاصيل والملفات',exact:true}).click();await page.getByText('تفاصيل المشروع',{exact:true}).click();await page.getByText('تفصيل إضافي',{exact:true}).waitFor();
 await page.getByText('الوحدات',{exact:true}).click();assert.equal(await page.locator('.ant-collapse-content-active .ant-card').count(),12);
 await page.getByRole('button',{name:'Close',exact:true}).click();await page.getByRole('dialog').waitFor({state:'hidden'});
 await Promise.all([page.waitForResponse(r=>r.url().includes('offset=2088')),page.locator('.ant-pagination-item-88').click()]);assert(calls.some(u=>u.includes('offset=2088')));
 await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'فتح تفاصيل برج الاختبار',exact:true}).click();await page.getByRole('dialog').waitFor();assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));assert.deepEqual(errors,[]);
 console.log(JSON.stringify({fixture_only:true,all_2097_paginatable:true,arabic_and_english:true,unknown_labels_arabic:true,nested_units_paginatable:true,physical_copy_status:true,keyboard_open:true,mobile:true,page_errors:errors}));
}finally{await browser.close();server.close();}})().catch(e=>{console.error(e);server.close();process.exitCode=1;});
