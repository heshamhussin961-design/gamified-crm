// The actual legacy loader, delegated button callback, and prompt use in-memory doubles only.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const script = fs.readFileSync(path.resolve(__dirname, '../static/js/app/03-leaderboard.js'), 'utf8');
const permissions = script.slice(script.indexOf('function transactionActions('), script.indexOf('function viewTransaction('));
assert.match(permissions, /function transactionActions/);
const flow = permissions + script.slice(script.indexOf('async function loadTransactions('), script.indexOf('async function editTransaction('));
function harness(options = {}) {
  const notices = [], prompts = [], requests = [], reads = [], handlers = [];
  const refs = [];
  const row = { id: 'example', type: 'sale', status: 'approved', payment_status: 'partial',
    commission_amount: '200.10', collected_amount: '75.25', ...options.row };
  const table = { children: [], innerHTML: '' };
  const controls = { '#txn-body': table, '#txn-summary': {}, '#txn-status': { value: 'approved' }, '#txn-search': { value: 'mock' } };
  const app = {
    window: {}, document: { querySelector: () => null }, URLSearchParams,
    txnTypeFilter: 'sale', TXN_STATUS_BADGE: {}, TXN_STATUS_LABELS: {},
    esc: String, fmtDate: () => '-', currentRole: () => 'accountant', getLang: () => options.lang || 'en',
    $: key => controls[key],
    __on: (event, fn) => 'data-test-id="' + (handlers.push(fn) - 1) + '"',
    prompt: (message, initial) => {
      if (initial === '') {
        refs.push(message);
        return options.reference === undefined ? 'ext-1' : options.reference;
      }
      prompts.push({ message, initial });
      return options.answer;
    },
    toast: (message, type) => notices.push({ message, type }),
    async api(url, opts) {
      if (!opts) {
        reads.push(url);
        return { transactions: [{ ...row }] };
      }
      requests.push({ url, method: opts.method, ...JSON.parse(JSON.stringify(opts.body)) });
      if (options.post) await options.post(row, requests.length);
      return options.response ?? { transaction: { ...row }, receipt: {
        reference: opts.body.receipt_reference, duplicate: false, revenue_synced: true, ...options.receipt,
      } };
    },
  };
  vm.runInNewContext(flow, app);
  function click() {
    const match = table.innerHTML.match(/<button data-test-id="(\d+)"[^>]*>💵<\/button>/);
    assert.ok(match, table.innerHTML);
    return handlers[Number(match[1])]();
  }
  return { app, prompts, refs, notices, requests, reads, row, table, click,
    pay: () => app.collectTxn(row.id, row.commission_amount, row.collected_amount) };
}

test('legacy button posts the installment and prior balance separately', async () => {
  const h = harness({ answer: ' 20.01 ' });
  await h.app.loadTransactions();
  await h.click();
  assert.deepEqual(h.requests, [{ url: '/api/transactions/example/collect', method: 'POST',
    amount: 20.01, expected_collected_amount: 75.25, add_to_previous: true, receipt_reference: 'EXT-1' }]);
  assert.match(h.prompts[0].message, /75\.25/);
  assert.equal(h.prompts[0].initial, '124.85');
  assert.equal(h.notices.at(-1).type, 'success');
  assert.equal(h.reads.length, 2);
});

test('null previous balance starts at zero and Arabic decimal input is exact', async () => {
  const h = harness({ lang: 'ar', answer: '١٢٫٣٤', row: { collected_amount: null } });
  await h.pay();
  assert.equal(h.requests[0].expected_collected_amount, 0);
  assert.equal(h.requests[0].amount, 12.34);
  assert.match(h.prompts[0].message, /0\.00/);
});

test('intact cents at fractional boundary', async () => {
  const h = harness({ answer: '0.20', row: { commission_amount: 0.3, collected_amount: 0.1 } });
  await h.pay();
  assert.equal(h.prompts[0].initial, '0.20');
  assert.equal(h.requests[0].amount, 0.2);
  assert.equal(h.requests[0].expected_collected_amount, 0.1);
});

test('cancel never posts', async () => {
  const h = harness({ answer: null });
  await h.pay();
  assert.equal(h.requests.length + h.notices.length, 0);
});

test('reject blank, signed, malformed, extra decimals, exponent, zero and excess amounts', async () => {
  for (const answer of ['', ' ', '-1', '1e2', '10 AED', '1,2', '0', '0.00', '1.234', '1.000', '124.86', 'Infinity']) {
    const h = harness({ answer });
    await h.pay();
    assert.equal(h.requests.length, 0, answer);
    assert.equal(h.notices.at(-1).type, 'error');
  }
});

test('no new payment on malformed, negative or exhausted original values', async () => {
  for (const collected_amount of ['bad', '1.000', '-0.25', '', '200.10', '200.11']) {
    const h = harness({ row: { collected_amount }, answer: '1' });
    await h.pay();
    assert.equal(h.requests.length, 0);
    assert.equal(h.prompts.length, 0);
  }
});

test('409 refreshes current filter, asks for review and only retries on a new click', async () => {
  const h = harness({ answer: '12', post(row, attempt) {
    if (attempt === 1) {
      row.collected_amount = '110.35';
      throw Object.assign(new Error('conflict'), { status: 409 });
    }
  } });
  await h.app.loadTransactions();
  await h.click();
  assert.equal(h.requests.length, 1);
  assert.equal(h.prompts.length, 1);
  assert.equal(h.reads.length, 2);
  assert.equal(h.reads[0], h.reads[1]);
  assert.match(h.notices.at(-1).message, /review/i);
  assert.equal(h.notices.at(-1).type, 'warn');
  assert.match(h.table.innerHTML, /110\.35/);
  await h.click();
  assert.equal(h.requests[1].expected_collected_amount, 110.35);
  assert.equal(h.prompts[1].initial, '89.75');
});

test('non-conflict error does not trigger resubmission', async () => {
  const h = harness({ answer: '1', post: () => { throw Object.assign(new Error('Denied'), { status: 403 }); } });
  await h.pay();
  assert.equal(h.requests.length, 1);
  assert.equal(h.reads.length, 0);
  assert.equal(h.notices.at(-1).type, 'error');
});

test('double click while first save runs produces one request', async () => {
  let finish;
  const waiting = new Promise(resolve => { finish = resolve; });
  const h = harness({ answer: '1', post: () => waiting });
  const first = h.pay();
  const second = h.pay();
  finish();
  await Promise.all([first, second]);
  assert.equal(h.requests.length, 1);
  assert.equal(h.prompts.length, 1);
  assert.equal(h.refs.length, 1);
});

test('reference is entered explicitly and normalized only after ASCII validation', async () => {
  for (const reference of [' a12 ', ' 9_', 'x-1.a/_5', 'a'.repeat(64)]) {
    const h = harness({ answer: '12', reference });
    await h.pay();
    assert.equal(h.refs.length, 1);
    assert.match(h.refs[0], /reference/i);
    if (reference.trim().length < 3) {
      assert.equal(h.requests.length, 0);
    } else {
      assert.equal(h.requests[0].receipt_reference, reference.trim().toUpperCase());
    }
  }
});

test('receipt reference cancellation and invalid external IDs never send or generate a substitute', async () => {
  for (const reference of [null, '', '  ', 'ab', 'a'.repeat(65), '/ABC', '-xyz', '.ab', '_1a', 'A B', 'AA +BB', 'A,1', 'AA٣٤', 'AAß', 'aaı']) {
    const h = harness({ answer: '0.01', reference });
    await h.pay();
    assert.equal(h.requests.length, 0, String(reference));
    assert.equal(h.reads.length, 0);
    if (reference === null) assert.equal(h.notices.length, 0);
    else assert.equal(h.notices.at(-1).type, 'error');
  }
});

test('invalid amount never asks for an external receipt', async () => {
  const h = harness({ answer: '124.86' });
  await h.pay();
  assert.equal(h.refs.length, 0);
});

test('repeat payment explicitly indicates no second amount added', async () => {
  const h = harness({ answer: '10', reference: 'ext-123', receipt: { duplicate: true } });
  await h.pay();
  assert.equal(h.requests.length, 1);
  assert.equal(h.reads.length, 1);
  assert.equal(h.notices.at(-1).type, 'warn');
  assert.match(h.notices.at(-1).message, /EXT-123/);
  assert.match(h.notices.at(-1).message, /already recorded/i);
});

test('pending revenue sync is distinct from failed payment, including duplicates', async () => {
  for (const duplicate of [true, false]) {
    const h = harness({ answer: '1', receipt: { duplicate, revenue_synced: false } });
    await h.pay();
    const notice = h.notices.at(-1);
    assert.match(notice.message, /revenue sync pending/i);
    assert.match(notice.message, duplicate ? /already recorded/i : /payment recorded/i);
    assert.equal(notice.type, 'warn');
    assert.equal(h.requests.length, 1);
  }
});

test('Arabic 409 names the reference and requires manual review without another write', async () => {
  const h = harness({ lang: 'ar', answer: '٢', reference: 'pay-42', post() {
    throw Object.assign(new Error('conflict'), { status: 409 });
  } });
  await h.pay();
  assert.equal(h.requests.length, 1);
  assert.equal(h.reads.length, 1);
  assert.match(h.refs[0], /مرجع/);
  assert.match(h.notices.at(-1).message, /PAY-42/);
  assert.match(h.notices.at(-1).message, /راجع/);
});

test('mismatched or incomplete acknowledgement never reports new money collected', async () => {
  for (const response of [{}, { transaction: { id: 'example' } },
    { transaction: { id: 'wrong' }, receipt: { reference: 'EXT-1', duplicate: false, revenue_synced: true } },
    { transaction: { id: 'example' }, receipt: { reference: 'BAD-1', duplicate: false, revenue_synced: true } },
    { transaction: { id: 'example' }, receipt: { reference: 'EXT-1', duplicate: 'false', revenue_synced: true } }]) {
    const h = harness({ answer: '2', response });
    await h.pay();
    assert.equal(h.requests.length, 1);
    assert.equal(h.reads.length, 1);
    assert.equal(h.notices.at(-1).type, 'warn');
    assert.match(h.notices.at(-1).message, /confirm/i);
  }
});

test('uncertain network result keeps the original reference and never resubmits', async () => {
  const h = harness({ answer: '1', post() { throw new Error('offline'); } });
  await h.pay();
  assert.equal(h.requests.length, 1);
  assert.equal(h.reads.length, 1);
  assert.equal(h.notices.at(-1).type, 'warn');
  assert.match(h.notices.at(-1).message, /EXT-1/);
});
