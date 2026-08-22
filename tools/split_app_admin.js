#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  تقسيم app-admin.js لملفات — تحويل حتمي، مش شغل إيد
 * ══════════════════════════════════════════════════════════════════
 *
 *  الملف كان ١٠,٦٣٢ سطر. ده مش رقم تجميلي: مراجعة تعديل فيه صعبة،
 *  والمحرّر بيبطّأ، وفحص الأنواع بياخد وقت، وأي `git diff` بيبقى
 *  إبرة في كوم قش. الباگات اللي عدّت من غير ما حد ياخد باله —
 *  زي `utm_campaign` مكتوبة مرتين و`o` في سجل التدقيق — كلها
 *  كانت جوّه الكومة دي.
 *
 *  ─── ليه التقسيم ده آمن ───
 *
 *  الملفات بتتقطّع عند **حدود عناصر أعلى الملف** بالترتيب الأصلي.
 *  يعني لصق الملفات ورا بعضها = الملف الأصلي **بايت ببايت**.
 *  السكربت بيتأكد من ده بنفسه قبل ما يكتب أي حاجة.
 *
 *  الخطر الوحيد في تقسيم زي ده: كود بيتنفّذ وقت التحميل في ملف
 *  بدري بينده دالة معرّفة في ملف بعديه (الرفع hoisting بيشتغل
 *  جوّه الملف الواحد بس). فحصنا ده: **صفر حالة**. والسكربت
 *  بيعيد الفحص في كل تشغيلة ويرفض يقسّم لو ظهرت حالة.
 *
 *  ─── التشغيل ───
 *      node tools/split_app_admin.js --check    # فحص بس، مايكتبش
 *      node tools/split_app_admin.js            # قسّم واكتب
 *
 *  بعده لازم: تحديث وسم الـscript في templates/admin.html
 *  (السكربت بيطبع الوسوم الجاهزة).
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const fs = require('fs');
const path = require('path');
const acorn = require('acorn');

const ROOT = path.resolve(__dirname, '..');
const SRC = path.join(ROOT, 'static', 'js', 'app-admin.js');
const OUT_DIR = path.join(ROOT, 'static', 'js', 'app');
const WEB_DIR = '/static/js/app';
const TARGET_LINES = 1600;          // حجم مستهدف للجزء الواحد
const CHECK_ONLY = process.argv.includes('--check');

const RESET = '\x1b[0m', RED = '\x1b[31m', GREEN = '\x1b[32m', DIM = '\x1b[2m', BOLD = '\x1b[1m';

// ── من فين نقرا المصدر؟ ──
//
// ⚠️ بعد ما التقسيم يتنفّذ، `app-admin.js` بيتشال — فالأداة كانت
// **بتقع** بـENOENT بدل ما تفحص. وأمر بيقع أسوأ من أمر مش موجود:
// بيتحط في `npm run check` وبيفشّل كل حاجة لأسباب مالهاش علاقة.
//
// لو الأصل موجود → التقسيم لسه مااتعملش، نشتغل عليه.
// لو مش موجود → نعيد تركيبه من الأجزاء (بترتيبها، من غير الترويسات)
// ونعيد نفس فحوصات السلامة عليه. ده بيحرس الثابت الحقيقي: إن
// الأجزاء **لسه** بتلزق لكود سليم، ومفيش دالة اتنقلت لجزء بيتحمّل
// بعد كود بينديها وقت التحميل.
let src;
let REBUILT = false;
if (fs.existsSync(SRC)) {
  src = fs.readFileSync(SRC, 'utf8');
} else if (fs.existsSync(OUT_DIR)) {
  const parts = fs.readdirSync(OUT_DIR).filter(n => n.endsWith('.js')).sort();
  if (!parts.length) {
    console.error(RED + 'لا الأصل موجود ولا فيه أجزاء في ' + path.relative(ROOT, OUT_DIR) + RESET);
    process.exit(2);
  }
  src = parts.map((n) => {
    const t = fs.readFileSync(path.join(OUT_DIR, n), 'utf8');
    const end = t.indexOf('*/');          // شيل ترويسة الجزء
    return end < 0 ? t : t.slice(end + 3);
  }).join('');
  REBUILT = true;
  console.log(DIM + 'الأصل مش موجود — اتعاد تركيبه من ' + parts.length +
    ' جزء (' + src.length + ' بايت)' + RESET);
} else {
  console.error(RED + 'مالقيتش لا ' + path.relative(ROOT, SRC) + ' ولا مجلد الأجزاء' + RESET);
  process.exit(2);
}

let ast;
try {
  ast = acorn.parse(src, { ecmaVersion: 2022 });
} catch (e) {
  console.error(RED + BOLD + '✗ الأجزاء ملزوقة مابتتفسّرش: ' + e.message + RESET);
  console.error(DIM + '  يعني حد قسم دالة في نص جزئين، أو غيّر الترتيب.' + RESET);
  process.exit(1);
}
const lineAt = (pos) => src.slice(0, pos).split('\n').length;

// ── ١) فحص السلامة: نداء وقت التحميل لدالة معرّفة بعدين ──
const declIndex = new Map();
ast.body.forEach((n, i) => { if (n.type === 'FunctionDeclaration' && n.id) declIndex.set(n.id.name, i); });

const unsafe = [];
ast.body.forEach((n, i) => {
  if (n.type !== 'ExpressionStatement' && n.type !== 'VariableDeclaration') return;
  (function visit(node) {
    if (!node || typeof node.type !== 'string') return;
    // أي جسم دالة/كولباك بيتنفّذ **بعد** التحميل — مش خطر
    if (/Function(Expression|Declaration)|ArrowFunctionExpression/.test(node.type)) return;
    if (node.type === 'CallExpression' && node.callee.type === 'Identifier') {
      const nm = node.callee.name;
      if (declIndex.has(nm) && declIndex.get(nm) > i) {
        unsafe.push({ name: nm, line: lineAt(node.start) });
      }
    }
    for (const k in node) {
      const v = node[k];
      if (Array.isArray(v)) v.forEach(c => c && typeof c.type === 'string' && visit(c));
      else if (v && typeof v.type === 'string') visit(v);
    }
  })(n);
});

if (unsafe.length) {
  console.error(RED + BOLD + '✗ التقسيم مش آمن دلوقتي' + RESET);
  console.error('  فيه كود بيتنفّذ وقت التحميل وبينده دوال معرّفة بعديه:');
  unsafe.slice(0, 10).forEach(u => console.error('    سطر ' + u.line + ': ' + u.name + '()'));
  console.error(DIM + '  الرفع بيشتغل جوّه الملف الواحد بس — لو اتقسموا، ده هيرمي وقت التحميل.' + RESET);
  process.exit(1);
}
console.log(GREEN + '✓ فحص السلامة: صفر نداء وقت تحميل لدالة معرّفة بعدين' + RESET);

// ── ٢) نقط القطع: عند حدود العناصر، ويفضّل عند فواصل الأقسام ──
const BANNER = /^\/\/ ={10,}\s*$/m;
const isBanner = (i) => {
  const stmt = ast.body[i];
  const before = src.slice(i === 0 ? 0 : ast.body[i - 1].end, stmt.start);
  return BANNER.test(before);
};

const cuts = [];                    // فهارس العناصر اللي بيبدأ عندها جزء جديد
let startLine = 1;
for (let i = 1; i < ast.body.length; i++) {
  const ln = lineAt(ast.body[i].start);
  if (ln - startLine >= TARGET_LINES && isBanner(i)) { cuts.push(i); startLine = ln; }
}

// ── ٣) بناء الأجزاء ──
const parts = [];
let from = 0;
for (const c of cuts.concat([ast.body.length])) {
  const startPos = from === 0 ? 0 : ast.body[from].start;
  const endPos = c === ast.body.length ? src.length : ast.body[c].start;
  parts.push({ from, to: c, text: src.slice(startPos, endPos) });
  from = c;
}

// اسم كل جزء من أول عنوان قسم جوّاه
const slug = (i, text) => {
  const m = text.match(/^\/\/ ([A-Z][A-Za-z0-9 &\/+-]{2,40})\s*$/m);
  const name = m ? m[1].trim().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') : 'section';
  return String(i + 1).padStart(2, '0') + '-' + name;
};

const files = parts.map((p, i) => ({
  name: slug(i, p.text) + '.js',
  text: p.text,
  lines: p.text.split('\n').length,
}));

// ── ٤) الإثبات: اللصق = الأصل بايت ببايت ──
const joined = files.map(f => f.text).join('');
if (joined !== src) {
  console.error(RED + BOLD + '✗ اللصق مش مطابق للأصل — التقسيم اتلغى' + RESET);
  console.error('  الأصل ' + src.length + ' بايت · اللصق ' + joined.length + ' بايت');
  process.exit(1);
}
console.log(GREEN + '✓ لصق الأجزاء = الملف الأصلي بايت ببايت (' + src.length + ' بايت)' + RESET);

console.log(BOLD + '\nالأجزاء (' + files.length + '):' + RESET);
files.forEach(f => console.log('  ' + String(f.lines).padStart(5) + ' سطر  ' + f.name));

if (CHECK_ONLY) { console.log(DIM + '\n--check: مااتكتبش أي حاجة' + RESET); process.exit(0); }

if (REBUILT) {
  console.log(GREEN + BOLD + '\n✓ الأجزاء سليمة — مفيش إعادة تقسيم (الأصل اتشال خلاص)' + RESET);
  process.exit(0);
}

// ── ٥) الكتابة ──
fs.mkdirSync(OUT_DIR, { recursive: true });
const HEADER = (n, i, total) => `/* ══════════════════════════════════════════════════════════════
 *  app-admin — جزء ${i + 1} من ${total}
 * ══════════════════════════════════════════════════════════════
 *  ⚠️ الترتيب **مهم**: الأجزاء دي كانت ملف واحد (١٠,٦٣٢ سطر)
 *  واتقسمت عند حدود عناصر أعلى الملف بالترتيب الأصلي. لصقهم
 *  ورا بعض بيرجّع الملف الأصلي بايت ببايت.
 *
 *  · متحرّكش جزء عن مكانه في admin.html.
 *  · متنقلش دالة من جزء لجزء من غير ما تتأكد إن مفيش كود
 *    بيتنفّذ وقت التحميل بينديها من جزء أبكر.
 *  · التقسيم اتعمل بـ tools/split_app_admin.js — شغّله بـ
 *    --check لو غيّرت حاجة في الترتيب.
 * ══════════════════════════════════════════════════════════════ */
`;
files.forEach((f, i) => {
  fs.writeFileSync(path.join(OUT_DIR, f.name), HEADER(f.name, i, files.length) + f.text);
});
console.log(GREEN + BOLD + '\n✓ اتكتبوا في ' + path.relative(ROOT, OUT_DIR) + RESET);

console.log(BOLD + '\nحُط دول في admin.html مكان وسم app-admin.js:' + RESET);
files.forEach(f => console.log(`<script src="{{ asset('${WEB_DIR}/${f.name}') }}"></script>`));
