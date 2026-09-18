#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  استخراج ثابت لكل نص عربي في الواجهة — المكمّل لـ i18n_audit.js
 * ══════════════════════════════════════════════════════════════════
 *
 *  الفحص بالمتصفح بيقيس اللي **اتعرض فعلاً**، وده أصدق حكم — بس
 *  عنده حد: المودالز والفورمات بتتبني بالـJS ساعة ما تتفتح. لو
 *  الأداة ماضغطتش الزرار، النص ده عمره ما بيدخل الـDOM، والفحص
 *  بيقول «نضيفة» وهي مش نضيفة.
 *
 *  الأداة دي بتقرا الكود نفسه:
 *    · بتشيل التعليقات — أغلب العربي في المشروع تعليقات، ودي مش واجهة
 *    · بتاخد النصوص جوّه علامات التنصيص والباك-تِك
 *    · بتقسّمها زي ما المتصفح هيقسّمها لعُقد نص: بتفصل عند الوسوم
 *      `<...>` وعند `${...}` — لأن المحرّك بيطابق العقدة كاملة،
 *      فـ«اسم: ${x}» عمرها ما هتبقى مفتاح قاموس
 *    · وبتعدّي كل قطعة على نفس القاموس ونفس القواعد
 *
 *      node tools/i18n_extract.js            # الثغرات بس
 *      node tools/i18n_extract.js --all      # كل حاجة مع المصدر
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const fs = require('fs');
const path = require('path');
const { translate, AR } = require('./i18n_translate');

const ROOT = path.join(__dirname, '..');
const SHOW_ALL = process.argv.includes('--all');
const OUT = path.join(ROOT, 'scripts', 'i18n_static_gaps.json');

// الملفات اللي بتولّد واجهة. مش كل الـstatic — المكتبات الخارجية
// والقواميس نفسها مالهاش لازمة هنا.
const FILES = [
  ...fs.readdirSync(path.join(ROOT, 'static', 'js', 'app'))
    .filter(f => f.endsWith('.js'))
    .map(f => path.join('static', 'js', 'app', f)),
  ...fs.readdirSync(path.join(ROOT, 'static', 'js', 'inline'))
    .filter(f => f.endsWith('.js'))
    .map(f => path.join('static', 'js', 'inline', f)),
  // باقي سكربتات الواجهة (مش القواميس ولا محرّك الترجمة ولا المولّدات)
  ...fs.readdirSync(path.join(ROOT, 'static', 'js'))
    .filter(f => f.endsWith('.js')
      && !f.endsWith('.min.js')          // مكتبات خارجية
      && f !== 'supabase.js'
      && !f.startsWith('i18n')
      && !f.startsWith('handlers-generated'))
    .map(f => path.join('static', 'js', f)),
  ...fs.readdirSync(path.join(ROOT, 'static', 'js', 'pages'))
    // landing-01.js شايل قاموسه ar/en جوّاه ومابيستخدمش i18n.js
    .filter(f => f.endsWith('.js') && f !== 'landing-01.js')
    .map(f => path.join('static', 'js', 'pages', f)),
  // كل القوالب، مش صفحة الأدمن بس
  ...fs.readdirSync(path.join(ROOT, 'templates'))
    .filter(f => f.endsWith('.html') && f !== 'landing.html')  // نفس السبب
    .map(f => path.join('templates', f)),
];

const RESET = '\x1b[0m', RED = '\x1b[31m', GREEN = '\x1b[32m',
      DIM = '\x1b[2m', BOLD = '\x1b[1m';

/* ─── شيل التعليقات ───
 * ماشيين حرف بحرف عشان ماندوسش على // جوّه سترنج أو على
 * سلاش قسمة. البديل (regex) بيقص نصوص واجهة فيها روابط. */
function stripComments(src, isHtml) {
  // ⚠️ مرحلة أولى بالسطر. الماشية بالحرف بتضيع لو قوس تنصيص
  // واحد فتح ومقفلش (أبوستروف جوّه تعليق، أو باك-تِك جوّه شرح
  // زي «بـ`display:none`») — وساعتها التعليق اللي بعده بيعدّي
  // كأنه نص واجهة. أغلب تعليقات المشروع بتبدأ السطر، فالمرحلة
  // دي بتشيلهم قبل ما الماشية تلخبط أصلاً.
  src = src.split('\n')
    .filter(l => !/^\s*(\/\/|\/\*|\*\/|\*(?!\/))/.test(l))
    .join('\n');

  // الستايل والسكربت جوّه القالب مش نص واجهة — تعليقات CSS
  // بالعربي بتتحسب نصوص لو سيبناها
  if (isHtml) {
    src = src.replace(/<style[\s\S]*?<\/style>/gi, ' ')
             .replace(/<script[\s\S]*?<\/script>/gi, ' ')
             .replace(/\{#[\s\S]*?#\}/g, ' ')     // تعليقات Jinja
             .replace(/<!--[\s\S]*?-->/g, ' ');   // تعليقات HTML
    // ⚠️ بالـregex قبل الماشية بالحرف. الماشية بتمسك <!-- بس لو
    // مش جوّه سترنج، وباك-تِك واحد جوّه تعليق بيلخبط حالتها —
    // وساعتها التعليق كله بيعدّي كأنه نص واجهة.
  }

  let out = '', i = 0, n = src.length;
  let q = null;      // نوع علامة التنصيص المفتوحة
  while (i < n) {
    const c = src[i], c2 = src[i + 1];
    if (q) {
      if (c === '\\') { out += c + (c2 || ''); i += 2; continue; }
      if (c === q) q = null;
      out += c; i++; continue;
    }
    if (isHtml && c === '<' && src.startsWith('<!--', i)) {
      const e = src.indexOf('-->', i); i = e < 0 ? n : e + 3;
      out += ' '; continue;
    }
    if (!isHtml) {
      if (c === '/' && c2 === '/') {
        const e = src.indexOf('\n', i); i = e < 0 ? n : e;
        continue;
      }
      if (c === '/' && c2 === '*') {
        const e = src.indexOf('*/', i + 2); i = e < 0 ? n : e + 2;
        out += ' '; continue;
      }
    }
    if (c === '"' || c === "'" || c === '`') q = c;
    out += c; i++;
  }
  return out;
}

/* ─── هات النصوص اللي المستخدم ممكن يشوفها ───
 * في الـJS: جوّه علامات التنصيص. في الـHTML: بين الوسوم + السمات. */
function harvest(src, isHtml) {
  const chunks = [];
  if (isHtml) {
    // النص اللي بين الوسوم
    src.replace(/>([^<]+)</g, (_, t) => { chunks.push(t); return _; });
    // سمات الواجهة
    src.replace(/(?:placeholder|title|aria-label|alt|value)\s*=\s*"([^"]*)"/g,
      (_, t) => { chunks.push(t); return _; });
  } else {
    const re = /(['"`])((?:\\.|(?!\1)[\s\S])*)\1/g;
    let m;
    while ((m = re.exec(src))) chunks.push(m[2]);
  }
  return chunks;
}

/* ─── قسّم زي ما المتصفح هيقسّم ───
 * المحرّك بيطابق **عقدة النص كاملة**. الوسم بيقطع العقدة، و${}
 * بيحط قيمة متغيّرة جوّه العقدة — فالقطعة اللي حواليها هي اللي
 * المفروض تتغطّى (بقاعدة، مش بمدخل قاموس). */
// شظايا كود بتتسرّب لما قوس تنصيص يقفل في مكان غلط. النص اللي
// جوّاه سهم دالة أو نداء DOM مش جملة بيقراها مستخدم.
const CODEY = /=>|\}\)|document\.|getElementById|querySelector|function\s|return\s|===|!==|\bvar\s|\blet\s|\bconst\s|style\s*=\s*"|class\s*=\s*"|https?:\/\/|innerHTML|textContent|toast\(|\.value\s*=|\w+\(['"]|\[\s*['"]|confirm\(|\{#|#\}|^push:|\/\/|;/;

// نصوص واجهة كتير مكتوبة بترميز \uXXXX في الجافاسكربت. من غير فك
// الترميز بنقارن «✅ تم» بالقاموس وهو فيه «✅ تم» — فبتتحسب
// ثغرة وهي مترجمة.
function unescapeJs(s) {
  return s.replace(/\\u([0-9a-fA-F]{4})/g,
    (_, h) => String.fromCharCode(parseInt(h, 16)));
}

function toNodes(chunk) {
  return unescapeJs(chunk)
    .split(/<[^>]*>|\$\{[^}]*\}|\\n|\n/)
    .map(s => s.replace(/\s+/g, ' ').trim())
    // الحرف العربي المفرد = أول حرف من الاسم في الصورة الرمزية، بيانات
    .filter(s => s && s.length > 1 && AR.test(s) && !CODEY.test(s));
}

// تعليقات وشظايا كود فضلت بعد التنظيف، وقطع من نصوص أكبر بتتكوّن
// وقت التشغيل. الأسباب مكتوبة جوّه الملف.
const IGNORE = new Set((() => {
  const p = path.join(ROOT, 'scripts', 'i18n_static_ignore.json');
  return fs.existsSync(p) ? (JSON.parse(fs.readFileSync(p, 'utf8')).ignore || []) : [];
})());

const gaps = new Map();   // نص → Set(ملفات)
let scanned = 0, covered = 0;

for (const rel of FILES) {
  const p = path.join(ROOT, rel);
  if (!fs.existsSync(p)) continue;
  const isHtml = rel.endsWith('.html');
  const src = stripComments(fs.readFileSync(p, 'utf8'), isHtml);
  for (const chunk of harvest(src, isHtml)) {
    if (!AR.test(chunk)) continue;
    for (const node of toNodes(chunk)) {
      scanned++;
      if (IGNORE.has(node)) { covered++; continue; }
      if (!AR.test(translate(node))) { covered++; continue; }
      if (!gaps.has(node)) gaps.set(node, new Set());
      gaps.get(node).add(rel);
    }
  }
}

/* ─── حارس نصوص الرسوم البيانية ───
 * النص جوّه <canvas> بيكسل مرسوم، مش عقدة DOM. المحرّك مابيلمسهوش
 * والفحص بالمتصفح مابيشوفهوش — الطريقة الوحيدة اللي اتكشف بيها كانت
 * البص على لقطة شاشة. عشان ماتتكررش، بندوّر على أي نص عربي بيتحط
 * كـlabel في Chart.js من غير ما يعدّي على __t. */
const chartGaps = [];
for (const rel of FILES) {
  const p = path.join(ROOT, rel);
  if (!fs.existsSync(p) || rel.endsWith('.html')) continue;
  const src = fs.readFileSync(p, 'utf8');
  // ⚠️ لازم نحصرها جوّه `new Chart(`. حقول الفورم بتستخدم نفس
  // المفتاح `label:` وهي عناصر DOM عادية — المحرّك بيترجمها،
  // وحسابها هنا إنذار كاذب.
  // وأضيق من كده: جوّه `datasets:[…]` تحديدًا. نافذة بعد
  // `new Chart(` لوحدها بتبلع كروت KPI اللي بتستخدم نفس المفتاح.
  const starts = [];
  const rc = /datasets\s*:\s*\[/g;
  let mm;
  while ((mm = rc.exec(src))) starts.push(mm.index);
  for (let i = 0; i < starts.length; i++) {
    const from = starts[i];
    const to = Math.min(starts[i + 1] || src.length, from + 2000);
    const block = src.slice(from, to);
    const re = /label\s*:\s*(['"])((?:\\.|(?!\1).)*)\1/g;
    let m;
    while ((m = re.exec(block))) {
      if (!AR.test(m[2])) continue;
      const line = src.slice(0, from + m.index).split('\n').length;
      chartGaps.push(rel + ':' + line + '  label: ' + m[2]);
    }
  }
}

const rows = [...gaps.entries()]
  .map(([text, files]) => ({ text, files: [...files] }))
  .sort((a, b) => a.text.localeCompare(b.text, 'ar'));

fs.writeFileSync(OUT, JSON.stringify(rows, null, 2), 'utf8');

console.log(BOLD + `استخراج ثابت — ${FILES.length} ملف` + RESET);
console.log(DIM + '─'.repeat(74) + RESET);
console.log(`${scanned} عقدة نص · ` + GREEN + `${covered} مغطّاة` + RESET +
  ' · ' + (rows.length ? RED : GREEN) + `${rows.length} ثغرة فريدة` + RESET);
console.log(DIM + '  التفاصيل في ' + path.relative(process.cwd(), OUT) + RESET);

if (chartGaps.length) {
  console.log(RED + BOLD + chartGaps.length +
    ' نص عربي بيتحط كـlabel في رسم بياني من غير __t' + RESET);
  for (const g of chartGaps) console.log('   ' + g);
  console.log(DIM + '  استخدم (window.__t?window.__t(\'…\'):\'…\') — نص الـcanvas' +
    ' مابيوصلهوش محرّك الترجمة' + RESET);
}

if (SHOW_ALL) {
  for (const r of rows) console.log('  ' + r.text.slice(0, 70) + DIM + '  [' + r.files[0] + ']' + RESET);
}
process.exit((rows.length || chartGaps.length) ? 1 : 0);
