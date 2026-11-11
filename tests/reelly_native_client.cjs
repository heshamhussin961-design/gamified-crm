const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const code = fs.readFileSync(process.argv[2], 'utf8');
async function fixture(outcomes, wrongClient=false) {
  const requests=[], staticReads=[], modules=new Map();
  const secret='NEVER_RETURN_REQUEST_CONFIGURATION';
  const api={defaults:{baseURL:wrongClient?'https://other.invalid/api':'https://api-reelly.up.railway.app/api'},get:async(path,options)=>{
    requests.push({path,options});const item=outcomes.shift();assert.ok(item,'Unexpected retry');
    if(item.error)throw {message:secret,config:{headers:secret},response:{status:item.error}};
    return {status:200,data:item,config:{headers:secret}};
  }};
  const document={readyState:'complete',querySelectorAll:()=>[{src:'https://find.reelly.io/_next/static/immutable/chunks/native-1.js'}]};
  Object.defineProperty(document,'cookie',{get(){throw Error('Credential access is forbidden');}});
  const context={location:{origin:'https://find.reelly.io'},document,URL,Request,AbortSignal,
    setTimeout,clearTimeout,performance,fetch:async(url,options)=>{
      staticReads.push(url);assert.equal(options.credentials,'omit');
      assert.ok(url.startsWith('https://find.reelly.io/_next/static/'));
      return {ok:true,text:async()=>'"api",0,normal,"fetcher",0,p=>normal.get(p).then(r=>r.data)],182386)'};
    },TURBOPACK:{push(chunk){
      if(chunk.length===3)modules.set(chunk[1],chunk[2]);
      else for(const id of chunk[1].runtimeModuleIds)modules.get(id)({i(moduleId){assert.equal(moduleId,182386);return {api};}});
    }}};
  Object.defineProperty(context,'localStorage',{get(){throw Error('Storage access forbidden');}});
  Object.defineProperty(context,'sessionStorage',{get(){throw Error('Storage access forbidden');}});
  context.window=context;vm.createContext(context);vm.runInContext(code,context);
  for(let i=0;i<40&&!context.__saebCatalogReader.ready()&&!context.__saebCatalogReader.status?.().failure;i++)await new Promise(setImmediate);
  return {reader:context.__saebCatalogReader,requests,staticReads,secret};
}
async function main(){
  let f=await fixture([{id:3108},{results:[{id:1}],count:1}]);
  assert.equal(f.reader.ready(),true,'Existing website client must become usable');
  assert.equal(f.reader.status().transport,'native_site_client');
  const first=await f.reader.read('/api/internal/projects/3108');
  const second=await f.reader.read('/api/internal/projects/3108/units?offset=10&limit=10');
  assert.equal(first.data.id,3108);assert.equal(second.data.count,1);
  assert.deepEqual(f.requests.map(x=>x.path),['/internal/projects/3108','/internal/projects/3108/units?offset=10&limit=10']);
  assert.ok(f.requests.every(x=>x.options.timeout===30000));
  assert.equal(JSON.stringify(first).includes(f.secret),false);
  for(const url of ['https://elsewhere.invalid/api/internal/projects/1','/auth/token/refresh','/api/admin/users','/api/internal/projects/1?access_token=anything','/api/internal/projects/1#fragment','https://user@api-reelly.up.railway.app/api/internal/projects/1'])
    await assert.rejects(f.reader.read(url),/Outside|Unknown/);
  assert.equal(f.requests.length,2,'Rejected paths never reach native client');
  f.reader.stop();assert.equal(f.reader.ready(),false);
  await assert.rejects(f.reader.read('/api/internal/projects/3108'),/not ready/);
  for(const status of [401,403,429]){
    f=await fixture([{error:status}]);
    await assert.rejects(f.reader.read('/api/internal/projects/3108'),new RegExp('Source access paused: '+status));
    await assert.rejects(f.reader.read('/api/internal/projects/3108'),/not ready/);
    assert.equal(f.requests.length,1,'Terminal access errors are never retried');
  }
  f=await fixture([{error:404},{error:500},{error:'network'}]);
  assert.equal((await f.reader.read('/api/internal/projects/3108/parkings')).data,null);
  await assert.rejects(f.reader.read('/api/internal/projects/3108'),/Project source failed: 500/);
  await assert.rejects(f.reader.read('/api/internal/projects/3108'),/^Error: Failed to fetch$/);
  f=await fixture([],true);assert.equal(f.reader.ready(),false);assert.equal(f.reader.status().failure,'reelly_native_client_unavailable');
  assert.equal(f.requests.length,0,'Wrong client cannot read any data');
  console.log('Native transport, scope, secret isolation and terminal stops passed');
}
main().catch(error=>{console.error(error);process.exit(1);});
