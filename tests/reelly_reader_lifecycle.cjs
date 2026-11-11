// Exercise the real hook without credentials or source network calls.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const hook = fs.readFileSync(process.argv[2], 'utf8');
async function scenario(code) {
  let now = 0, calls = 0;
  const waiting = [];
  const native = () => { calls++; return new Promise(resolve => waiting.push(resolve)); };
  const window = {fetch:native};
  const context = {window, location:{origin:'https://find.reelly.io'}, URL, Request,
    AbortSignal, performance:{now:()=>now}};
  vm.runInNewContext(hook, context);
  const main = 'https://api-reelly.up.railway.app/api/internal/projects/2390';
  const reply = (status) => ({status,ok:status===200,text:async()=>'{}'});
  let p = window.fetch(main); waiting.shift()(reply(200)); await p;
  assert.equal(window.__saebCatalogReader.ready(),false,'early project response is not enough');
  now = 1000;
  p = window.fetch(main+'/parkings');
  now = 6000; assert.equal(window.__saebCatalogReader.ready(),false,'pending native requests must settle');
  waiting.shift()(reply(401)); await p;
  now = 10000; assert.equal(window.__saebCatalogReader.ready(),false,'native access failure invalidates old request');
  // Only the site itself initiates this successful response; the hook did not retry.
  assert.equal(calls,2);
  p = window.fetch(main); waiting.shift()(reply(200)); await p;
  now = 12999; assert.equal(window.__saebCatalogReader.ready(),false);
  now = 13000; assert.equal(window.__saebCatalogReader.ready(),true);
  p = window.__saebCatalogReader.read('/api/internal/projects/markers?limit=all');
  waiting.shift()(reply(code)); await assert.rejects(p, new RegExp('Source access paused: '+code));
  const stoppedCalls = calls;
  await assert.rejects(window.__saebCatalogReader.read('/api/internal/projects/2390'),/not ready/);
  assert.equal(calls,stoppedCalls,'collector never retries an access failure');
  assert.equal(window.__saebCatalogReader.ready(),false);
  window.__saebCatalogReader.stop();
  p = window.fetch(main); waiting.shift()(reply(200)); await p;
  assert.equal(calls,stoppedCalls+1,'normal website fetch is restored');
  assert.equal(window.__saebCatalogReader.ready(),false);
}
(async()=>{for(const code of [401,403,429])await scenario(code);console.log('reader lifecycle passed');})().catch(e=>{console.error(e);process.exit(1);});
