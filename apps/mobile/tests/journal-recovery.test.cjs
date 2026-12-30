// Real preview hook, synthetic clock, state and transport. No device, timers or network.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const dep=name=>require(require.resolve(name,{paths:[__dirname,path.join(process.cwd(),'apps/mobile')]}));
const code=dep('@babel/core').transformSync(
  fs.readFileSync(path.join(__dirname,'../lib/previewJournal.js'),'utf8'),
  {configFile:false,babelrc:false,plugins:[dep('@babel/plugin-transform-react-jsx'),dep('@babel/plugin-transform-modules-commonjs')]},
).code;
const app=code.includes("'company';")?'company':'estate';
const action={op:'collect',customerId:1,amountMinor:1530,reference:'QA-15'};
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function gate(){
  let release;
  const wait=new Promise(res=>{release=res});
  return {wait,release};
}
function setup(){
  const slots=[],timers=new Map(),drafts=new Map(),posts=[],ledger={A:[],B:[]};
  let cleanup,interval;
  let index=0;
  const control={};
  const react={
    useEffect(effect,deps){
      // Invoke only the hook's real lifecycle cleanup. The test clock also fires a single scheduled poll on request.
      if(!deps.length&&!cleanup) cleanup=effect();
      if(deps.length) {interval=null;effect();}
    },useRef(value){const n=index++;return slots[n]??={current:value};},
    useState(value){
      const n=index++;
      if(n>=slots.length) slots[n]=value;
      return [slots[n],v=>{slots[n]=v}];
    }
  };
  const reply=value=>({ok:true,status:200,async json(){return value}});
  async function fetch(url,init){
    assert.ok(url.includes('/lab/'+app+'/'));
    if(url.endsWith('logout')) return reply({});
    if(url.endsWith('session')){
      const operator=JSON.parse(init.body).code;
      return reply({operator,workspace:operator[0],token:operator,ttl:3600});
    }
    const operator=init.headers.Authorization.slice(7);
    const payments=ledger[operator[0]];
    if (control.offline)throw Error('Lab offline');
    if (control.expiredReply && operator==='A1'){
      control.expiredStarted=true;
      await control.expiredReply.wait;
      return {status:401,ok:false};
    }
    if(init.method==='GET' && init.headers['X-Lab-Revision']===String(payments.length)){control.noChange=true;return {ok:true,status:204};}
    if(init.method==='POST'){
      const {reference,amountMinor}=JSON.parse(init.body);
      posts.push({operator,reference});
      payments.push({reference,amountMinor});
      if(control.holdAck)await control.holdAck.wait; // Deliberately ignores fetch cancellation.
      if(control.dropAck)throw Error('synthetic acknowledgement loss');
    }
    return reply({app,workspace:operator[0],operator,revision:payments.length,nextAction:'a'.repeat(32),
      data:app==='estate'?[]:{},customers:[{id:1,reference:'QA-CLIENT',payments:[...payments]}]});
  }
  const secure={
    async getItemAsync(key){
      if (key.endsWith('.A1') && control.holdRemoval && --control.holdRemoval.count===0) {
        control.removalPending=true;
        await control.holdRemoval.wait;
      }
      if(control.readGate && key.endsWith('.A1')){control.waitingForRead=true;await control.readGate.wait;}
      if(control.readError)throw Error('read failed');return drafts.get(key)??null},
    async setItemAsync(key,row){
      if(control.holdSave)await control.holdSave.wait;
      if(control.failSave)throw Error('write failed');
      drafts.set(key,row);
    },
    async deleteItemAsync(key){
      if(control.holdDelete){
        control.dispatched=true;
        await control.holdDelete.wait;
      }
      if(control.failClear)throw Error('delete failed');drafts.delete(key)}
  };
  const adapter={exports:{}};
  vm.runInNewContext(fs.readFileSync(require.resolve('../lib/draftAdapter.js'),'utf8'),{
    module:adapter,require:id=>{assert.equal(id,'expo-secure-store');return secure;}
  });
  const exports={};
  vm.runInNewContext(code,{exports,fetch,AbortController,require(id){
    if(id==='react')return react;
    if(id==='react-native')return {AppState:{currentState:'active'}};
    if(id==='./draftAdapter')return adapter.exports;
    assert.equal(id,'./receiptDraft');
    return require('../lib/receiptDraft');
  },setInterval(fn){interval=fn;return fn;},clearInterval(){interval=null;},setTimeout(fn,ms){timers.set(fn,ms);return fn;},clearTimeout(fn){timers.delete(fn);}});
  function read(){index=0;return exports.usePreviewJournal();}
  async function deadline(){
    const due=[...timers].filter(([,ms])=>ms===6500);
    assert.equal(due.length,1);
    due[0][0]();await tick();
  }
  function unmount(){
    assert.equal(typeof cleanup,'function');
    cleanup();
    cleanup=null;
    slots.length=0;
  }
  async function poll(){
    read();assert.equal(typeof interval,'function');
    control.noChange=false;interval();await tick();
    assert.equal(control.noChange,true);
  }
  function capturedExpiry(){
    const expiry=[...timers].filter(([,ms])=>ms===3600000);
    assert.equal(expiry.length,1);
    return expiry[0][0];
  }
  return {read,control,posts,drafts,deadline,unmount,poll,capturedExpiry};
}
test('write failure is not a stale snapshot, cannot submit, retry after refresh succeeds',async()=>{
  const h=setup();
  await h.read().login('A1');
  h.control.failSave=true;
  assert.equal(await h.read().save(action),false);
  assert.equal(h.posts.length,0);
  assert.equal(h.read().storageWarning,true);
  assert.equal(h.read().status,'draftUnavailable');
  h.control.failSave=false;
  await h.read().refresh();
  assert.equal(await h.read().save(action),true);
  assert.equal(h.posts.length,1);
});
test('unreadable draft blocks a new receipt until a verified refresh',async()=>{
  const h=setup();
  h.control.readError=true;
  await h.read().login('A1');
  assert.equal(h.read().storageWarning,true);
  h.control.readError=false;
  assert.equal(await h.read().save(action),false);
  assert.equal(h.posts.length,0);
  await h.read().refresh();
  assert.equal(await h.read().save(action),true);
});
test('save exceeding deadline releases UI, late write cannot submit and restores manually',async()=>{
  const h=setup();await h.read().login('A1');
  h.control.holdSave=gate();
  let completed;
  const pending=h.read().save(action).then(v=>{completed=v});
  await tick();await h.deadline();
  assert.equal(completed,false);
  assert.equal(h.read().status,'draftUnavailable');
  h.control.holdSave.release();await pending;await tick();
  assert.equal(h.posts.length,0);
  await h.read().refresh();
  assert.equal(h.read().draft.reference,action.reference);
  assert.equal(h.posts.length,0);
});
test('switching workspace during save cannot post or leak the old draft',async()=>{
  const h=setup();await h.read().login('A1');
  h.control.holdSave=gate();
  const pending=h.read().save(action);
  await tick();h.read().logout();await h.read().login('B1');
  h.control.holdSave.release();
  assert.equal(await pending,false);await tick();
  assert.equal(h.read().operator,'B1');
  assert.equal(h.read().draft,null);
  assert.equal(h.posts.length,0);
  h.read().logout();await h.read().login('A1');
  assert.equal(h.read().draft.reference,action.reference);
});
test('late server acknowledgement cannot block refresh or change another session',async()=>{
  const h=setup();await h.read().login('A1');
  h.control.holdAck=gate();
  const pending=h.read().save(action);
  await tick();await h.deadline();
  assert.equal(h.read().status,'offline');
  assert.equal(h.posts.length,1);
  await h.read().refresh();
  assert.equal(h.read().draft,null);assert.equal(h.drafts.size,0);
  h.read().logout();await h.read().login('B1');
  h.control.holdAck.release();
  assert.equal(await pending,false);await tick();
  assert.equal(h.read().operator,'B1');
  assert.equal(h.posts.length,1);
});
test('lost reply followed by failed cleanup stays visible until refresh confirms the same payment',async()=>{
  const h=setup();await h.read().login('A1');
  h.control.dropAck=true;
  assert.equal(await h.read().save(action),false);
  h.control.failClear=true;
  await h.read().refresh();
  assert.equal(h.read().storageWarning,true);
  assert.equal(h.read().draft.reference,action.reference);
  h.control.failClear=false;
  await h.read().refresh();
  assert.equal(h.read().draft,null);assert.equal(h.drafts.size,0);
  assert.equal(h.read().storageWarning,false);assert.equal(h.posts.length,1);
});

test('unmount while saving, another operator signs in, then original restores once',async()=>{
  const h=setup();
  await h.read().login('A1');
  h.control.holdSave=gate();
  const pending=h.read().save(action);
  await tick();
  assert.equal(h.read().status,'saving');
  h.unmount();
  assert.equal(await pending,false);
  await h.read().login('B1');
  h.control.holdSave.release();
  await tick();
  assert.equal(h.read().operator,'B1');
  assert.equal(h.read().draft,null);
  assert.equal(h.posts.length,0);
  h.unmount();
  await h.read().login('A2');
  assert.equal(h.read().draft,null);
  h.unmount();
  await h.read().login('A1');
  assert.equal(h.read().draft.reference,action.reference);
  assert.equal(h.posts.length,0);
  assert.equal(await h.read().save(action),true);
  assert.deepEqual(h.posts,[{operator:'A1',reference:action.reference}]);
  assert.equal(h.drafts.size,0);
});

test('unmount while awaiting booked receipt, original account reconciles without replay',async()=>{
  const h=setup();
  await h.read().login('A1');
  h.control.holdAck=gate();
  const pending=h.read().save(action);
  await tick();
  assert.equal(h.posts.length,1);
  assert.equal(h.drafts.size,1);
  h.unmount();
  assert.equal(await pending,false);
  await h.read().login('B1');
  h.control.holdAck.release();
  await tick();
  assert.equal(h.read().draft,null);
  assert.equal(h.read().customers[0].payments.length,0);
  assert.equal(h.drafts.size,1);
  h.unmount();
  await h.read().login('A2');
  assert.equal(h.read().customers[0].payments.length,1);
  assert.equal(h.read().draft,null);
  assert.equal(h.drafts.size,1);
  h.unmount();
  await h.read().login('A1');
  assert.equal(h.read().draft,null);
  assert.equal(h.drafts.size,0);
  assert.deepEqual(h.posts,[{operator:'A1',reference:action.reference}]);
  assert.equal(h.read().customers[0].payments.length,1);
  await h.read().refresh();
  assert.equal(h.posts.length,1);
});

test('receipt progress changes only after the draft write and clears after the reply',async()=>{
  const h=setup();
  await h.read().login('A1');
  h.control.holdSave=gate();
  h.control.holdAck=gate();
  const pending=h.read().save(action);
  await tick();
  assert.equal(h.read().receiptStep.stage,'storing');
  assert.equal(h.read().receiptStep.customerId,action.customerId);
  assert.equal(h.read().draft,null);
  assert.equal(h.posts.length,0);
  h.control.holdSave.release();await tick();
  assert.equal(h.read().receiptStep.stage,'sending');
  assert.equal(h.read().draft.reference,action.reference);
  assert.equal(h.posts.length,1);
  h.control.holdAck.release();await pending;
  assert.equal(h.read().receiptStep,null);
  assert.equal(h.read().draft,null);
});
test('late storage resolution cannot show old receipt status to next operator',async()=>{
  const h=setup();await h.read().login('A1');
  h.control.holdSave=gate();
  const old=h.read().save(action);await tick();
  h.read().logout();await h.read().login('B2');
  assert.equal(h.read().receiptStep,null);
  h.control.holdSave.release();await old;
  assert.equal(h.read().receiptStep,null);
  assert.equal(h.read().draft,null);
  assert.equal(h.posts.length,0);
});

const draftValue=JSON.stringify({customerId:1,amountMinor:action.amountMinor,
  reference:action.reference,customerRef:'QA-CLIENT'});
const slot=operator=>'barq360.receipt.v1.'+app+'.'+operator;

test('an old discard callback cannot clear an identical receipt in another workspace',async()=>{
  const h=setup();
  for(const op of ['A1','B1']) h.drafts.set(slot(op),draftValue);
  await h.read().login('A1');
  const old=h.read();
  old.logout();
  await h.read().login('B1');
  assert.equal(h.read().draft.reference,action.reference);
  assert.equal(await old.discardDraft(),false);
  assert.equal(h.drafts.get(slot('A1')),draftValue);
  assert.equal(h.drafts.get(slot('B1')),draftValue);
  assert.equal(await h.read().discardDraft(),true);
  assert.equal(h.drafts.has(slot('B1')),false);
  assert.equal(h.posts.length,0);
});

test('a revision-only poll notices a draft saved and removed in another window',async()=>{
  const h=setup();
  await h.read().login('A1');
  h.drafts.set(slot('A2'),draftValue);
  await h.poll();
  assert.equal(h.read().draft,null);
  h.drafts.set(slot('A1'),draftValue);
  await h.poll();
  assert.equal(h.read().draft?.reference,action.reference);
  h.drafts.delete(slot('A1'));
  await h.poll();
  assert.equal(h.read().draft,null);
  assert.equal(h.drafts.get(slot('A2')),draftValue);
  assert.equal(h.posts.length,0);
});

test('a revision-only poll retries failed local cleanup without reposting',async()=>{
  const h=setup();
  await h.read().login('A1');
  h.control.dropAck=true;
  assert.equal(await h.read().save(action),false);
  h.control.failClear=true;
  await h.read().refresh();
  assert.equal(h.read().storageWarning,true);
  assert.equal(h.drafts.size,1);
  h.control.failClear=false;
  await h.poll();
  assert.equal(h.read().storageWarning,false);
  assert.equal(h.drafts.size,0);
  assert.equal(h.read().draft,null);
  assert.deepEqual(h.posts,[{operator:'A1',reference:action.reference}]);
});

test('a delayed draft read during a 204 poll never updates a new operator after sign-out',async()=>{
  const h=setup();
  await h.read().login('A1');
  h.drafts.set(slot('A1'),draftValue);
  h.control.readGate=gate();
  await h.poll();
  assert.equal(h.control.waitingForRead,true);
  h.read().logout();
  await h.read().login('A2');
  h.control.readGate.release();
  await tick();
  assert.equal(h.read().operator,'A2');
  assert.equal(h.read().draft,null);
  assert.equal(h.posts.length,0);
  h.read().logout();
  await h.read().login('A1');
  assert.equal(h.read().draft.reference,action.reference);
});

test('a local read error on an unchanged ledger blocks receipt entry until storage recovers',async()=>{
  const h=setup();
  await h.read().login('B2');
  h.control.readError=true;
  await h.poll();
  assert.equal(h.read().storageWarning,true);
  assert.equal(await h.read().save(action),false);
  h.control.readError=false;
  await h.poll();
  assert.equal(h.read().storageWarning,false);
  assert.equal(h.posts.length,0);
});

// A successful receipt with a lost reply may be discovered by a delayed refresh.
// An old refresh cannot finalize cleanup after the user has left the session.
for (const exit of ['switch', 'unmount', 'deadline']) {
  test('cancelled reconciliation keeps the draft until verified after '+exit,async()=>{
    const h=setup();
    await h.read().login('A1');
    h.control.dropAck=true;
    assert.equal(await h.read().save(action),false);
    assert.equal(h.drafts.get(slot('A1')),draftValue);
    h.control.readGate=gate();
    const pending=h.read().refresh();
    await tick();
    assert.equal(h.control.waitingForRead,true);
    if(exit==='deadline') await h.deadline();
    if(exit==='unmount') h.unmount();
    else h.read().logout();
    await h.read().login('B1');
    h.control.readGate.release();
    await pending;await tick();
    assert.equal(h.read().operator,'B1');
    assert.equal(h.read().draft,null);
    assert.equal(h.drafts.get(slot('A1')),draftValue);
    h.read().logout();
    await h.read().login('A1');
    assert.equal(h.read().draft,null);
    assert.equal(h.drafts.size,0);
    assert.equal(h.read().customers[0].payments.length,1);
    assert.deepEqual(h.posts,[{operator:'A1',reference:action.reference}]);
  });
}

test('previously rendered receipt callback stays blocked after a new storage warning',async()=>{
  const h=setup();
  await h.read().login('A1');
  const prior=h.read().save;
  h.control.readError=true;
  await h.poll();
  assert.equal(h.read().storageWarning,true);
  h.control.readError=false;
  assert.equal(await prior(action),false);
  assert.equal(h.drafts.size,0);
  assert.equal(h.posts.length,0);
  await h.poll();
  assert.equal(h.read().storageWarning,false);
  assert.equal(await h.read().save(action),true);
  assert.equal(h.posts.length,1);
});

test('cold start with a delayed secure read waits for the right operator and never replays',async()=>{
  const h=setup();
  h.drafts.set(slot('A1'),draftValue);
  h.control.readGate=gate();
  const pending=h.read().login('A1');
  await tick();
  assert.equal(h.control.waitingForRead,true);
  assert.equal(h.read().ready,false);
  h.read().logout();
  await h.read().login('A2');
  h.control.readGate.release();
  assert.equal(await pending,false);
  assert.equal(h.read().operator,'A2');
  assert.equal(h.read().draft,null);
  h.read().logout();h.unmount();
  await h.read().login('A1');
  assert.equal(h.read().draft.reference,action.reference);
  assert.equal(h.drafts.get(slot('A1')),draftValue);
  assert.equal(h.posts.length,0);
});


// SecureStore reads twice on reconciliation. A session can end during the second
// read, after the earlier snapshot has already matched the server receipt.
for(const purpose of ['reconcile','discard'])for(const leave of ['deadline','switch','unmount']) {
  test('cancelled inner draft comparison defers '+purpose+' after '+leave,async()=>{
    const h=setup();
    await h.read().login('A1');
    if(purpose==='reconcile') {
      h.control.dropAck=true;
      assert.equal(await h.read().save(action),false);
    } else {
      h.drafts.set(slot('A1'),draftValue);
      await h.poll();
    }
    h.control.holdRemoval={...gate(),count:purpose==='reconcile'?2:1};
    const pending=purpose==='reconcile'?h.read().refresh():h.read().discardDraft();
    await tick();
    assert.equal(h.control.removalPending,true);
    if(leave==='deadline')await h.deadline();
    if(leave==='unmount')h.unmount();
    else h.read().logout();
    for(const user of ['A2','B1']) {
      await h.read().login(user);
      assert.equal(h.read().operator,user);
      assert.equal(h.read().draft,null);
      assert.equal(h.read().customers[0].payments.length,Number(user==='A2'&&purpose==='reconcile'));
      h.read().logout();
    }
    h.control.holdRemoval.release();
    await pending;await tick();
    assert.equal(h.drafts.get(slot('A1')),draftValue);
    await h.read().login('A1');
    if(purpose==='discard') {
      assert.equal(h.read().draft.reference,action.reference);
      assert.equal(await h.read().discardDraft(),true);
    }
    assert.equal(h.drafts.size,0);
    assert.equal(h.posts.length,Number(purpose==='reconcile'));
  });
}

test('a cold start waits for an interrupted write without leaking it or posting it',async()=>{
  const h=setup();
  await h.read().login('A1');
  h.control.holdSave=gate();
  const saving=h.read().save(action);
  await tick();
  h.unmount();
  assert.equal(await saving,false);
  for (const user of ['A2','B1']) {
    await h.read().login(user);
    assert.equal(h.read().draft,null);
    h.read().logout();
  }
  const open=h.read().login('A1');
  await tick();
  assert.equal(h.read().ready,false);
  h.control.holdSave.release();
  assert.equal(await open,true);
  assert.equal(h.read().draft.reference,action.reference);
  assert.equal(h.posts.length,0);
});


for(const outcome of ['removed','retained']) {
  test('after dispatched cleanup times out the operator must recheck before discard '+outcome,async()=>{
    const h=setup();
    h.drafts.set(slot('A1'),draftValue);
    await h.read().login('A1');
    h.control.holdDelete=gate();
    const old=h.read();
    const pending=old.discardDraft();
    await tick();
    assert.equal(h.control.dispatched,true);
    await h.deadline();
    assert.equal(await pending,false);
    assert.equal(h.read().storageWarning,true);
    h.control.failClear=outcome==='retained';
    h.control.holdDelete.release();
    await tick();
    h.control.failClear=false;
    assert.equal(h.drafts.has(slot('A1')),outcome==='retained');
    assert.equal(await old.discardDraft(),false);
    assert.equal(await h.read().discardDraft(),false);
    await h.poll();
    assert.equal(h.read().storageWarning,false);
    assert.equal(!!h.read().draft,outcome==='retained');
    assert.equal(await old.discardDraft(),false);
    if(outcome==='retained')assert.equal(await h.read().discardDraft(),true);
    assert.equal(h.drafts.size,0);
    assert.equal(h.posts.length,0);
  });
}

test('post-warning revision-only recovery requires fresh collection and discard decisions',async()=>{
  const h=setup();
  h.drafts.set(slot('A1'),draftValue);
  await h.read().login('A1');
  const old=h.read();
  h.control.readError=true;await h.poll();
  assert.equal(h.read().storageWarning,true);
  h.control.readError=false;await h.poll();
  assert.equal(h.read().storageWarning,false);
  assert.equal(await old.save(action),false);
  assert.equal(await old.discardDraft(),false);
  assert.equal(h.drafts.get(slot('A1')),draftValue);
  assert.equal(h.posts.length,0);
  assert.equal(await h.read().save(action),true);
  assert.equal(h.posts.length,1);
});

test('a delayed committed cleanup cannot clear a peer receipt on reconnect',async()=>{
  const h=setup();
  h.drafts.set(slot('A1'),draftValue);h.drafts.set(slot('A2'),draftValue);
  await h.read().login('A1');
  h.control.holdDelete=gate();
  const pending=h.read().discardDraft();
  await tick();assert.equal(h.control.dispatched,true);
  h.unmount();
  await h.read().login('A2');
  assert.equal(h.read().draft.reference,action.reference);
  h.control.holdDelete.release();
  assert.equal(await pending,false);await tick();
  assert.equal(h.drafts.has(slot('A1')),false);
  assert.equal(h.drafts.get(slot('A2')),draftValue);
  h.read().logout();await h.read().login('B1');
  assert.equal(h.read().draft,null);
  assert.equal(h.posts.length,0);
});


for(const op of ['discard','collect']){
  test('a second connection loss requires a fresh decision after 204 for '+op,async()=>{
    const h=setup();
    h.drafts.set(slot('A1'),draftValue);
    await h.read().login('A1');
    const attempts=[];
    for(let i=0;i<2;i++){
      attempts.push(h.read());
      h.control.offline=true;
      assert.equal(await h.read().refresh(),false);
      assert.equal(h.read().status,'reconnecting');
      assert.equal(await h.read().save(action),false);
      h.control.offline=false;
      await h.poll();
      assert.equal(h.read().status,'ready');
      assert.equal(h.read().draft.reference,action.reference);
    }
    const run=journal=>op==='discard'?journal.discardDraft():journal.save(action);
    for(const prior of attempts)assert.equal(await run(prior),false);
    assert.equal(h.drafts.get(slot('A1')),draftValue);
    assert.equal(h.posts.length,0);
    assert.equal(await run(h.read()),true);
    assert.equal(h.posts.length,Number(op==='collect'));
    assert.equal(h.drafts.size,0);
  });
}

test('discard stays blocked during the disconnected review itself',async()=>{
  const h=setup();
  h.drafts.set(slot('A1'),draftValue);await h.read().login('A1');
  h.control.offline=true;
  await h.read().refresh();
  assert.equal(h.read().ready,false);
  assert.equal(await h.read().discardDraft(),false);
  assert.equal(h.drafts.get(slot('A1')),draftValue);
});

for(const operator of ['A2','B1']){
  test('a prior expiry callback cannot log out the newer operator '+operator,async()=>{
    const h=setup();
    await h.read().login('A1');
    const queued=h.capturedExpiry();
    h.read().logout();await h.read().login(operator);
    queued();await tick();
    assert.equal(h.read().operator,operator);
    assert.equal(h.read().ready,true);
    h.capturedExpiry()();
    assert.equal(h.read().status,'expired');
    assert.equal(h.read().customers.length,0);
  });

  test('late unauthorized response after expiry leaves the new session active '+operator,async()=>{
    const h=setup();
    h.drafts.set(slot('A1'),draftValue);await h.read().login('A1');
    h.control.expiredReply=gate();
    const pending=h.read().refresh();await tick();
    assert.equal(h.control.expiredStarted,true);
    h.capturedExpiry()();
    await h.read().login(operator);
    h.control.expiredReply.release();
    await pending;await tick();
    assert.equal(h.read().ready,true);
    assert.equal(h.read().operator,operator);
    assert.equal(h.read().draft,null);
    assert.equal(h.drafts.get(slot('A1')),draftValue);
    assert.equal(h.posts.length,0);
  });
}
