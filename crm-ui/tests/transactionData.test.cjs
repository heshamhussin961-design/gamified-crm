// Run from crm-ui with node --test tests/transactionData.test.cjs.
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const ts = require('typescript');
const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../src/pages/transactionData.ts'), 'utf8'), {
  compilerOptions: {module:ts.ModuleKind.CommonJS, target:ts.ScriptTarget.ES2020},
}).outputText;
const load = require('node:vm').compileFunction(code,['exports','require']);
function data(result) {
  const helpers = {};
  load(helpers, name => name === '../api' ? {api: async () => result} : {t: key => key});
  return helpers;
}
const sample = {page:1, per_page:25, total:1, transactions:[{id:'QA', type:'sale', status:'pending'}],
  summary:{total_count:1, total_amount:123, total_commission:2.46, pending_count:1}};

test('sale/rent, status and page share a query and clear independently', () => {
  const {dealPath} = data(sample);
  assert.equal(dealPath(2, 'sale', 'pending'), '/api/transactions?page=2&per_page=25&type=sale&status=pending');
  assert.equal(dealPath(1, ''), '/api/transactions?page=1&per_page=25');
});

test('partial responses, stale filters, repeated rows and missing totals cannot appear as valid results', async () => {
  const {readDeals, dealPath} = data(sample);
  const url = dealPath(1,'sale','pending');
  assert.equal(await readDeals(url), sample);
  for(const broken of [{page:2}, {total:2}, {summary:null}, {transactions:[]},
    {transactions:[{...sample.transactions[0],type:'rent'}]}, {summary:{...sample.summary,total_amount:null}},
    {total:2,transactions:[...sample.transactions,...sample.transactions],summary:{...sample.summary,total_count:2}}]) {
    await assert.rejects(data({...sample,...broken}).readDeals(url));
  }
});

test('collection is compared with commission and never sale value, distinguishing zero from missing', () => {
  const {collectedCommission} = data(sample);
  assert.deepEqual(collectedCommission({amount:500000,commission_amount:10000,collected_amount:'0'}), ['0',10000]);
  assert.deepEqual(collectedCommission({amount:500000,commission_amount:null}), [undefined,null]);
});

test('only a legacy collected marker infers a full commission when the original amount is absent or zero', () => {
  const {collectedCommission} = data(sample);
  const settled = {payment_status:'collected', commission_amount:'400.00'};
  for (const collected_amount of [undefined,null,0,'0.00']) {
    assert.equal(collectedCommission({...settled,collected_amount})[0], '400.00');
    assert.equal(collectedCommission({...settled,collected_amount,payment_status:'due'})[0], collected_amount);
  }
  assert.equal(collectedCommission({...settled,collected_amount:'225.25'})[0],'225.25');
});
