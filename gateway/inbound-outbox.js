'use strict';
// Durable callback delivery to our own CRM; never a customer-send retry queue.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

function createOutbox(directory, deliver) {
  fs.mkdirSync(directory, { recursive: true, mode: 0o700 });
  let active = false;
  async function flush() {
    if (active) return;
    active = true;
    try {
      const names = fs.readdirSync(directory).filter(name => /^\d+-[a-f0-9]{64}\.json$/.test(name)).sort();
      for (const name of names) {
        const file = path.join(directory, name);
        const event = JSON.parse(fs.readFileSync(file, 'utf8'));
        // A failed/unknown callback remains durable. The CRM deduplicates by WhatsApp ID.
        await deliver(event);
        fs.unlinkSync(file);
      }
    } finally {
      active = false;
    }
  }
  async function enqueue(event) {
    const key = crypto.createHash('sha256').update(event.account_id + '|' + event.wa_msg_id).digest('hex');
    if (!fs.readdirSync(directory).some(name => name.endsWith('-' + key + '.json'))) {
      const name = Date.now() + '-' + key + '.json';
      const temp = path.join(directory, name + '.tmp');
      const fd = fs.openSync(temp, 'w', 0o600);
      try { fs.writeFileSync(fd, JSON.stringify(event)); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
      fs.renameSync(temp, path.join(directory, name));
    }
    await flush();
  }
  return { enqueue, flush };
}
module.exports = { createOutbox };
