/* ══════════════════════════════════════════════════════════════════
 *  تحويل المعالجات المتولّدة وقت التشغيل — **بدون `${}` بس**
 * ══════════════════════════════════════════════════════════════════
 *
 *  المعالجات اللي في `static/js/app-admin.js` بتتكتب جوّه template
 *  literals بتتحقن بـ`innerHTML`:
 *      `<div onclick="selectAgent('${e.id}')">`
 *
 *  ─── محاولة أولى وقعت ───
 *
 *  أول نسخة من الأداة دي حاولت تحوّل **كل** المعالجات، وفكّت الـ`${}`
 *  بـregex: `'${x}'` → `(x)`. حوّلت ١٩٦ من ٢٠٩ وبعدين `node --check`
 *  وقع على:
 *      onclick="openEditEmployee(${JSON.stringify(m).replace(/"/g,'&quot;')})"
 *  لأن `\$\{([^}]*)\}` بيقف عند أول `}` — واللي هنا جوّه regex
 *  literal مش نهاية التعبير. `${…}` متداخلة مايتقراش بـregex، نقطة.
 *
 *  ─── محاولة تانية وقعت كمان ───
 *
 *  ضيّقت النطاق للمعالجات اللي مافيهاش `${}` خالص (٩٧ من ٢٠٩) —
 *  حالتهم مطابقة لمعالجات القالب اللي اتحوّلت بنجاح. وقعت برضه:
 *
 *      modal.innerHTML = '<button onclick="this.closest(\'.fixed\').remove()">…'
 *
 *  الماركب ده جوّه نص **بعلامة اقتباس عادية** مش backtick. و`${…}`
 *  مالهاش أي معنى جوّه `'...'` — بتتكتب كنص حرفي، والاقتباسات
 *  المهرّبة بتكسر السطر.
 *
 *  يعني الأداة محتاجة تعرف **نوع النص المحيط** بكل معالج — وده
 *  تمييز مايتعملش بـregex كمان (نصوص متداخلة، هروب، تعليقات).
 *
 *  ─── الخلاصة بعد محاولتين ───
 *
 *  الملف ده محتاج **محلّل جافاسكربت حقيقي** (acorn — مش متنصّب في
 *  المشروع) يمشي على الشجرة ويعرف: ده TemplateLiteral ولا String،
 *  وفين حدود كل `${}`. أو تحويل بالإيد على دفعات مع فتح كل شاشة
 *  في المتصفح.
 *
 *  الاتنين اترجّعوا بالكامل. الملف ده متسجّل عشان الحدود تبقى
 *  مكتوبة — مش عشان يتشغّل.
 *
 *  ─── النطاق (لو اتكمّلت يوم) ───
 *
 *  الأداة بقت تحوّل **بس** المعالجات اللي كودها مافيهوش `${` خالص.
 *  دول ٩٧ من ٢٠٩، وحالتهم مطابقة تمامًا لمعالجات القالب: نص ثابت
 *  بيتلف في دالة من غير أي إعادة كتابة. صفر تفسير = صفر مفاجآت.
 *
 *  الباقي (١١٢ فيهم `${}`) محتاجين محلّل جافاسكربت حقيقي أو تحويل
 *  بالإيد. الأداة بترفضهم صراحةً بدل ما تحاول وتغلط.
 *
 *  ─── ليه `__on` مش جدول ثابت ───
 *  المعالجات دي بتتولّد لكل صف بقيم مختلفة، فمفيش id ثابت وقت
 *  البناء. `__on` (في `handlers.js`) بيسجّل الدالة وقت التشغيل
 *  ويرجّع `data-h-click="d7"`.
 *
 *  ─── نوع الدالة ───
 *  • فيه `this`   →  `function (event) { … }`   (السهمية مالهاش this)
 *  • فيه `event`  →  `(event) => { … }`
 *  • غير كده     →  `() => { … }`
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

const src = fs.readFileSync(SRC, 'utf8');
let converted = 0;
const deferred = [];

const out = src.replace(/\bon([a-z]+)\s*=\s*"([^"]*)"/g, (full, ev, code) => {
  const target = RENAME[ev] || ev;
  if (!DELEGATED.has(target)) { deferred.push(['حدث مش مفوّض', full]); return full; }

  // ⚠️ الحارس الوحيد اللي بيهم: أي `${` = الأداة مابتلمسوش.
  if (code.includes('${')) { deferred.push(['فيه ${}', full]); return full; }

  // الكود بيتنقل بالحرف — زي تحويل القالب بالظبط
  const body = code.trim();
  const fn = /\bthis\b/.test(body) ? `function (event) { ${body} }`
    : /\bevent\b/.test(body) ? `(event) => { ${body} }`
    : `() => { ${body} }`;

  converted++;
  return '${__on(\'' + target + '\', ' + fn + ')}';
});

const byReason = {};
for (const [r] of deferred) byReason[r] = (byReason[r] || 0) + 1;

console.log('اتحوّل: ' + converted);
console.log('اتأجّل: ' + deferred.length);
for (const [r, n] of Object.entries(byReason)) console.log('   ' + String(n).padStart(4) + '  ' + r);

if (!dry) {
  fs.writeFileSync(SRC, out, 'utf8');
  console.log('✅ ' + path.relative(ROOT, SRC) + ' اتحدّث');
  console.log('   شغّل: node --check ' + path.relative(ROOT, SRC));
}
