/* Synthetic local UI acceptance: no customer accounts, provider calls or charges. */
const http=require('node:http'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const root=path.resolve(__dirname,'../crm-ui/dist'),output=path.resolve(__dirname,'../company-ui-proof');
const plans=[],writes=[];let canManage=true;
const server=http.createServer((req,res)=>{const url=new URL(req.url,'http://local');let name=url.pathname.replace(/^\/app\//,'');if(!path.extname(name))name='index.html';const file=path.resolve(root,name);if(!file.startsWith(root+path.sep)||!fs.existsSync(file)){res.writeHead(404);return res.end();}res.setHeader('Content-Type',({'.html':'text/html','.js':'text/javascript','.css':'text/css'})[path.extname(file)]||'application/octet-stream');fs.createReadStream(file).pipe(res);});
(async()=>{await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));const base='http://127.0.0.1:'+server.address().port;
 const browser=await chromium.launch({headless:true,...(process.platform==='win32'?{channel:'chrome'}:{})});
 try{const context=await browser.newContext({viewport:{width:1440,height:1000},serviceWorkers:'block'});await context.addCookies([{name:'sa_li',value:'1',url:base}]);
 await context.route('**/*',async route=>{const request=route.request(),url=new URL(request.url());if(url.origin!==base)return route.abort();if(!url.pathname.startsWith('/api/'))return route.continue();let data={};
 if(url.pathname==='/api/me')data={employee:{id:'00000000-0000-4000-8000-000000000009',full_name:'اختبار محلي',role:'owner',email:'fixture@example.invalid'}};
 else if(url.pathname==='/api/billing/rental')data={plans,can_manage:canManage,gateway_ready:false,subscription:null};
 else if(url.pathname.startsWith('/api/billing/rental/plans')){const body=request.postDataJSON();writes.push(body);if(request.method()==='POST')plans.push({...body,id:'00000000-0000-4000-8000-000000000001',version:1});else Object.assign(plans[0],body,{version:2});data=plans[0];}
 await route.fulfill({json:{status:'success',data}});});
 const page=await context.newPage(),errors=[];page.on('pageerror',error=>errors.push(error.message));
 await page.goto(base+'/app/rental-settings');await page.getByRole('button',{name:'إضافة خطة',exact:true}).click();
 assert.equal(await page.getByLabel('السعر — أنت اللي تحدده').inputValue(),'');
 await page.getByLabel('اسم الخطة',{exact:true}).fill('خطة يحددها المالك');
 await page.getByRole('button',{name:'حفظ',exact:true}).click();await page.getByRole('dialog').waitFor({state:'hidden'});
 assert.equal(writes.length,1);assert.equal(writes[0].amount,null);assert.equal(writes[0].active,false);
 await page.getByRole('button',{name:'تعديل',exact:true}).click();await page.getByLabel('الخطة مفعلة',{exact:true}).click();
 await page.getByRole('button',{name:'حفظ',exact:true}).click();await page.getByText('حدد السعر قبل تفعيل الخطة',{exact:true}).waitFor();assert.equal(writes.length,1);
 await page.getByLabel('السعر — أنت اللي تحدده').fill('735.25');await page.getByLabel('مدة الاشتراك بالشهور').fill('6');await page.getByLabel('عدد حسابات الموظفين').fill('15');
 await page.getByRole('button',{name:'حفظ',exact:true}).click();await page.getByRole('dialog').waitFor({state:'hidden'});
 assert.deepEqual({amount:writes[1].amount,months:writes[1].months,seats:writes[1].seats,active:writes[1].active,version:writes[1].version},{amount:735.25,months:6,seats:15,active:true,version:1});
 await page.reload();await page.getByRole('button',{name:'تعديل',exact:true}).waitFor();fs.mkdirSync(output,{recursive:true});await page.screenshot({path:path.join(output,'rental-desktop.png'),fullPage:true});
 await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(output,'rental-mobile.png'),fullPage:true});assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
 canManage=false;await page.reload();await page.getByText('تعديل الأسعار متاح لمسؤول تأجير النظام فقط',{exact:true}).waitFor();assert.equal(await page.getByRole('button',{name:'تعديل',exact:true}).count(),0);assert.equal(await page.getByRole('button',{name:'إضافة خطة',exact:true}).count(),0);assert.deepEqual(errors,[]);
 console.log(JSON.stringify({fixture_only:true,no_seeded_price:true,editable_price:true,draft_validation:true,operator_only:true,mobile:true,page_errors:errors}));
 }finally{await browser.close();server.close();}
})().catch(error=>{console.error(error);server.close();process.exitCode=1;});
