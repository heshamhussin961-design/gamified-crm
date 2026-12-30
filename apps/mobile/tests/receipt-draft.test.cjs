const test=require('node:test');
const assert=require('node:assert/strict');
const {receiptDraft}=require('../lib/receiptDraft');
const vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync(require.resolve('../lib/draftAdapter'),'utf8');
function harness(){
  const rows=new Map();
  const secure={async getItemAsync(k){return rows.get(k)??null},async setItemAsync(k,v){rows.set(k,v)},
    async deleteItemAsync(k){rows.delete(k)}};
  const mod={exports:null};
  vm.runInNewContext(source,{module:mod,require:n=>{assert.equal(n,'expo-secure-store');return secure}});
  const open=(operator='A1',product='company')=>receiptDraft(product,{operator,workspace:operator[0],token:'transient'},mod.exports);
  return {rows,open};
}
const cmd={op:'collect',amountMinor:1025,customerId:1,reference:'BANK/1.25'};
const rows=[{id:1,reference:'FAKE-C',name:'Synthetic',payments:[]}];
test('unconfirmed receipt survives reopening, isolated by product, account and space',async()=>{
  const h=harness();
  const saved=await h.open().save(cmd,rows);
  assert.deepEqual(await h.open().reconcile(rows),saved);
  assert.equal(await h.open('A2').read(),null);
  assert.equal(await h.open('B1').read(),null);
  assert.equal(await h.open('A1','estate').read(),null);
  assert.doesNotMatch([...h.rows.values()][0],/transient|Synthetic/);
});
test('only the exact booked payment on the original customer clears a draft',async()=>{
  const {open}=harness();
  const d=await open().save(cmd,rows);
  for(const patch of [{reference:'OTHER'}, {id:2}, {payments:[{...cmd,amountMinor:3}]}])
    assert.deepEqual(await open().reconcile([{...rows[0],payments:[cmd],...patch}]),d);
  assert.equal(await open().reconcile([{...rows[0],payments:[cmd]}]),null);
  assert.equal(await open().read(),null);
});
test('a pending receipt cannot be replaced or discarded by a different receipt',async()=>{
  const {open}=harness();
  const saved=await open().save(cmd,rows);
  await assert.rejects(open().save({...cmd,amountMinor:1},rows));
  await assert.rejects(open().clear({...saved,reference:'ANOTHER'}));
  await assert.rejects(open().save({...cmd,customerId:22},rows));
  assert.deepEqual(await open().read(),saved);
  await open().clear(saved);
  assert.equal(await open().read(),null);
});

function device() {
  const files=new Map();
  let fail=false;
  const fake={
    getItemAsync:async key=>files.get(key)??null,
    setItemAsync:async (key,value)=>{ if(fail){fail=false; throw Error('storage unavailable');} files.set(key,value); },
    deleteItemAsync:async key=>{files.delete(key);}
  };
  const src=require('node:fs').readFileSync(require.resolve('../lib/draftAdapter.js'),'utf8');
  const local={exports:null};
  require('node:vm').runInNewContext(src,{module:local,require:id=>{
    assert.equal(id,'expo-secure-store');
    return fake;
  }});
  return {files,store:local.exports,failNext(){fail=true;}};
}

test('two simultaneous saves cannot both reserve the same operator slot',async()=>{
  const {store}=device();
  assert.deepEqual(await Promise.all([store('save','company.A1','one'),store('save','company.A1','two')]),[true,false]);
  assert.equal(await store('read','company.A1'),'one');
});

test('after clearing a matched draft the next queued save sees the cleared slot',async()=>{
  const {store}=device();
  await store('save','estate.A1','old');
  assert.deepEqual(await Promise.all([
    store('remove','estate.A1','old'),store('save','estate.A1','new'),
    store('remove','estate.A1','old'),store('read','estate.A1')
  ]),[true,true,false,'new']);
});

test('a failed write is reported and does not block the following retry',async()=>{
  const {store,failNext}=device();
  failNext();
  const first=store('save','company.A1','failed');
  const retry=store('save','company.A1','retry');
  await assert.rejects(first,/storage unavailable/);
  assert.equal(await retry,true);
  assert.equal(await store('read','company.A1'),'retry');
});

test('reading a previous version preserves the key and separates operators',async()=>{
  const {files,store}=device();
  files.set('barq360.receipt.v1.estate.B2','pending');
  assert.equal(await store('read','estate.B2'),'pending');
  assert.equal(await store('read','estate.B1'),null);
  assert.equal(await store('read','company.B2'),null);
  assert.equal(await store('save','estate.B2','other'),false);
  assert.equal(files.size,1);
});
