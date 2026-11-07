/* Exercise reviewed frontend code against the existing authenticated read APIs.
 * Without this, a pull request only tested JavaScript already deployed last week.
 * No API responses, auth, thresholds or checks are overridden. */
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const names=['03-leaderboard.js','04-workflow-approvals.js','05-ai-report.js'];
async function candidateAssets(context,base){
 const served=new Set();
 if(process.env.E2E_LOCAL_ASSETS!=='1')return served;
 const origin=new URL(base).origin;
 const assets=new Map(names.map(name=>{
  const body=fs.readFileSync(path.resolve(__dirname,'../static/js/app',name));
  console.log('Candidate asset '+name+' sha256='+crypto.createHash('sha256').update(body).digest('hex'));
  return ['/static/js/app/'+name,body];
 }));
 await context.route('**/static/js/app/**',async route=>{
  const url=new URL(route.request().url()),body=assets.get(url.pathname);
  if(url.origin!==origin||!body)return route.fallback();
  served.add(url.pathname);
  return route.fulfill({status:200,body,contentType:'application/javascript',headers:{'Cache-Control':'no-store'}});
 });
 return served;
}
module.exports={candidateAssets};
