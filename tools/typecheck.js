#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  فحص الأسماء — «الدالة دي موجودة أصلاً؟»
 * ══════════════════════════════════════════════════════════════════
 *
 *  ليه موجود: أخطر باگ في الواجهة هو معالج بينده اسم مش موجود.
 *  بيرمي ReferenceError جوّه الـclosure، الزرار مايعملش حاجة،
 *  والمستخدم يقول «السيستم بايظ». الشكل ده اتلقى فعلاً في
 *  صفوف سجل التدقيق — الحلقة متغيّرها `e` والمعالج بينده `o`:
 *
 *      ${__on('dblclick', () => { viewOwner(… x.id === o.id …) })}
 *                                              ^^^ مش موجود
 *
 *  بنشغّل tsc على ملفات الواجهة كنطاق عام واحد، وبنرشّح النتيجة
 *  لنوع واحد بس: **اسم غير معرّف**. باقي بلاغات الأنواع (٤٥٠+
 *  منهم: خصائص ضمنية، nullability…) مالهاش لازمة على كود
 *  جافاسكربت من غير أنواع — وجودها كان هيخلّي الفحص ضوضاء
 *  والناس تتجاهله، وفحص متجاهَل = فحص مش موجود.
 *
 *  الأسماء اللي بتتعرّف بـ `window.X = …` في أي ملف بتتشال من
 *  النتيجة — دي عامة فعلاً وقت التشغيل والـtsc مابيشوفهاش.
 *
 *  التشغيل:  npm run typecheck      (جزء من npm run check)
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const { execFileSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const RESET = '\x1b[0m', RED = '\x1b[31m', GREEN = '\x1b[32m', DIM = '\x1b[2m', BOLD = '\x1b[1m';
const NL = '\n';

// ١) شغّل tsc. بيخرج بكود ≠0 لو فيه أي بلاغ — عادي، إحنا بنرشّح بنفسنا.
let out = '';
try {
  out = execFileSync('npx', ['tsc', '-p', 'jsconfig.json', '--noEmit'],
    { cwd: ROOT, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], shell: true });
} catch (e) {
  out = (e.stdout || '') + (e.stderr || '');
}

// بلاغات TS5xxx = غلط في الإعداد نفسه، مش في الكود. لازم تتقال بصوت عالي.
if (/error TS5\d{3}/.test(out)) {
  console.error(RED + 'فحص الأنواع مااشتغلش — فيه غلط في jsconfig.json:' + RESET);
  console.error(out.split(NL).filter((l) => /error TS5/.test(l)).join(NL));
  process.exit(2);
}

// ٢) الأسماء اللي بتتحط على window أو بتتعرّف في أي ملف واجهة:
//    دي عامة وقت التشغيل حتى لو tsc شايف كل ملف لوحده.
const globals = new Set();
const SKIP = /\.min\.|xlsx|i18n-dict|i18n_extra|supabase\.js|handlers-generated/;
const WIN_RE = /window\.([A-Za-z_$][\w$]*)\s*=/g;
// ⚠️ **من غير مسافة بادئة** عن قصد: التعريفات في أعلى الملف بس.
// لو قبلنا المتغيّرات المتداخلة كمان، أي `const o` جوّه أي دالة في
// أي ملف هتخلّي الفحص يتجاهل `o` في كل حتة — وده بالظبط الاسم اللي
// كان بيرمي في سجل التدقيق. المُرشِّح الواسع بيخفي الباگ اللي إحنا
// موجودين عشانه.
const DECL_RE = /^(?:function|const|let|var|class)\s+([A-Za-z_$][\w$]*)/gm;

function scanDir(rel) {
  const abs = path.join(ROOT, rel);
  if (!fs.existsSync(abs)) return;
  for (const f of fs.readdirSync(abs)) {
    if (!f.endsWith('.js')) continue;
    // ⚠️ لازم نتخطّى نفس الملفات اللي jsconfig متخطّيها. xlsx.min.js
    // لوحده فيه `var o=…` في أعلى الملف — وده كان بيخلّي الفحص
    // يعتبر `o` اسم عام في كل حتة، ويتجاهل بالظبط الباگ اللي
    // اتلقى في سجل التدقيق. الاستثناء مش تجميل.
    if (SKIP.test(f)) continue;
    const p = path.join(abs, f);
    if (!fs.statSync(p).isFile()) continue;
    const src = fs.readFileSync(p, 'utf8');
    for (const m of src.matchAll(WIN_RE)) globals.add(m[1]);
    for (const m of src.matchAll(DECL_RE)) globals.add(m[1]);
  }
}
['static/js', 'static/js/app', 'static/js/inline', 'static/js/pages', 'static'].forEach(scanDir);

// ٣) رشّح: الأسماء غير المعرّفة بس (2304 = مش موجود، 2552/2551 = غلطة كتابة)
// 2304 = الاسم مش موجود · 2552 = مش موجود + اقتراح اسم قريب.
// TS2551 (خاصية مش موجودة) اتشالت عن قصد: بتبلّغ غلط على حاجات زي
// form.reset() لأن tsc شايف العنصر HTMLElement مش HTMLFormElement.
const LINE_RE = /^(.+?)\((\d+),(\d+)\): error TS(2304|2552): (Cannot find name .+)$/;
const hits = [];
for (const line of out.split(NL)) {
  const m = line.match(LINE_RE);
  if (!m) continue;
  const name = (m[5].match(/'([^']+)'/) || [])[1];
  if (name && globals.has(name)) continue;
  hits.push({ file: m[1].trim(), line: Number(m[2]), msg: m[5] });
}

console.log(BOLD + 'فحص الأسماء — الواجهة' + RESET);
if (!hits.length) {
  console.log(GREEN + BOLD + '✓ كل اسم بيتنادى موجود' + RESET);
  process.exit(0);
}
console.log(NL + RED + BOLD + '✗ أسماء بتتنادى وهي مش موجودة (' + hits.length + ')' + RESET);
for (const h of hits) {
  console.log('  ' + RED + h.file + ':' + h.line + RESET + '  ' + h.msg);
  console.log('    ' + DIM + '↳ بيرمي ReferenceError وقت الضغط — الزرار هيسكت' + RESET);
}
process.exit(1);
