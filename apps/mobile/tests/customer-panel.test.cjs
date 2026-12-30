// Run with node --test and the existing mobile Babel toolchain. No device or network.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const vm=require('node:vm');
const dep=name=>require(require.resolve(name,{paths:[__dirname,path.join(process.cwd(),'apps/mobile')]}));
const code=dep('@babel/core').transformSync(
  fs.readFileSync(path.join(__dirname,'../components/CustomerPanel.js'),'utf8'),
  {configFile:false,babelrc:false,plugins:[dep('@babel/plugin-transform-react-jsx'),dep('@babel/plugin-transform-modules-commonjs')]},
).code;

// Exercise the panel's own JSX callbacks against replaceable synthetic snapshots.
function harness(customers=[], ar=false) {
  const state=[],saved=[];
  let index;
  const react={
    useRef(initial){return react.useState({current:initial})[0];},
    useState(initial){
      const i=index++;
      if(i>=state.length) state.push(initial);
      return [state[i],next=>{state[i]=typeof next==='function'?next(state[i]):next;}];
    },
    createElement(type,props,...children){return {type,...props,children};},
  };
  const exports={};
  vm.runInNewContext(code,{exports, require(id){
    assert.ok(['react','react-native'].includes(id));
    return id==='react'?react:{Text:'text',Pressable:'press',TextInput:'input',View:'view'};
  }});
  const journal={customers,ready:true,save:async op=>{saved.push(JSON.parse(JSON.stringify(op)));return true;}};
  function nodes(){
    index=0;
    const walk=n=>Array.isArray(n)?n.flatMap(walk):n?.children?[n,...walk(n.children)]:[];
    return walk(exports.default({journal,ar,colors:{},history:()=>({open:0,done:1})}));
  }
  const field=label=>nodes().find(n=>n.accessibilityLabel===label);
  const button=label=>nodes().find(n=>n.type==='press'&&n.children[0].children[0]===label);
  return {saved,journal,button,field,
    fill(label,value){assert.ok(field(label),label);field(label).onChangeText(value);},
    tap(label){const b=button(label);assert.ok(b&&!b.disabled,label);return b.onPress();},
    text(){return nodes().filter(n=>n.type==='text').map(n=>n.children.join('')).join(' ');},
  };
}
const base=Object.freeze({id:11,name:'Example',reference:'QA01',amountMinor:12575,paidMinor:0,payments:[],deliveredAt:null});
test('optional campaign is trimmed, blank keeps the old customer command',async()=>{
  for(const campaign of [' ', ' Test Ad ']){
    const ui=harness();
    ui.tap('New customer');
    ui.fill('Customer name','Example');ui.fill('Unique reference e.g. QA-101','QA01');
    ui.fill('Ad campaign (optional)',campaign);
    await ui.tap('Save customer');
    assert.deepEqual(ui.saved,[{op:'customer',name:'Example',reference:'QA01',...(campaign.trim()?{campaign:'Test Ad'}:{})}]);
  }
});
test('partial receipt in Arabic digits stays visible in details, only full payment permits delivery',async()=>{
  const ui=harness([{...base,campaign:'إعلان تجريبي'}],true);
  assert.match(ui.text(),/إعلان تجريبي/);
  ui.tap('التفاصيل');
  ui.fill('مبلغ التحصيل بالدرهم','٢٥٫٧٥');ui.fill('مرجع الإيصال',' qa_1 ');
  await ui.tap('تسجيل إيصال تجريبي');
  assert.deepEqual(ui.saved,[{op:'collect',customerId:11,amountMinor:2575,reference:'QA_1'}]);
  const payment={amountMinor:2575,reference:'QA_1',at:1735620000000};
  ui.journal.customers=[{...base,paidMinor:2575,payments:[payment]}];
  assert.equal(ui.field('مرجع الإيصال').value,'');
  assert.match(ui.text(),/100\.00 AED/);assert.match(ui.text(),/QA_1/);
  assert.ok(!ui.button('تأكيد التسليم'));
  ui.journal.customers=[{...base,paidMinor:12575,payments:[payment,{...payment,amountMinor:10000,reference:'QA_2'}]}];
  assert.ok(!ui.field('مرجع الإيصال'));
  await ui.tap('تأكيد التسليم');
  assert.deepEqual(ui.saved[1],{op:'deliver',customerId:11});
  ui.journal.customers[0].deliveredAt=1735700000000;
  assert.match(ui.text(),/تم التسليم/);assert.ok(!ui.button('تأكيد التسليم'));
});
test('rejects overpayment, non-ASCII, excess precision and archived duplicate references',()=>{
  const ui=harness([base,{...base,id:12,archived:true,paidMinor:20,payments:[{reference:'USED',amountMinor:20,at:1}]}]);
  ui.tap('Details');
  for(const [ref,sum] of [['QAX','125.76'],['QAX','1.000'],['QAX','0'],['used','1'],['_qa','2'],['ء','3'],['QAX','-1'],['QAX','0000000010.123'],['X'.repeat(65),'3']]){
    // Simulate native TextInput truncation. An oversized paste must not turn into a valid command.
    ui.fill('Receipt reference',ref.slice(0,ui.field('Receipt reference').maxLength));
    ui.fill('Receipt amount in AED',sum.slice(0,ui.field('Receipt amount in AED').maxLength));
    const b=ui.button('Record test receipt');assert.ok(!b||b.disabled,ref+sum);
  }
  assert.deepEqual(ui.saved,[]);
});
test('unconfirmed receipt preserves the draft, stale journal prevents another submit',async()=>{
  const ui=harness([base]);
  ui.tap('Details');ui.fill('Receipt amount in AED','5.5');ui.fill('Receipt reference','TR1');
  ui.journal.save=async()=>false;
  await ui.tap('Record test receipt');
  assert.equal(ui.field('Receipt amount in AED').value,'5.5');
  assert.equal(ui.field('Receipt reference').value,'TR1');
  ui.journal.ready=false;
  assert.ok(ui.button('Record test receipt').disabled);
});
test('inconsistent totals never enable delivery, restore command unchanged',async()=>{
  const ui=harness([{...base,paidMinor:12575,payments:[]}]);
  ui.tap('Details');
  assert.ok(!ui.button('Confirm delivery'));
  ui.journal.customers=[{...base,archived:true}];
  ui.tap('Archive');
  assert.ok(!ui.field('Receipt reference'));
  await ui.tap('Restore customer');
  assert.deepEqual(ui.saved,[{op:'restore',customerId:11}]);
});

test('bank references from the web use the same alphabet and never silently truncate',async()=>{
  for(const ref of ['bank/15.02','A'.repeat(64)]){
    const ui=harness([base]);
    ui.tap('Details');
    ui.fill('Receipt amount in AED','1.01');
    ui.fill('Receipt reference',ref);
    await ui.tap('Record test receipt');
    assert.deepEqual(ui.saved,[{op:'collect',customerId:11,amountMinor:101,reference:ref.toUpperCase()}]);
  }
});
test('a historical short receipt remains readable but new payments require a full reference',()=>{
  const ui=harness([{...base,paidMinor:100,payments:[{amountMinor:100,reference:'X1',at:1}]}]);
  ui.tap('Details');
  assert.match(ui.text(),/X1/);
  ui.fill('Receipt amount in AED','1.01');
  ui.fill('Receipt reference','Y2');
  const b=ui.button('Record test receipt');
  assert.ok(!b||b.disabled);
});

const pendingReceipt={customerId:11,customerRef:'QA01',amountMinor:4000,reference:'QA-SAVED'};
test('receipt fields distinguish unsaved, saving, device, and server states in each language',()=>{
  for(const ar of [false,true]){
    const ui=harness([base],ar);
    ui.tap(ar?'التفاصيل':'Details');
    ui.fill(ar?'مبلغ التحصيل بالدرهم':'Receipt amount in AED','40');
    assert.match(ui.text(),ar?/غير محفوظة/:/Not saved yet/);
    ui.fill(ar?'مرجع الإيصال':'Receipt reference','qa-saved');
    ui.journal.receiptStep={...pendingReceipt,stage:'storing'};
    assert.match(ui.text(),ar?/لا تغلق الشاشة/:/Keep this screen open/);
    ui.journal.receiptStep={...pendingReceipt,stage:'sending'};
    ui.journal.draft=pendingReceipt;
    assert.match(ui.text(),ar?/بانتظار تأكيد التحصيل/:/Waiting for payment confirmation/);
    ui.journal.receiptStep=null;
    assert.match(ui.text(),ar?/تم حفظ المسودة فقط/:/Only the draft is saved/);
    ui.journal.draft=null;
    ui.journal.receiptStep={...pendingReceipt,stage:'standalone'};
    assert.match(ui.text(),ar?/بدون مسودة محلية/:/No local draft/);
    ui.journal.receiptStep=null;
    ui.journal.customers=[{...base,paidMinor:4000,payments:[{amountMinor:4000,reference:'QA-SAVED',at:42}]}];
    assert.match(ui.text(),ar?/الإيصال مسجّل/:/Receipt confirmed/);
    assert.ok(ui.button(ar?'تسجيل إيصال تجريبي':'Record test receipt').disabled);
  }
});
test('a late acknowledgement cannot erase the next entry or a new amount',async()=>{
  for(const changed of ['Receipt amount in AED','Receipt reference']){
    const ui=harness([base]);
    ui.tap('Details');
    ui.fill('Receipt reference','QA-SAVED');
    ui.fill('Receipt amount in AED','40');
    let finish;
    ui.journal.save=()=>new Promise(resolve=>{finish=resolve});
    const pending=ui.tap('Record test receipt');
    ui.fill(changed,changed==='Receipt reference'?'NEW-8':'60');
    finish(true);await pending;
    assert.equal(ui.field('Receipt amount in AED').value,changed==='Receipt reference'?'40':'60');
    assert.equal(ui.field('Receipt reference').value,changed==='Receipt reference'?'NEW-8':'QA-SAVED');
  }
});
test('discard approval is tied to that receipt and preserves unrelated unsaved fields',async()=>{
  const ui=harness([base]);
  ui.tap('Details');
  ui.fill('Receipt amount in AED','23.5');ui.fill('Receipt reference','OTHER-8');
  ui.journal.draft=pendingReceipt;
  ui.tap('Discard draft');
  assert.ok(ui.button('Confirm discard'));
  ui.journal.draft={...pendingReceipt,amountMinor:4500};
  assert.ok(!ui.button('Confirm discard'));
  ui.journal.discardDraft=async()=>true;
  ui.tap('Discard draft');await ui.tap('Confirm discard');
  assert.equal(ui.field('Receipt reference').value,'OTHER-8');
  assert.equal(ui.field('Receipt amount in AED').value,'23.5');
});
test('matching reference on another customer never confirms a receipt',()=>{
  const ui=harness([base,{...base,id:12,archived:true,reference:'OTHER',paidMinor:4000,
    payments:[{reference:'QA-SAVED',amountMinor:4000,at:1}]}]);
  ui.tap('Details');
  ui.fill('Receipt reference','QA-SAVED');
  ui.fill('Receipt amount in AED','40');
  assert.match(ui.text(),/Receipt reference already in use/);
  assert.doesNotMatch(ui.text(),/Receipt confirmed/);
  assert.ok(ui.button('Record test receipt').disabled);
});

test('a second receipt cannot overwrite an earlier unconfirmed draft',()=>{
  const ui=harness([base]);
  ui.tap('Details');
  ui.fill('Receipt amount in AED','55');ui.fill('Receipt reference','DIFFERENT');
  ui.journal.draft=pendingReceipt;
  assert.ok(ui.button('Record test receipt').disabled);
  assert.match(ui.text(),/Review the earlier draft/);
});

// A committed customer write can finish after another editor has changed.
test('acknowledging an earlier customer never clears the next unsaved lead',async()=>{
  const ui=harness();
  ui.tap('New customer');
  ui.fill('Customer name','First');ui.fill('Unique reference e.g. QA-101','AD-A');
  let confirm;
  ui.journal.save=()=>new Promise(done=>{confirm=done;});
  const pending=ui.tap('Save customer');
  ui.fill('Customer name','Second');ui.fill('Unique reference e.g. QA-101','AD-B');
  ui.fill('Ad campaign (optional)','Campaign B');
  confirm(true);await pending;
  assert.equal(ui.field('Customer name')?.value,'Second');
  assert.equal(ui.field('Unique reference e.g. QA-101')?.value,'AD-B');
  assert.equal(ui.field('Ad campaign (optional)')?.value,'Campaign B');
});
test('a delayed customer creation cannot dismiss a receipt entered in another card',async()=>{
  const ui=harness([base]);
  ui.tap('New customer');ui.fill('Customer name','Another');ui.fill('Unique reference e.g. QA-101','QA02');
  let ack;
  ui.journal.save=()=>new Promise(ok=>{ack=ok;});
  const pending=ui.tap('Save customer');
  ui.tap('Details');ui.fill('Receipt reference','KEEP-01');ui.fill('Receipt amount in AED','10.75');
  ack(true);await pending;
  assert.equal(ui.field('Receipt reference')?.value,'KEEP-01');
  assert.equal(ui.field('Receipt amount in AED')?.value,'10.75');
  assert.equal(ui.saved.length,0);
});
test('receipt stays open when the customer name is saved, before or during edits',async()=>{
  for(const before of [true,false]){
    const ui=harness([base]);
    ui.tap('Details');ui.fill('Edit name','New Name');
    const write=()=>{ui.fill('Receipt reference','KEEP-02');ui.fill('Receipt amount in AED','42.30');};
    let ack;
    ui.journal.save=()=>new Promise(ok=>{ack=ok;});
    if(before) write();
    const pending=ui.tap('Save name');
    if(!before) write();
    ui.journal.customers=[{...base,name:'New Name'}];ack(true);await pending;
    assert.equal(ui.field('Receipt reference')?.value,'KEEP-02');
    assert.equal(ui.field('Receipt amount in AED')?.value,'42.30');
    assert.equal(ui.button('Use saved name'),undefined);
    assert.equal(ui.saved.length,0);
  }
});
test('a changed name typed during rename remains editable against the acknowledged version',async()=>{
  const ui=harness([base]);
  ui.tap('Details');ui.fill('Edit name','First');
  let ack;
  ui.journal.save=()=>new Promise(ok=>{ack=ok;});
  const pending=ui.tap('Save name');
  ui.fill('Edit name','Second');
  ui.journal.customers=[{...base,name:'First'}];ack(true);await pending;
  assert.equal(ui.field('Edit name')?.value,'Second');
  assert.equal(ui.button('Use saved name'),undefined);
  let payload;
  ui.journal.save=async row=>{payload=row;return false;};
  await ui.tap('Save name');
  assert.equal(payload.expectedName,'First');
  assert.equal(payload.name,'Second');
});

test('restore cannot overwrite a different unsaved receipt without confirmation',()=>{
  const ui=harness([base]);
  ui.journal.draft=pendingReceipt;
  ui.tap('Details');
  ui.fill('Receipt reference','NEW-10');
  ui.fill('Receipt amount in AED','28.25');
  ui.tap('Restore receipt draft');
  assert.equal(ui.field('Receipt reference').value,'NEW-10');
  assert.equal(ui.field('Receipt amount in AED').value,'28.25');
  ui.tap('Keep my entries');
  assert.ok(!ui.button('Replace with saved draft'));
  assert.equal(ui.field('Receipt reference').value,'NEW-10');
  ui.tap('Restore receipt draft');ui.tap('Replace with saved draft');
  assert.equal(ui.field('Receipt reference').value,'QA-SAVED');
  assert.equal(ui.field('Receipt amount in AED').value,'40.00');
  assert.deepEqual(ui.saved,[]);
});
test('restore approval expires on edit, new draft, operator change or competing discard',()=>{
  const ui=harness([base],true);
  const restore='استرجاع مسودة الإيصال',replace='استبدل بالمسودة المحفوظة';
  Object.assign(ui.journal,{workspace:'A',operator:'A1',draft:pendingReceipt});
  ui.tap('التفاصيل');
  ui.fill('مبلغ التحصيل بالدرهم','١٢٫٥');
  ui.tap(restore);
  const stale=ui.button(replace);
  ui.fill('مبلغ التحصيل بالدرهم','٣١');
  assert.ok(!ui.button(replace));
  stale.onPress();
  assert.equal(ui.field('مبلغ التحصيل بالدرهم').value,'٣١');
  ui.tap(restore);
  ui.journal.draft={...pendingReceipt,amountMinor:4300};
  assert.ok(!ui.button(replace));
  ui.tap(restore);
  ui.journal.operator='A2';
  assert.ok(!ui.button(replace));
  ui.tap(restore);ui.tap('استبعاد المسودة');
  assert.ok(!ui.button(replace));
  ui.tap(restore);
  assert.ok(!ui.button('تأكيد استبعاد المسودة'));
  ui.tap(replace);
  assert.equal(ui.field('مبلغ التحصيل بالدرهم').value,'43.00');
  assert.deepEqual(ui.saved,[]);
});
test('an empty form restores in one tap and never submits',()=>{
  const ui=harness([base]);
  ui.journal.draft=pendingReceipt;
  ui.tap('Details');ui.tap('Restore receipt draft');
  assert.equal(ui.field('Receipt reference').value,'QA-SAVED');
  assert.equal(ui.field('Receipt amount in AED').value,'40.00');
  assert.ok(!ui.button('Replace with saved draft'));
  assert.deepEqual(ui.saved,[]);
});

test('discard approval waits through storage uncertainty and expires after a fresh check',()=>{
  const ui=harness([base]);
  ui.tap('Details');
  ui.journal.draft=pendingReceipt;
  ui.journal.reviewVersion=0;
  ui.tap('Discard draft');
  assert.ok(!ui.button('Confirm discard').disabled);
  ui.journal.storageWarning=true;
  ui.journal.reviewVersion=1;
  assert.equal(ui.button('Discard draft').disabled,true);
  assert.equal(ui.button('Confirm discard').disabled,true);
  assert.ok(!ui.button('Keep it').disabled);
  ui.journal.storageWarning=false;
  assert.ok(!ui.button('Confirm discard'));
  ui.tap('Discard draft');
  assert.ok(!ui.button('Confirm discard').disabled);
});

test('draft replacement decision expires across a second connection interruption',()=>{
  const ui=harness([base]);
  ui.tap('Details');
  ui.fill('Receipt reference','OTHER-9');
  ui.fill('Receipt amount in AED','23.5');
  ui.journal.draft=pendingReceipt;
  ui.journal.reviewVersion=1;
  ui.tap('Restore receipt draft');
  const stale=ui.button('Replace with saved draft');
  assert.ok(stale);
  ui.journal.reviewVersion=2;
  assert.ok(!ui.button('Replace with saved draft'));
  stale.onPress();
  assert.equal(ui.field('Receipt reference').value,'OTHER-9');
  assert.equal(ui.field('Receipt amount in AED').value,'23.5');
  ui.tap('Restore receipt draft');
  ui.tap('Replace with saved draft');
  assert.equal(ui.field('Receipt reference').value,pendingReceipt.reference);
});
