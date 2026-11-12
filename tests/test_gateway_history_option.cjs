const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../gateway/server.js'), 'utf8');

async function check(value, expected) {
  const calls = [], handlers = {};
  let socketOptions;
  const logger = { info() {}, warn() {}, error() {}, debug() {} };
  const app = { use() {}, param() {}, post() {}, get() {}, listen() {} };
  const express = () => app;
  express.json = () => () => {};
  express.static = () => () => {};
  const modules = {
    express,
    '@whiskeysockets/baileys': {
      default: options => { socketOptions = options; return { ev: { on: (name, handler) => { handlers[name] = handler; } } }; },
      useMultiFileAuthState: async () => ({ state: {}, saveCreds() {} }),
      fetchLatestBaileysVersion: async () => ({ version: [2, 0, 0] }),
      DisconnectReason: {},
    },
    qrcode: {}, axios: { post: async (...args) => calls.push(args) }, pino: () => logger, path,
    fs: { mkdirSync() {}, existsSync: () => false, readFileSync: () => { throw Error('Empty new session'); } },
  };
  const env = { WA_GATEWAY_SECRET: 'synthetic-test-secret' };
  if (value !== undefined) env.WA_SYNC_HISTORY = value;
  const context = vm.createContext({ require: name => modules[name], process: { env }, __dirname: '/gateway', console, setTimeout: () => 0, Buffer });
  vm.runInContext(source + '\nglobalThis.startForTest = startSession;', context);
  await context.startForTest('6c49da27-4c59-4986-bf1e-d0b170be11dc');
  assert.equal(socketOptions.syncFullHistory, expected);
  await handlers['messaging-history.set']({ chats: [{ id: '971500000000@s.whatsapp.net' }], contacts: [], messages: [] });
  assert.equal(calls.length, expected ? 1 : 0);
  if (expected) assert.ok(calls[0][0].endsWith('/api/wa/gateway/history'));
}
(async () => { await check('0', false); await check('false', false); await check(undefined, true); console.log('3 history opt-in compatibility checks passed'); })().catch(error => { console.error(error); process.exitCode = 1; });
