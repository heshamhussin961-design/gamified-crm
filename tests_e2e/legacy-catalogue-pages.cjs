/* Verify real legacy renderers keep every record reachable without building every card. */
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),acorn=require('acorn');
const {chromium}=require('playwright-core');
function functions(file,names){const source=fs.readFileSync(path.resolve(__dirname,'../static/js/app',file),'utf8');const tree=acorn.parse(source,{ecmaVersion:'latest'});return names.map(name=>{const node=tree.body.find(n=>n.type==='FunctionDeclaration'&&n.id.name===name);assert(node,name);return source.slice(node.start,node.end);}).join('\n');}
(async()=>{
 const browser=await chromium.launch({headless:true,...(process.platform==='win32'?{channel:'chrome'}:{})});
 try{
  const context=await browser.newContext();await context.route('**/*',route=>route.abort());const page=await context.newPage();
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.setContent('<main><div id="bh-count"></div><div id="bh-results"></div><input id="bh-q"><select id="bh-f-dev"><option value="">All</option><option value="Only">Only</option></select><div id="offplan-list"></div><div id="ads-live-panel"><div id="ads-live-list"></div></div></main>');
  await page.addScriptTag({content:`const $=s=>document.querySelector(s);const esc=s=>String(s);const __on=()=>'';const BH_STATUS={};const LIVE_ST={ACTIVE:['Active','green']};let _liveAdsBound=false;const currentRole=()=> 'admin';const loadLiveAdsSummary=()=>{};const api=async()=>({ok:true,campaigns:window.fixtureAds});`+functions('03-leaderboard.js',['renderPaged','_pagedBar','bhImgs','bhQuarter','bhFilter','bhRenderCards'])+functions('04-workflow-approvals.js',['loadLiveAds','renderLiveAdCard'])});
  await page.evaluate(()=>{window._offplanCache=Array.from({length:2097},(_,i)=>({id:i,name:'Project '+i,developer:i===2096?'Only':'Example',images:['https://example.invalid/'+i+'.jpg']}));bhFilter();});
  assert.equal(await page.locator('.bh-card').count(),20);assert.equal(await page.locator('#bh-count').innerText(),'2097 مشروع');
  assert.equal(await page.locator('.bh-card img[loading="lazy"]').count(),20);
  await page.locator('#offplan-list + .rd-pager').getByRole('button',{name:'105',exact:true}).click();
  assert.equal(await page.locator('.bh-card').count(),17);assert.equal(await page.locator('.bh-card').last().getAttribute('data-i'),'2096');
  await page.selectOption('#bh-f-dev','Only');await page.evaluate(()=>bhFilter());assert.equal(await page.locator('.bh-card').count(),1);assert((await page.locator('.bh-card').innerText()).includes('Project 2096'));
  await page.selectOption('#bh-f-dev','');await page.evaluate(()=>{bhFilter();window.fixtureAds=Array.from({length:500},(_,i)=>({id:String(i),name:'Campaign '+i,status:'ACTIVE'}));return loadLiveAds();});
  assert.equal(await page.locator('#ads-live-page > div').count(),20);assert((await page.locator('#ads-live-list').innerText()).includes('500 حملة'));
  await page.locator('#ads-live-page + .rd-pager').getByRole('button',{name:'25',exact:true}).click();assert((await page.locator('#ads-live-page').innerText()).includes('Campaign 499'));assert.deepEqual(errors,[]);
  console.log(JSON.stringify({fixture_only:true,legacy_projects:2097,visible_cards:20,last_project_reachable:true,developer_filter_resets_page:true,live_campaigns:500,last_campaign_reachable:true,page_errors:errors}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
