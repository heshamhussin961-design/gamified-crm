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
const TPL = path.join(ROOT, 'templates', 'admin.html');
const OUT = path.join(ROOT, 'static', 'js', 'handlers-generated.js');
const MAP = path.join(ROOT, 'tools', '.handlers-map.json');

const DELEGATED = new Set(['click', 'change', 'input', 'submit', 'dblclick',
  'mouseover', 'mouseout', 'keydown', 'keyup', 'error',
  'focusin', 'focusout']);
// focus/blur مابيطلعوش لفوق — بيتحوّلوا لنسخة بتطلع
const RENAME = { focus: 'focusin', blur: 'focusout' };

const args = process.argv.slice(2);
const dry = args.includes('--dry');
const verify = args.includes('--verify');

function convert(src) {
  const handlers = [];
  let n = 0;
  // \bon<event>="..."  — بنمسك السمة كاملة عشان نقدر نرجّعها بالظبط
  const out = src.replace(/\bon([a-z]+)\s*=\s*"([^"]*)"/g, (full, ev, code) => {
    const target = RENAME[ev] || ev;
    if (!DELEGATED.has(target)) return full;          // حدث مش مفوّض
    if (/\{\{|\{%/.test(code)) return full;           // Jinja — يفضل
    const id = ++n;
    handlers.push({ id, ev: target, code, orig: full });
    return `data-h-${target}="${id}"`;
  });
  return { out, handlers };
}

const src = fs.readFileSync(TPL, 'utf8');

if (verify) {
  // إعادة تركيب الأصل من (القالب المحوّل + الخريطة) ومقارنته
  const map = JSON.parse(fs.readFileSync(MAP, 'utf8'));
  let cur = fs.readFileSync(TPL, 'utf8');
  for (const h of map.slice().reverse()) {
    const needle = `data-h-${h.ev}="${h.id}"`;
    const at = cur.lastIndexOf(needle);
    if (at < 0) { console.error('مالقيتش ' + needle); process.exit(1); }
    cur = cur.slice(0, at) + h.orig + cur.slice(at + needle.length);
  }
  // روابط الستايل اتحوّلت بالإيد (`onload` مالوش تفويض — `load` على
  // `<link>` مابيطلعش لفوق). بنرجّعها هنا كمان عشان المقارنة تبقى
  // بين "القالب كأن مفيش أي تحويل" وبين إعادة التركيب.
  cur = cur.replace(/ data-swap-style/g,
    ' onload="this.onload=null;this.rel=\'stylesheet\'"');

  const orig = fs.readFileSync(MAP.replace('.json', '.orig'), 'utf8');
  if (cur === orig) {
    console.log('✅ إعادة التركيب مطابقة للأصل حرفيًا — صفر تغيير في الكود');
  } else {
    console.log('❌ فيه اختلاف');
    for (let i = 0; i < Math.max(cur.length, orig.length); i++) {
      if (cur[i] !== orig[i]) {
        console.log('عند ' + i);
        console.log('متوقع: ' + JSON.stringify(orig.slice(i - 60, i + 60)));
        console.log('فعلي : ' + JSON.stringify(cur.slice(i - 60, i + 60)));
        break;
      }
    }
    process.exit(1);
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
