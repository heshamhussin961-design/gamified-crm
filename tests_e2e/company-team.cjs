/* Local-only browser acceptance. Every API is a synthetic fixture; external requests are blocked. */
const http=require('node:http'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const root=path.resolve(__dirname,'../crm-ui/dist');
const output=process.env.COMPANY_UI_TEST_OUTPUT || path.resolve(__dirname,'../company-ui-proof');
const png='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aYb8AAAAASUVORK5CYII=';
const histories={},receipts={},posts=[];let role='owner';
const server=http.createServer((req,res)=>{let url=new URL(req.url,'http://local');let name=url.pathname.replace(/^\/app\//,'');if(!path.extname(name))name='index.html';
  const file=path.resolve(root,name);if(!file.startsWith(root+path.sep)||!fs.existsSync(file)){res.writeHead(404);return res.end();}
  const type={'.html':'text/html','.js':'text/javascript','.css':'text/css','.png':'image/png','.svg':'image/svg+xml','.json':'application/json'}[path.extname(file)] || 'application/octet-stream';res.setHeader('Content-Type',type);fs.createReadStream(file).pipe(res);});
(async()=>{await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));const base='http://127.0.0.1:'+server.address().port;
 const browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:process.platform==='win32'?{channel:'chrome'}:{})});
 try {const context=await browser.newContext({viewport:{width:1440,height:1000},serviceWorkers:'block'});await context.addCookies([{name:'sa_li',value:'1',url:base}]);
 await context.route('**/*',async route=>{const req=route.request(),u=new URL(req.url());if(u.origin!==base)return route.abort();if(!u.pathname.startsWith('/api/'))return route.continue();let data={};
  if(u.pathname==='/api/me')data={employee:{id:'00000000-0000-4000-8000-000000000009',full_name:'اختبار محلي',role,email:'fixture@example.invalid'},perms:{accounts:true,marketing:true}};
  else if(u.pathname==='/api/agent/workflows/readiness')data={worker:{available:true},roles:[],provider:'openai'};
  else if(u.pathname==='/api/agent/workflows')data={workflows:[]};
  else if(u.pathname.startsWith('/api/agent/workflows/'))data={status:'succeeded',cost_usd:.02,budget_usd:1.25,result:{summary:'نتيجة اختبار محلي: 520'},steps:[{step_key:'calculate',agent:'mahmoud',title:'الحساب',status:'succeeded',output:{reply:'130 × 4 = 520'}}]};
  else if(u.pathname==='/api/agent/usage')data={spent:.02,cap:1,estimated:true};
  else if(u.pathname==='/api/agent/persona-history')data={messages:histories[u.searchParams.get('persona')] || []};
  else if(u.pathname.startsWith('/api/agent/chat-requests/')){data=receipts[u.pathname.split('/').pop()];if(!data)return route.fulfill({status:404,json:{status:'error',message:'No request'}});}
  else if(u.pathname==='/api/agent/persona-chat'){
    const body=req.postDataJSON();posts.push(body);assert.match(body.request_id,/^[\da-f-]{36}$/);
    let reply={reply:'تكليف اختبار محلي محفوظ',workflow_id:'00000000-0000-4000-8000-000000000020',cost_usd:0};
    if(body.message.includes('صورة'))reply=body.image_choice?{reply:'صورة اختبار محلي',image:png,image_url:png,cost_usd:0}:{reply:'اختار الصورة',choices:['bank','new'],cost_usd:0};
    const history=histories[body.persona] || (histories[body.persona]=[]);history.push({role:'user',content:body.message},{role:'assistant',content:reply.reply,q:body.message,...reply});
    receipts[body.request_id]={persona:body.persona,status:'completed',response:reply};
    if(body.message==='انقطاع اختبار')return route.abort('failed');data=reply;
  } else if(u.pathname==='/api/agent/briefing')data={suggestions:[]};
  else if(u.pathname==='/api/notifications')data={notifications:[],unread:0};
  else if(u.pathname.includes('unread'))data={unread:0,count:0};
  return route.fulfill({status:200,json:{status:'success',data}});
 });
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 page.setDefaultTimeout(12000);
 await page.goto(base+'/app/agent');await page.getByRole('tab',{name:/دارين/}).waitFor();assert.equal(await page.getByRole('tab').count(),11);
 await page.getByRole('tab',{name:/دارين/}).click();await page.getByRole('textbox',{name:'اكتب رسالتك'}).fill('خلي الحاج محمود يحسب 130 في 4');await page.getByRole('button',{name:'إرسال',exact:true}).click();await page.getByText('نتيجة اختبار محلي: 520',{exact:true}).waitFor();
 await page.reload();await page.getByRole('tab',{name:/دارين/}).click();await page.getByText('نتيجة اختبار محلي: 520',{exact:true}).waitFor();
 assert.equal(posts.length,1);assert.equal(await page.getByRole('tab',{name:/الصائب/}).count(),1);assert.equal(await page.getByRole('tab',{name:/برق/}).count(),0);
 await page.getByRole('textbox',{name:'اكتب رسالتك'}).fill('لا اعمليلي صورة عن الذكاء الاصطناعي');await page.getByRole('button',{name:'إرسال',exact:true}).click();await page.getByRole('button',{name:'توليد صورة جديدة',exact:true}).click();await page.getByAltText('الصورة التي أنشأها المساعد').waitFor();assert.notEqual(posts[1].request_id,posts[2].request_id);
 await page.getByRole('textbox',{name:'اكتب رسالتك'}).fill('انقطاع اختبار');await page.getByRole('button',{name:'إرسال',exact:true}).click();await page.getByRole('button',{name:'راجع الطلب السابق'}).click();assert.equal(await page.getByRole('textbox',{name:'اكتب رسالتك'}).isEnabled(),true);assert.equal(posts.filter(p=>p.message==='انقطاع اختبار').length,1);
 await page.getByRole('button',{name:'الإعدادات وسجل التكليفات',exact:true}).click();await page.getByText('سجل تكليفات الفريق',{exact:true}).waitFor();await page.getByRole('button',{name:'Close',exact:true}).click();await page.getByRole('dialog').waitFor({state:'hidden'});
 const fixed=await page.evaluate(()=>{const history=document.querySelector('.company-chat-messages'),composer=document.querySelector('.company-chat-composer');const before=composer.getBoundingClientRect().bottom;history.scrollTop=0;return {before,after:composer.getBoundingClientRect().bottom,height:history.clientHeight,scrollHeight:history.scrollHeight,outer:history.closest('.ant-layout-content').parentElement.scrollHeight,viewport:innerHeight};});assert(fixed.scrollHeight>fixed.height,'Fixture must exercise long history');assert.equal(fixed.before,fixed.after);assert(fixed.outer<=fixed.viewport+2,'Desktop outer chat scroll');
 fs.mkdirSync(output,{recursive:true});await page.screenshot({path:path.join(output,'desktop.png'),fullPage:true});
 await page.setViewportSize({width:390,height:844});await page.getByRole('combobox',{name:'اختار الإيجنت'}).selectOption('yusuf');await page.getByRole('textbox',{name:'اكتب رسالتك'}).waitFor();
 assert.equal(await page.evaluate(()=>document.documentElement.classList.contains('ui-glass')),true);
 await page.waitForFunction(()=>{const shell=document.querySelector('.company-chat-page').closest('.ant-layout-content').parentElement;return shell.scrollHeight<=innerHeight+2&&document.querySelector('.company-chat-composer').getBoundingClientRect().bottom<=document.querySelector('.bottom-nav').getBoundingClientRect().top;});
 const layout=await page.evaluate(()=>({shell:document.querySelector('.company-chat-page').closest('.ant-layout-content').parentElement.scrollHeight,viewport:innerHeight,composer:document.querySelector('.company-chat-composer').getBoundingClientRect().bottom,nav:document.querySelector('.bottom-nav').getBoundingClientRect().top}));assert(layout.shell<=layout.viewport+2,'Outer chat scroll');assert(layout.composer<=layout.nav,'Composer behind mobile navigation');
 const width=await page.evaluate(()=>({viewport:innerWidth,body:document.body.scrollWidth}));assert(width.body<=width.viewport,'Mobile page overflow');
 await page.screenshot({path:path.join(output,'mobile.png'),fullPage:true});
 await page.setViewportSize({width:1440,height:1000});role='accountant';await page.reload();await page.getByRole('tab',{name:/الحاج محمود/}).waitFor();assert.equal(await page.getByRole('tab').count(),2);
 role='manager';await page.reload();await page.getByRole('tab',{name:/دارين/}).waitFor();assert.equal(await page.getByRole('tab').count(),10);assert.equal(await page.getByRole('tab',{name:/الحاج محمود/}).count(),0);
 assert.deepEqual(errors,[]);const result={fixture_only:true,external_requests_blocked:true,owner_agents:11,accountant_agents:2,manager_agents:10,original_chat_handoff:true,reload_history:true,image_choices:true,lost_response_recovered_without_post_retry:true,mobile:width,glass:true,page_errors:errors};fs.writeFileSync(path.join(output,'result.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));
 }finally{await browser.close();server.close();}
})().catch(error=>{console.error(error);server.close();process.exitCode=1;});
