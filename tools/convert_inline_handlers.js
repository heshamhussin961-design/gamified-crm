/* ══════════════════════════════════════════════════════════════════
 *  تحويل معالجات `onclick="..."` لتفويض أحداث
 * ══════════════════════════════════════════════════════════════════
 *
 *  بيشتغل على `templates/admin.html` **بس** — الماركب الثابت.
 *  المعالجات اللي جوّه `static/js/app-admin.js` بتتولّد وقت التشغيل
 *  بقيم متغيّرة (`${lead.id}`)، وليها مسار تاني خالص (`window.__on`).
 *
 *  ─── القاعدة اللي السكربت ماشي عليها ───
 *
 *  الكود جوّه المعالج **مابيتغيّرش ولا حرف**. بيتلف في دالة زي ما هو:
 *      onclick="saveLead(3)"   →   H[17] = function (event) { saveLead(3) }
 *  السكربت مابيحاولش يفهم الكود ولا يعيد كتابته — ده اللي بيخلّي
 *  التحويل قابل للإثبات: نقدر نعيد تركيب الأصل ونقارن.
 *
 *  ─── إيه اللي بيتساب زي ما هو ───
 *  • معالجات فيها `{{ }}` أو `{% %}` (Jinja) — القيمة بتتحسب في
 *    السيرفر، ونقلها لملف ثابت بيكسرها.
 *  • أي حدث مش في قايمة `handlers.js` — التفويض مش هيلقطه.
 *
 *  الاستخدام:
 *      node tools/convert_inline_handlers.js --dry     # عدّ بس
 *      node tools/convert_inline_handlers.js           # نفّذ
 *      node tools/convert_inline_handlers.js --verify  # أثبت التطابق
 * ══════════════════════════════════════════════════════════════════ */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');

// الأداة كانت مربوطة بـadmin.html وبس. الصفحات التانية (map · world
// · landing · offer · skills) فيها ٥٧ معالج inline وقاعدة تحتها CSP
// متساهل — يعني نفس عيلة الزرار الميت عايشة هناك من غير أي حارس.
// دلوقتي بتاخد اسم الصفحة:  node tools/convert_inline_handlers.js map
const PAGE = (process.argv.slice(2).find(a2 => !a2.startsWith('--')) || 'admin')
  .replace(/\.html$/, '');
const SUFFIX = PAGE === 'admin' ? '' : '-' + PAGE;

const TPL = path.join(ROOT, 'templates', PAGE + '.html');
const OUT = path.join(ROOT, 'static', 'js', 'handlers-generated' + SUFFIX + '.js');
const MAP = path.join(ROOT, 'tools', '.handlers-map' + SUFFIX + '.json');

if (!fs.existsSync(TPL)) {
  console.error('مفيش قالب اسمه ' + path.relative(ROOT, TPL));
  process.exit(2);
}

const DELEGATED = new Set(['click', 'change', 'input', 'submit', 'dblclick',
  'mouseover', 'mouseout', 'keydown', 'keyup', 'error',
  'focusin', 'focusout']);
// focus/blur مابيطلعوش لفوق — بيتحوّلوا لنسخة بتطلع
const RENAME = { focus: 'focusin', blur: 'focusout' };

const args = process.argv.slice(2);
const dry = args.includes('--dry');
const verify = args.includes('--verify');

// مدى كل بلوك <script> في الصفحة.
//
// ⚠️ من غير ده الأداة بتحوّل معالجات **جوّه الجافاسكربت** كأنها
// ماركب ثابت. اتمسكت على offer.html:
//
//     h += `<button onclick="respond('${it.id}','interested',this)">`
//
// السطر ده جوّه template literal — الكود بيتنفّذ بقيمة `it` من
// الحلقة. لو اتحوّل لـ`data-h-click="2"` والدالة اتحطّت في ملف
// تاني، `it` مش هتبقى موجودة هناك = ReferenceError، والزرار يسكت.
// الماركب اللي بيتولّد وقت التشغيل ليه مسار تاني خالص (`__on`).
function scriptRanges(src) {
  const ranges = [];
  const re = /<script\b[^>]*>/gi;
  let m;
  while ((m = re.exec(src))) {
    const close = src.indexOf('</script', m.index + m[0].length);
    ranges.push([m.index, close < 0 ? src.length : close]);
    if (close >= 0) re.lastIndex = close;
  }
  // تعليقات HTML كمان: admin.html فيها تعليق بيشرح الفكرة ومكتوب
  // فيه onclick="..." كمثال. الأداة كانت هتحوّله وتعدّه معالج
  // وهمي — إنذار كاذب في كل تشغيلة.
  let i = 0;
  for (;;) {
    const open = src.indexOf('<!--', i);
    if (open < 0) break;
    const close = src.indexOf('-->', open + 4);
    ranges.push([open, close < 0 ? src.length : close]);
    if (close < 0) break;
    i = close + 3;
  }
  return ranges;
}

function convert(src) {
  const handlers = [];
  const skip = scriptRanges(src);
  const inScript = (i) => skip.some(([a2, b2]) => i >= a2 && i < b2);
  let n = 0;
  let skipped = 0;
  // \bon<event>="..."  — بنمسك السمة كاملة عشان نقدر نرجّعها بالظبط
  const out = src.replace(/\bon([a-z]+)\s*=\s*"([^"]*)"/g, (full, ev, code, offset) => {
    const target = RENAME[ev] || ev;
    if (!DELEGATED.has(target)) return full;          // حدث مش مفوّض
    if (/\{\{|\{%/.test(code)) return full;           // Jinja — يفضل
    if (inScript(offset)) { skipped++; return full; } // جوّه <script> — مش ماركب ثابت
    const id = ++n;
    handlers.push({ id, ev: target, code, orig: full });
    return `data-h-${target}="${id}"`;
  });
  if (skipped) {
    console.log('ℹ️ ' + skipped + ' معالج جوّه <script> أو تعليق اتساب زي ما هو — ماركب بيتولّد وقت التشغيل، مساره __on');
  }
  return { out, handlers };
}

const src = fs.readFileSync(TPL, 'utf8');

if (verify) {
  // ⚠️ الفحص ده كان بيقارن **القالب كله** بلقطة مجمّدة اتاخدت وقت
  // التحويل (.handlers-map.orig). يعني أول ما حد يعدّل أي حاجة في
  // admin.html — إضافة زرار، تغيير ستايل — الفحص يبقى أحمر **للأبد**
  // وملوش علاقة بالمعالجات أصلاً. وده اللي حصل فعلاً: كان بيبلّغ
  // فرق في بلوك <style id="alsaeb-theme-full">.
  //
  // فحص بيفشل على تعديل مشروع = ضوضاء، والضوضاء بتتجاهل. دلوقتي
  // بيتأكد من الثابت اللي بيهم فعلاً، وبيفضل صح مع أي تعديل:
  //   ١. كل معالج في الخريطة لسه له سمة في القالب.
  //   ٢. كل معالج له دالة في handlers-generated.js.
  //   ٣. الكود المخزّن = الكود المولّد بالحرف (مفيش إعادة كتابة).
  //
  // المقارنة باللقطة الأصلية موجودة تحت --verify-original للإثبات
  // التاريخي وقت التحويل نفسه.
  const map = JSON.parse(fs.readFileSync(MAP, 'utf8'));
  const tpl = fs.readFileSync(TPL, 'utf8');
  const gen = fs.readFileSync(OUT, 'utf8');

  const missingAttr = [], missingFn = [], mismatched = [];
  for (const h of map) {
    if (tpl.indexOf('data-h-' + h.ev + '="' + h.id + '"') < 0) { missingAttr.push(h); continue; }
    // شكل السطر المولّد:  `  17: function (event) { ...code... },`
    const re = new RegExp('^\\s*' + h.id + ':\\s*function\\s*\\(event\\)\\s*\\{([\\s\\S]*?)\\},?\\s*$', 'm');
    const m = gen.match(re);
    if (!m) { missingFn.push(h); continue; }
    if (m[1].trim() !== h.code.trim()) mismatched.push(h);
  }

  if (!(missingAttr.length + missingFn.length + mismatched.length)) {
    console.log('✅ [' + PAGE + '] ' + map.length + ' معالج — كلهم في القالب، ولهم دوال، والكود مطابق للأصل حرفيًا');
    process.exit(0);
  }
  if (missingAttr.length) {
    console.log('❌ ' + missingAttr.length + ' معالج في الخريطة وسمته مش في القالب:');
    missingAttr.slice(0, 8).forEach(h => console.log('   data-h-' + h.ev + '="' + h.id + '"  ← ' + h.code.slice(0, 60)));
    console.log('   (اتشال من القالب؟ شغّل التحويل من غير --verify عشان تتولّد خريطة جديدة)');
  }
  if (missingFn.length) {
    console.log('❌ ' + missingFn.length + ' معالج مالوش دالة في handlers-generated.js — الزرار ميت:');
    missingFn.slice(0, 8).forEach(h => console.log('   id=' + h.id + '  ' + h.code.slice(0, 60)));
  }
  if (mismatched.length) {
    console.log('❌ ' + mismatched.length + ' معالج كوده اتغيّر عن الأصل المحفوظ:');
    mismatched.slice(0, 8).forEach(h => console.log('   id=' + h.id + '  ' + h.code.slice(0, 60)));
  }
  process.exit(1);
}

if (process.argv.includes('--verify-original')) {
  // إثبات لحظة التحويل: إعادة تركيب القالب من (المحوّل + الخريطة)
  // ومقارنته باللقطة. بيتأثر بأي تعديل مشروع بعد التحويل — فمش
  // فحص مستمر.
  const map = JSON.parse(fs.readFileSync(MAP, 'utf8'));
  let cur = fs.readFileSync(TPL, 'utf8');
  for (const h of map.slice().reverse()) {
    const needle = 'data-h-' + h.ev + '="' + h.id + '"';
    const at = cur.lastIndexOf(needle);
    if (at < 0) { console.error('مالقيتش ' + needle); process.exit(1); }
    cur = cur.slice(0, at) + h.orig + cur.slice(at + needle.length);
  }
  cur = cur.replace(/ data-swap-style/g,
    ' onload="this.onload=null;this.rel=\'stylesheet\'"');
  const orig = fs.readFileSync(MAP.replace('.json', '.orig'), 'utf8');
  if (cur === orig) {
    console.log('✅ إعادة التركيب مطابقة للقطة الأصلية حرفيًا');
    process.exit(0);
  }
  console.log('⚠️ القالب اتعدّل بعد التحويل — ده طبيعي. الفحص المستمر هو --verify.');
  for (let i = 0; i < Math.max(cur.length, orig.length); i++) {
    if (cur[i] !== orig[i]) {
      console.log('أول اختلاف عند ' + i);
      console.log('اللقطة: ' + JSON.stringify(orig.slice(i - 60, i + 60)));
      console.log('الحالي: ' + JSON.stringify(cur.slice(i - 60, i + 60)));
      break;
    }
  }
  process.exit(0);
}

const { out, handlers } = convert(src);

const byEvent = {};
for (const h of handlers) byEvent[h.ev] = (byEvent[h.ev] || 0) + 1;
console.log('معالجات هتتحوّل: ' + handlers.length);
for (const [k, v] of Object.entries(byEvent).sort((a, b) => b[1] - a[1])) {
  console.log('   ' + String(v).padStart(4) + '  on' + k);
}
const skipped = [...src.matchAll(/\bon([a-z]+)\s*=\s*"([^"]*)"/g)].length - handlers.length;
console.log('اتساب زي ما هو: ' + skipped + '  (Jinja أو حدث مش مفوّض)');

if (dry) process.exit(0);

const body = handlers.map(h =>
  `  ${h.id}: function (event) { ${h.code} },`).join('\n');

const generated =
`/* ══════════════════════════════════════════════════════════════════
 *  ⚠️ مولّد آليًا — متعدّلش الملف ده بإيدك.
 *  المصدر: templates/admin.html
 *  الأداة:  node tools/convert_inline_handlers.js
 * ══════════════════════════════════════════════════════════════════
 *
 *  كل دالة هنا هي **نفس الكود** اللي كان مكتوب في \`onclick="..."\`
 *  بالحرف، ملفوف في دالة وبس. مفيش أي إعادة كتابة — عشان نقدر نعيد
 *  تركيب القالب الأصلي ونقارنه (\`--verify\`).
 *
 *  \`this\` جوّه الدوال دي = العنصر، لأن \`handlers.js\` بينادي
 *  بـ\`.call(el, event)\`.
 * ══════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';
  var H = (window.__H = window.__H || Object.create(null));
  var G = {
${body}
  };
  for (var k in G) H[k] = G[k];
})();
`;

fs.writeFileSync(OUT, generated, 'utf8');
fs.writeFileSync(MAP.replace('.json', '.orig'), src, 'utf8');
fs.writeFileSync(MAP, JSON.stringify(handlers, null, 1), 'utf8');
fs.writeFileSync(TPL, out, 'utf8');

console.log('✅ اتكتب: ' + path.relative(ROOT, OUT));
console.log('   القالب اتحدّث، والخريطة في ' + path.relative(ROOT, MAP));
