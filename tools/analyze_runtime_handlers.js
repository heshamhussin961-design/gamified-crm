/* تصنيف معالجات `on*=` في app-admin.js بمحلّل جافاسكربت حقيقي.
 *
 * المحاولتين اللي فاتوا وقعوا لأن الـregex مايعرفش:
 *   • ده نص بـbacktick ولا بعلامة اقتباس عادية؟
 *   • فين نهاية `${…}` لما يكون جوّاها `}` (regex literal مثلاً)؟
 * acorn بيجاوب على الاتنين من الشجرة.
 */
const fs = require('fs');
const path = require('path');
const acorn = require('acorn');
const walk = require('acorn-walk');

const ROOT = path.resolve(__dirname, '..');
const SRC = path.join(ROOT, 'static', 'js', 'app-admin.js');
const code = fs.readFileSync(SRC, 'utf8');

const ast = acorn.parse(code, { ecmaVersion: 'latest', locations: true });

const RE = /\bon([a-z]+)\s*=\s*"/g;
const hits = [];
let m;
while ((m = RE.exec(code))) hits.push({ at: m.index, ev: m[1] });

// اجمع مدى كل نص/قالب في الملف
const spans = [];
walk.simple(ast, {
  TemplateLiteral(n) { spans.push({ kind: 'template', s: n.start, e: n.end, node: n }); },
  Literal(n) { if (typeof n.value === 'string') spans.push({ kind: 'string', s: n.start, e: n.end }); },
});
spans.sort((a, b) => (a.e - a.s) - (b.e - b.s));   // الأصغر أولاً = الأقرب احتواءً

const stats = {};
const detail = [];
for (const h of hits) {
  const owner = spans.find(sp => h.at >= sp.s && h.at < sp.e);
  const kind = owner ? owner.kind : 'خارج أي نص';
  stats[kind] = (stats[kind] || 0) + 1;
  detail.push({ ...h, kind, line: code.slice(0, h.at).split('\n').length });
}

console.log('إجمالي المعالجات: ' + hits.length + '\n');
for (const [k, v] of Object.entries(stats).sort((a, b) => b[1] - a[1])) {
  console.log('  ' + String(v).padStart(4) + '  ' + k);
}

const inString = detail.filter(d => d.kind === 'string');
if (inString.length) {
  console.log('\nاللي جوّه نصوص عادية (مايقبلوش ${}) — أول ١٠:');
  for (const d of inString.slice(0, 10)) {
    console.log('   سطر ' + String(d.line).padStart(5) + '  on' + d.ev);
  }
}
