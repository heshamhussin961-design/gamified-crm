/* ══════════════════════════════════════════════════════════════════
 *  تحويل المعالجات المتولّدة وقت التشغيل (جوّه template literals)
 * ══════════════════════════════════════════════════════════════════
 *
 *  المعالجات اللي في `static/js/app-admin.js` مختلفة عن اللي في
 *  القالب: بتتكتب جوّه نصوص بتتحقن بـ`innerHTML`، وقيمها بتتغيّر مع
 *  كل صف:
 *      `<div onclick="selectAgent('${e.id}')">`
 *
 *  فمينفعش جدول ثابت زي القالب — القيمة مش معروفة وقت البناء.
 *
 *  ─── الحل: إغلاق (closure) بدل نص ───
 *
 *      `<div ${__on('click', () => selectAgent(e.id))}>`
 *
 *  `__on` (في `handlers.js`) بيسجّل الدالة ويرجّع `data-h-click="d7"`.
 *  الإغلاق ماسك `e` من السياق، فمفيش أي تسلسل للقيمة في نص.
 *
 *  ─── القاعدة الميكانيكية ───
 *
 *  جوّه كود المعالج:
 *      '${EXPR}'  →  (EXPR)      اقتباس حوالين قيمة محقونة
 *      "${EXPR}"  →  (EXPR)
 *      ${EXPR}    →  (EXPR)      قيمة محقونة خام
 *  وبعدين نلف الناتج في دالة.
 *
 *  ⚠️ **ودي مكسب أمني في حد ذاتها**، مش تحويل شكلي: القديم كان
 *  بيحط قيمة العميل جوّه نص جافاسكربت. اسم فيه `'` كان بيكسر الوسم
 *  ويحقن كود — `onclick="del('O'Brien')"`. الإغلاق بيمرّر القيمة
 *  كمرجع، فمفيش نص يتكسر أصلاً.
 *
 *  ─── نوع الدالة ───
 *  • الكود فيه `this`   →  `function () { … }`   (السهمية مالهاش this)
 *  • الكود فيه `event`  →  `function (event) { … }`
 *  • غير كده          →  `() => { … }`
 *
 *  الاستخدام:
 *      node tools/convert_runtime_handlers.js --dry
 *      node tools/convert_runtime_handlers.js
 * ══════════════════════════════════════════════════════════════════ */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const SRC = path.join(ROOT, 'static', 'js', 'app-admin.js');
const dry = process.argv.includes('--dry');

const RENAME = { focus: 'focusin', blur: 'focusout' };
const DELEGATED = new Set(['click', 'change', 'input', 'submit', 'dblclick',
  'mouseover', 'mouseout', 'keydown', 'keyup', 'focusin', 'focusout', 'error']);

/* ⚠️⚠️ الأداة دي **مش جاهزة للاستخدام** — اتجرّبت ووقعت.
 *
 *  شغّلتها على `app-admin.js` فحوّلت ١٩٦ من ٢٠٩ وسابت ١٣، وبعدين
 *  `node --check` وقع. السبب في السطر ده:
 *
 *      onclick="openEditEmployee(${JSON.stringify(m).replace(/"/g,'&quot;')})"
 *
 *  الـregex `\$\{([^}]*)\}` بيقف عند **أول** `}` — واللي هنا جوّه
 *  الـregex literal `/"/g` مش نهاية التعبير. فالناتج طلع مكسور.
 *
 *  ─── الدرس ───
 *  `${…}` متداخلة مايتقراش بـregex. محتاج محلّل جافاسكربت حقيقي
 *  (acorn/esprima) يمشي على الشجرة ويطلّع حدود التعبير بالظبط، أو
 *  تحويل الـ٢٠٩ بالإيد.
 *
 *  الحراسات اللي تحت مسكت ١٣ حالة خطرة — بس فاتها دي. وده كفاية
 *  عشان الأداة مايتوثقش فيها: مسك ٩٥٪ من الحالات الخطرة معناه
 *  إن ٥٪ بتعدّي في صمت، وكل واحدة فيهم زرار واقف عند العميل.
 *
 *  الحالة: التحويل اترجّع، والملف ده متسجّل كتوثيق للمحاولة وحدودها.
 */

// '${x}' → (x)   |   "${x}" → (x)   |   ${x} → (x)
function unwrap(code) {
  return code
    .replace(/'\$\{([^}]*)\}'/g, '($1)')
    .replace(/"\$\{([^}]*)\}"/g, '($1)')
    .replace(/\$\{([^}]*)\}/g, '($1)');
}

const src = fs.readFileSync(SRC, 'utf8');
let converted = 0, skipped = [];

const out = src.replace(/\bon([a-z]+)\s*=\s*"([^"]*)"/g, (full, ev, code) => {
  const target = RENAME[ev] || ev;
  if (!DELEGATED.has(target)) { skipped.push(full.slice(0, 60)); return full; }

  // ${} متداخلة جوّه ${} — التحويل الميكانيكي مش أمين هنا
  if (/\$\{[^}]*\$\{/.test(code)) { skipped.push(full.slice(0, 60)); return full; }
  // اقتباس مفرد جوّه القيمة المحقونة نفسها — محتاج مراجعة بالعين
  if (/\$\{[^}]*'[^}]*\}/.test(code)) { skipped.push(full.slice(0, 60)); return full; }

  const body = unwrap(code).trim();
  const usesThis = /\bthis\b/.test(body);
  const usesEvent = /\bevent\b/.test(body);

  let fn;
  if (usesThis) fn = `function (event) { ${body} }`;
  else if (usesEvent) fn = `(event) => { ${body} }`;
  else fn = `() => { ${body} }`;

  converted++;
  return '${__on(\'' + target + '\', ' + fn + ')}';
});

console.log('اتحوّل: ' + converted);
console.log('اتساب:  ' + skipped.length);
for (const s of skipped.slice(0, 12)) console.log('   ' + s);

if (!dry) {
  fs.writeFileSync(SRC, out, 'utf8');
  console.log('✅ ' + path.relative(ROOT, SRC) + ' اتحدّث');
}
