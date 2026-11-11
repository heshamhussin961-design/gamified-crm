/* Synthetic browser acceptance; no production account or source requests. */
const http=require('node:http'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const root=path.resolve(__dirname,'../crm-ui/dist'), output=process.env.MAP_UI_OUTPUT||path.resolve(__dirname,'../map-ui-proof');
const projects=[
 {id:'p1',name:'Harbour Tower',name_ar:'برج الميناء',developer:'Example Developer',developer_ar:'المطور التجريبي',lat:25.18,lng:55.27,price_from:1360000,handover_date:'2029-07-01',source_sale_status:'on_sale',cover_image:'/api/offplan/catalog-assets/fixture/cover'},
 {id:'p2',name:'Garden Tower',name_ar:'برج الحديقة',developer:'Example Developer',developer_ar:'المطور التجريبي',lat:25.18,lng:55.27,price_from:null,handover_date:null,source_sale_status:'eoi'},
 {id:'p3',name:'Lake Tower',name_ar:'برج البحيرة',developer:'Example Developer',developer_ar:'المطور التجريبي',lat:25.185,lng:55.275,price_from:900000,handover_date:'2028-03-31',source_sale_status:'on_sale',cover_image:'/api/offplan/catalog-assets/fixture/cover'},
];
const server=http.createServer((req,res)=>{const url=new URL(req.url,'http://local');let name=url.pathname.replace(/^\/app\//,'');if(!path.extname(name))name='index.html';const file=path.resolve(root,name);if(!file.startsWith(root+path.sep)||!fs.existsSync(file)){res.writeHead(404);return res.end();}res.setHeader('Content-Type',({'.html':'text/html','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml'})[path.extname(file)]||'application/octet-stream');fs.createReadStream(file).pipe(res);});
(async()=>{await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port;
 const browser=await chromium.launch({headless:true,...(process.platform==='win32'?{channel:'chrome'}:{})});fs.mkdirSync(output,{recursive:true});const results=[];
 try {for(const language of ['ar','en']){
  const context=await browser.newContext({viewport:{width:1440,height:1000},hasTouch:true,serviceWorkers:'block'});await context.addCookies([{name:'sa_li',value:'1',url:base}]);await context.addInitScript(lang=>localStorage.setItem('barq-lang',lang),language);
  await context.route('**/*',async route=>{const u=new URL(route.request().url());if(u.hostname.endsWith('.tile.openstreetmap.org'))return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><rect width="256" height="256" fill="#e6ece8"/><path d="M0 128H256M128 0V256" stroke="#fff" stroke-width="12"/></svg>'});if(u.origin!==base)return route.abort();if(!u.pathname.startsWith('/api/'))return route.continue();
   if(u.pathname==='/api/config')return route.fulfill({json:{branding:{company_name:'BARQ',company_name_en:'BARQ',coordinator_name:'BARQ',coordinator_name_en:'BARQ'}}});
   if(u.pathname.includes('/catalog-assets/'))return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="300" height="400"><rect width="300" height="400" fill="#65a7dd"/><path d="M80 370V50h130v320" fill="#c9a264"/></svg>'});
   let data={};if(u.pathname==='/api/me')data={employee:{id:'owner-demo',full_name:'Demo Owner',role:'owner',email:'owner@example.invalid'},perms:{accounts:true,marketing:true}};
   else if(u.pathname==='/api/offplan/catalog/map')data={projects,total:4,mapped:3,missing_coordinates:1};
   else if(u.pathname==='/api/listings')data={listings:[]};
   else if(u.pathname.startsWith('/api/offplan/catalog/')){const p=projects.find(p=>p.id===u.pathname.split('/').pop());data={project:p?{...p,original:{sections:{}},images:[p.cover_image].filter(Boolean),source_hash:'a',translation_source_hash:'a',arabic:{},description:'Example project description.',description_ar:'وصف المشروع التجريبي'}:null};}
   else if(u.pathname==='/api/notifications')data={notifications:[],unread:0};
   return route.fulfill({json:{status:'success',data}});
  });
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto(base+'/app/map-view');
  const marker=page.locator('[data-project-ids="p1,p2"]');await marker.waitFor();await page.waitForTimeout(250);
  const mapBox=page.locator('.leaflet-container'),shell=page.locator('.project-map-shell');
  const shellBefore=await shell.boundingBox(),mapBounds=await mapBox.boundingBox();
  await page.mouse.move(mapBounds.x+75,mapBounds.y+mapBounds.height-70);await page.waitForTimeout(300);
  assert.equal(await shell.evaluate(e=>getComputedStyle(e).transform),'none','The map frame must not lift or scale on hover');
  assert.deepEqual(await shell.boundingBox(),shellBefore);
  const markerPair=async()=>{const a=await marker.boundingBox(),b=await page.locator('[data-project-ids="p3"]').boundingBox();return {x:a.x+a.width/2,y:a.y+a.height/2,d:Math.hypot(a.x-b.x,a.y-b.y)};};
  const wheelAnchor={x:mapBounds.x+mapBounds.width*.35,y:mapBounds.y+mapBounds.height*.55};
  const beforeWheel=await markerPair();await page.mouse.move(wheelAnchor.x,wheelAnchor.y);await page.mouse.wheel(0,-80);
  await page.waitForFunction(()=>!!document.querySelector('.leaflet-zoom-anim'));
  assert.notEqual(await page.locator('.leaflet-tile-container').first().evaluate(e=>getComputedStyle(e).transitionDuration),'0s');
  await page.waitForFunction(()=>!document.querySelector('.leaflet-zoom-anim'));await page.waitForTimeout(200);
  const afterWheel=await markerPair(),scale=afterWheel.d/beforeWheel.d;
  assert(scale>1.3&&scale<1.5,'A wheel step should zoom gently, not jump several levels');
  assert(Math.abs(afterWheel.x-(wheelAnchor.x+(beforeWheel.x-wheelAnchor.x)*scale))<5,'Wheel zoom anchors under the pointer horizontally');
  assert(Math.abs(afterWheel.y-(wheelAnchor.y+(beforeWheel.y-wheelAnchor.y)*scale))<5,'Wheel zoom anchors under the pointer vertically');
  await page.mouse.wheel(0,80);await page.waitForTimeout(600);assert(Math.abs((await markerPair()).d-beforeWheel.d)<3,'Zoom out restores scale');
  await marker.hover();await page.locator('.project-map-card').waitFor();await page.mouse.wheel(0,-80);await page.waitForTimeout(600);
  assert.equal(await page.locator('.project-map-card').count(),0,'Zooming must not open cards or auto-pan to projects under a stationary pointer');
  const zoomOut=page.getByRole('button',{name:language==='ar'?'تصغير الخريطة':'Zoom out',exact:true});await zoomOut.click();await page.waitForTimeout(550);
  const beforeDrag=await markerPair();await page.mouse.move(mapBounds.x+75,mapBounds.y+mapBounds.height-70);await page.mouse.down();await page.mouse.move(mapBounds.x+205,mapBounds.y+mapBounds.height-125,{steps:15});await page.waitForTimeout(180);await page.mouse.up();await page.waitForTimeout(500);
  const afterDrag=await markerPair();assert(Math.abs(afterDrag.x-beforeDrag.x-130)<4&&Math.abs(afterDrag.y-beforeDrag.y+55)<4,'Map follows horizontal and vertical dragging');
  assert(Math.abs(afterDrag.d-beforeDrag.d)<3,'Dragging must not alter scale');
  await mapBox.focus();const beforeArrow=await markerPair();await page.keyboard.press('ArrowRight');await page.waitForTimeout(500);
  assert(Math.abs((await markerPair()).x-beforeArrow.x+80)<4,'Arrow keys pan the map');
  // Reframe for the card tests; navigation is tested with real wheel/drag/control input above.
  await page.goto(base+'/app/map-view');await marker.waitFor();await page.waitForTimeout(250);await marker.hover();
  await page.locator('.project-map-card__title').filter({hasText:language==='ar'?'برج الميناء':'Harbour Tower'}).waitFor();
  assert.equal(await marker.getAttribute('aria-expanded'),'true');
  assert.equal(await marker.getAttribute('title'),null,'No duplicate native tooltip');
  assert.equal(await page.locator('.leaflet-tooltip').count(),0,'No duplicate Leaflet tooltip');
  assert.equal(await page.locator('.project-map-popup .leaflet-popup-content-wrapper').evaluate(e=>getComputedStyle(e).animationName),'project-preview-in');
  await page.locator('.project-map-card__title').hover();await page.waitForTimeout(450);
  assert.equal(await marker.getAttribute('aria-expanded'),'true','Card stays open while moving onto it');
  await page.mouse.move(10,10);await page.waitForTimeout(550);
  assert.equal(await marker.getAttribute('aria-expanded'),'false','Card closes after leaving marker and card');
  const second=page.locator('[data-project-ids="p3"]');await second.hover();await marker.hover();await page.waitForTimeout(350);
  assert.equal(await page.locator('.project-map-card').count(),1,'Moving between markers leaves one card');
  await page.keyboard.press('Escape');await page.mouse.move(10,10);await page.waitForTimeout(250);
  await page.keyboard.press('Tab');await marker.focus();
  await page.locator('.project-map-card__link').waitFor();
  await page.locator('.project-map-card__link').focus();await page.keyboard.press('Escape');await page.waitForTimeout(350);
  assert.equal(await marker.getAttribute('aria-expanded'),'false','Escape dismisses without reopening on restored focus');
  assert.equal(await marker.evaluate(e=>e===document.activeElement),true);
  await page.keyboard.press('Enter');
  assert(page.url().endsWith('/map-view'),'Marker must preview, not navigate');assert.equal(await page.locator('.project-map-card__visual img').evaluate(img=>img.complete&&img.naturalWidth>0),true);
  assert.equal(await page.locator('.project-map-card__handover').innerText(),language==='ar'?'الربع 3 2029':'Q3 2029');
  assert.equal(await page.locator('.project-map-card__price').evaluate(e=>getComputedStyle(e).color),'rgb(23, 25, 31)');
  assert.equal(await page.locator('.project-map-marker').count(),2);
  await page.getByRole('button',{name:language==='ar'?'المشروع التالي':'Next project',exact:true}).click();assert.equal(await page.locator('.project-map-card__title').innerText(),language==='ar'?'برج الحديقة':'Garden Tower');
  assert.equal(await page.locator('.project-map-card__price').innerText(),language==='ar'?'السعر غير متاح':'Price unavailable');
  await page.getByRole('button',{name:language==='ar'?'المشروع السابق':'Previous project',exact:true}).click();
  await page.screenshot({path:path.join(output,language+'-desktop.png')});
  if(language==='en')assert(!/[\u0600-\u06ff]/.test(await page.locator('.project-map-card').innerText()));
  await page.keyboard.press('Escape');await page.mouse.move(10,10);
  const bounds=await page.locator('.leaflet-container').boundingBox(),beforePan=await marker.boundingBox();
  const start={x:bounds.x+65,y:bounds.y+bounds.height-50},shift=bounds.y+32-(beforePan.y+beforePan.height/2);
  await page.mouse.move(start.x,start.y);await page.mouse.down();await page.mouse.move(start.x,start.y+shift,{steps:20});await page.waitForTimeout(180);await page.mouse.up();await page.waitForTimeout(400);
  const edge=await marker.boundingBox();await marker.hover();await page.waitForTimeout(650);
  assert.equal(await marker.getAttribute('aria-expanded'),'true','Auto-pan must not dismiss a stationary hover');
  assert((await marker.boundingBox()).y>edge.y+30,'Edge card auto-pans into view');
  await page.emulateMedia({reducedMotion:'reduce'});assert.equal(await page.locator('.project-map-popup .leaflet-popup-content-wrapper').evaluate(e=>getComputedStyle(e).animationName),'none');
  await page.keyboard.press('Escape');await page.mouse.move(1,1);await page.setViewportSize({width:390,height:844});await page.goto(base+'/app/map-view?project=p1');await marker.waitFor();await page.waitForTimeout(350);
  const touchSession=await context.newCDPSession(page),touchBounds=await mapBox.boundingBox(),cx=touchBounds.x+touchBounds.width/2,cy=touchBounds.y+Math.min(touchBounds.height/2,230);
  const beforePinch=await markerPair();
  await touchSession.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:cx-35,y:cy,id:1},{x:cx+35,y:cy,id:2}]});
  for(let d=40;d<=80;d+=5)await touchSession.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:cx-d,y:cy,id:1},{x:cx+d,y:cy,id:2}]});
  await touchSession.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await page.waitForTimeout(600);
  assert((await markerPair()).d/beforePinch.d>1.6,'Two-finger pinch zooms the map');
  const beforeTouchPan=await markerPair();
  await touchSession.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:cx-90,y:cy+130,id:1}]});
  for(let d=10;d<=70;d+=10)await touchSession.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:cx-90+d,y:cy+130-d/2,id:1}]});
  await page.waitForTimeout(180);await touchSession.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await page.waitForTimeout(500);
  const afterTouchPan=await markerPair();assert(Math.abs(afterTouchPan.x-beforeTouchPan.x-70)<5&&Math.abs(afterTouchPan.y-beforeTouchPan.y+35)<5,'One finger pans without moving the page');
  await touchSession.detach();await page.goto(base+'/app/map-view?project=p1');await marker.waitFor();await page.waitForTimeout(350);
  await marker.tap();await page.waitForTimeout(450);await page.screenshot({path:path.join(output,language+'-touch.png')});await page.locator('.project-map-card__link').waitFor({timeout:2000});
  assert.equal(await marker.getAttribute('aria-expanded'),'true','Touch tap remains open');
  await page.locator('.project-map-card__link').tap();await page.waitForURL('**/app/offplan/p1');await page.waitForTimeout(400);
  // Leave the route during animated zoom and with a pending wheel debounce.
  await page.setViewportSize({width:1440,height:1000});await page.emulateMedia({reducedMotion:'no-preference'});
  for(const animated of [true,false]){
   await page.goto(base+'/app/map-view');await marker.waitFor();await page.waitForTimeout(250);
   const b=await mapBox.boundingBox();await page.mouse.move(b.x+80,b.y+80);await page.mouse.wheel(0,-80);
   if(animated)await page.waitForFunction(()=>!!document.querySelector('.leaflet-zoom-anim'));
   await page.locator('a[href="/app/offplan"]').first().evaluate(e=>e.click());await page.waitForTimeout(500);
  }
  assert.equal(errors.length,0,JSON.stringify(errors));results.push({language,hover_preview:true,hover_card_reachable:true,leave_closes:true,edge_auto_pan:true,keyboard_preview:true,escape_restores_focus:true,reduced_motion:true,no_duplicate_tooltip:true,group_paging:true,cover_loaded:true,localized_handover:true,mobile_touch_detail_link:true,stable_map_frame:true,animated_pointer_zoom:true,gentle_zoom_steps:true,drag_both_axes:true,keyboard_pan:true,touch_pinch_zoom:true,touch_pan:true,no_cards_during_zoom:true,route_exit_during_zoom:true,errors});await context.close();
 }fs.writeFileSync(path.join(output,'result.json'),JSON.stringify(results));console.log(JSON.stringify(results));}
 finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);server.close();process.exitCode=1;});
