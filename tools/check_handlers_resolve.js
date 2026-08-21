/* بيتأكد إن كل دالة بتتنادى من المعالجات المحوّلة لسه معرّفة في كود
 * بيتحمّل على نفس الصفحة. ده أهم فحص بعد التحويل: معالج بينده دالة
 * مش موجودة = زرار واقف من غير أي خطأ ظاهر. */
const fs = require('fs');
const path = require('path');
const ROOT = path.resolve(__dirname, '..');

const read = (p) => { try { return fs.readFileSync(path.join(ROOT, p), 'utf8'); } catch (e) { return ''; } };

// كل الكود اللي بيتحمّل على /admin
let all = read('templates/admin.html') + '\n' + read('static/js/app-admin.js') + '\n';
for (const d of ['static/js', 'static/js/app', 'static/js/inline', 'static/js/pages', 'static']) {
  const dir = path.join(ROOT, d);
  if (!fs.existsSync(dir)) continue;
  for (const f of fs.readdirSync(dir)) {
    if (f.endsWith('.js') && !f.includes('.min.')) all += read(path.join(d, f)) + '\n';
  }
}

const gen = read('static/js/handlers-generated.js');
const names = new Set();
for (const m of gen.matchAll(/([A-Za-z_$][\w$]*)\s*\(/g)) names.add(m[1]);

const BUILTIN = new Set(['function', 'if', 'for', 'while', 'return', 'typeof', 'switch',
  'catch', 'alert', 'confirm', 'prompt', 'parseInt', 'parseFloat', 'isNaN', 'String',
  'Number', 'Boolean', 'Array', 'Object', 'JSON', 'Math', 'Date', 'RegExp', 'Promise',
  'Set', 'Map', 'Error', 'setTimeout', 'setInterval', 'clearTimeout', 'clearInterval',
  'requestAnimationFrame', 'encodeURIComponent', 'decodeURIComponent', 'btoa', 'atob',
  'getElementById', 'querySelector', 'querySelectorAll', 'getComputedStyle', 'fetch',
  'event', 'add', 'remove', 'toggle', 'contains', 'preventDefault', 'stopPropagation',
  'focus', 'blur', 'click', 'reset', 'submit', 'trim', 'split', 'join', 'map', 'filter',
  'forEach', 'includes', 'indexOf', 'slice', 'replace', 'toLowerCase', 'toUpperCase',
  'push', 'pop', 'writeText', 'closest', 'matches', 'scrollIntoView', 'toFixed',
  'stopImmediatePropagation', 'var', 'let', 'const', 'new', 'delete', 'void', 'await']);

const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const missing = [];
for (const n of names) {
  if (BUILTIN.has(n)) continue;
  const e = esc(n);
  const re = new RegExp(
    `function\\s+${e}\\b` +
    `|(?:var|let|const)\\s+${e}\\s*=` +
    `|window\\.${e}\\s*=` +
    `|\\b${e}\\s*=\\s*(?:async\\s*)?(?:function|\\()` +
    `|\\b${e}\\s*:\\s*(?:async\\s*)?function` +
    `|\\.${e}\\s*=\\s*`);
  if (!re.test(all)) missing.push(n);
}

console.log('دوال متنادية من المعالجات المحوّلة: ' + names.size);
if (missing.length) {
  console.log('❌ مش لاقيين تعريف (' + missing.length + '):');
  for (const m of missing) console.log('   ' + m);
  process.exit(1);
}
console.log('✅ كلها لسه معرّفة');
