const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { createOutbox } = require('../gateway/inbound-outbox');

(async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'wa-callback-test-'));
  try {
    const event = { account_id: 'synthetic', wa_msg_id: 'first', direction: 'inbound', body: 'hello' };
    const fail = createOutbox(root, async () => { throw Error('CRM unavailable'); });
    await assert.rejects(fail.enqueue(event));
    await assert.rejects(fail.enqueue(event));
    assert.equal(fs.readdirSync(root).length, 1);
    const accepted = [];
    const restarted = createOutbox(root, async data => accepted.push(data));
    await restarted.flush();
    assert.deepEqual(accepted, [event]);
    assert.equal(fs.readdirSync(root).length, 0);
    await restarted.enqueue({ ...event, wa_msg_id: 'second', direction: 'outbound' });
    assert.equal(accepted.length, 2);
    assert.equal(accepted[1].direction, 'outbound');
    console.log('Durable callback failure, dedupe, restart and both directions passed');
  } finally {
    fs.rmSync(root, { recursive: true }); // exact mkdtemp-owned test directory only
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
