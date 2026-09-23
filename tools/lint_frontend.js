#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  لينت الواجهة — بيمنع عيلة «الزرار الميت» إنها تتكتب من الأساس
 * ══════════════════════════════════════════════════════════════════
 *
 *  ليه موجود: كل باگ وصل من الفريق في أغسطس ٢٠٢٦ كان زرار ساكت —
 *  بيتداس ومايحصلش حاجة، من غير أي خطأ في الكونسول ولا في اللوج.
 *  السبب إن الـCSP شال `onclick=` وحطّ مكانه ربط بالرقم:
 *
 *      <button data-h-click="d1479">   +   window.__H["d1479"] = fn
 *
 *  الربط ده لو قطع مايرميش استثناء. فحص الدخان (tests_e2e/smoke.js)
 *  بيمسكه **بعد** ما يتكتب؛ الملف ده بيمسكه **وهو بيتكتب** — تحليل
 *  نصّي وشجرة، من غير متصفح، في أقل من ثانية.
 *
 *  ─── الفحوصات ───
 *   ١. سمة `on…=` جوّه ماركب بيتولّد من الجافاسكربت  → خطأ
 *      (الـCSP بيمنعها ⇒ زرار ميت مضمون. البديل: `__on()`)
 *   ٢. `setAttribute('onclick', …)` على عنصر            → خطأ
 *      (نفس الحكاية. البديل: `__bind(el, 'click', fn)`)
 *   ٣. مفتاح متكرر في نفس الـobject literal              → خطأ
 *      (التاني بيدهس الأول في صمت — لقينا واحدة فعلاً في
 *       جسم إنشاء الليد: `utm_campaign` مكتوبة مرتين)
 *   ٤. `MutationObserver` على `document.body` من غير فصل  → تحذير
 *      (تعديلنا بيصحّي المراقب ⇒ سلسلة ⇒ الصفحة بتتجمّد)
 *
 *  التشغيل:  npm run lint:frontend      (جزء من npm run verify)
 *  بيرجّع خروج ١ لو فيه خطأ — ينفع في CI وقبل النشر.
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const fs = require('fs');
const path = require('path');
const acorn = require('acorn');
const walk = require('acorn-walk');

const ROOT = path.resolve(__dirname, '..');
const RESET = '\x1b[0m', RED = '\x1b[31m', YEL = '\x1b[33m', GREEN = '\x1b[32m', DIM = '\x1b[2m', BOLD = '\x1b[1m';

// الملفات اللي بتتحمّل على الواجهة. مكتبات الطرف التالت بره.
const DIRS = ['static/js', 'static/js/app', 'static/js/inline', 'static/js/pages', 'static'];
const SKIP = /\.min\.|xlsx|i18n-dict|i18n_extra|handlers-generated/;

function targets() {
  const out = [];
  for (const d of DIRS) {
    const abs = path.join(ROOT, d);
    if (!fs.existsSync(abs)) continue;
    for (const f of fs.readdirSync(abs)) {
      if (!f.endsWith('.js') || SKIP.test(f)) continue;
      const p = path.join(d, f).split(path.sep).join('/');
      if (!fs.statSync(path.join(ROOT, p)).isFile()) continue;
      out.push(p);
    }
  }
  return out;
}

// السمات اللي المتصفح بيعتبرها سكربت inline
const ON_ATTR = /\bon(click|change|input|submit|keydown|keyup|focus|blur|mouseover|mouseout|dblclick|load|error)\s*=/i;

// خانات بتيجي من المستخدم/القاعدة — دي اللي التهريب مهم فيها
const USER_FIELD = /\b(name|full_name|title|notes?|note_text|message|body|text|description|email|phone|address|company|reason|comment|label|client_name|party_name|property_title|customer|subject)\b/i;

const errors = [];
const warns = [];
const push = (list, file, line, msg, hint) => list.push({ file, line, msg, hint });

for (const rel of targets()) {
  const src = fs.readFileSync(path.join(ROOT, rel), 'utf8');
  const lineOf = (pos) => src.slice(0, pos).split('\n').length;

  // ⚠️ لازم نجرّب `module` كمان مش `script` بس.
  //
  // الملف اللي فيه `import`/`export` كان بيفشل التفسير، واللينت
  // يعتبره **خطأ يوقف النشر** — يعني ملف ES module صحيح تمامًا
  // كان بيقفل الدفع، وفي نفس الوقت **مابيتفحصش** ولا فحص واحد من
  // فحوص الحراسة. أسوأ الاتنين: بيمنع الشغل وبيسيب ثغرة.
  //
  // الترتيب مهم: `script` الأول عشان هو الأغلب، و`module` بعده.
  let ast;
  let parseErr = null;
  for (const sourceType of ['script', 'module']) {
    try {
      ast = acorn.parse(src, { ecmaVersion: 2022, sourceType, allowHashBang: true, locations: false });
      parseErr = null;
      break;
    } catch (e) {
      parseErr = parseErr || e;   // نبلّغ عن غلط `script` لأنه الأوضح
    }
  }
  if (!ast) {
    push(errors, rel, parseErr && parseErr.loc ? parseErr.loc.line : 0,
         'الملف مش بيتفسّر: ' + (parseErr && parseErr.message), '');
    continue;
  }

  walk.simple(ast, {
    // ١ + الجزء النصّي: أي سترنج أو template فيه سمة on…=
    Literal(node) {
      if (typeof node.value !== 'string' || !ON_ATTR.test(node.value)) return;
      if (!/[<]\w/.test(node.value) && !/^\s*on\w+\s*=/.test(node.value)) return;  // لازم يبقى ماركب
      push(errors, rel, lineOf(node.start),
        'سمة معالج inline جوّه ماركب: ' + node.value.match(ON_ATTR)[0],
        "الـCSP بيمنعها ⇒ زرار ميت. استخدم: ' + __on('click', fn) + '");
    },
    TemplateLiteral(node) {
      for (const q of node.quasis) {
        const raw = q.value.raw;
        if (!ON_ATTR.test(raw)) continue;
        push(errors, rel, lineOf(q.start),
          'سمة معالج inline جوّه template: ' + raw.match(ON_ATTR)[0],
          'الـCSP بيمنعها ⇒ زرار ميت. استخدم: ${__on(\'click\', () => …)}');
      }
    },
    // ٢ — setAttribute('on…')
    CallExpression(node) {
      const c = node.callee;
      if (c.type === 'MemberExpression' && c.property && c.property.name === 'setAttribute') {
        const a0 = node.arguments[0];
        if (a0 && a0.type === 'Literal' && typeof a0.value === 'string' && /^on\w+$/i.test(a0.value)) {
          push(errors, rel, lineOf(node.start),
            "setAttribute('" + a0.value + "', …) على عنصر",
            "الـCSP بيمنعها ⇒ الضغطة مابتشتغلش. استخدم: __bind(el, '" +
            a0.value.replace(/^on/i, '') + "', fn)");
        }
      }
      // ٤ — مراقب على الصفحة كلها
      if (c.type === 'MemberExpression' && c.property && c.property.name === 'observe') {
        const arg = node.arguments[0];
        const isBody = arg && ((arg.type === 'MemberExpression' && /^(body|documentElement)$/.test(arg.property && arg.property.name)) );
        const deep = node.arguments[1] && node.arguments[1].type === 'ObjectExpression' &&
          node.arguments[1].properties.some(p => p.key && p.key.name === 'subtree' && p.value && p.value.value === true);
        if (isBody && deep) {
          // الأنماط الآمنة: فصل المراقبة وقت التعديل، أو تجميع التعديلات
                    // في إطار/تيك واحد، أو راية «أنا اللي بعدّل». من غير واحدة
                    // منهم، تعديل المراقب بيصحّيه تاني = سلسلة = تجميد.
                    const near = src.slice(Math.max(0, node.start - 1600), node.start + 400);
          const guarded = /disconnect\s*\(/.test(near)
                      || /requestAnimationFrame/.test(near)
                      || /setTimeout/.test(near)
                      || /[Aa]pplying/.test(near);
                    if (!guarded) {
            push(warns, rel, lineOf(node.start),
              'مراقب على الصفحة كلها (body + subtree) من غير disconnect قريب',
              'لازم يفصل وهو بيعدّل وإلا بيصحّي نفسه ⇒ سلسلة ⇒ تجميد');
          }
        }
      }
    },
    // ٥ — بناء HTML بجمع نصوص من غير تهريب
    //
    // ⚠️ من عطل حقيقي: exports-pro.js كان بيعمل
    //     '<td>' + String(c) + '</td>'
    // على قيم جاية من القاعدة. وفي القاعدة ليد اسمه
    // <img src=x onerror="..."> — فزرار «PDF» كان بينفّذ الحقنة.
    //
    // القاعدة: أي نص فيه وسم HTML مفتوح وبيتجمع مع متغيّر لازم
    // المتغيّر يعدّي على esc/escape/encodeURI. القاعدة متحفّظة —
    // بتبص على الجمع المباشر بس عشان ماتغرقش في إنذارات كاذبة.
    BinaryExpression(node) {
      if (node.operator !== '+') return;
      const L = node.left;
      if (L.type !== 'Literal' || typeof L.value !== 'string') return;
      if (!/<[a-zA-Z][^>]*>?\s*$/.test(L.value)) return;      // بينتهي بوسم مفتوح
      const R = node.right;
      if (R.type === 'Literal') return;
      const src2 = src.slice(R.start, R.end);
      if (/\b(esc|escapeHtml|encodeURI|encodeURIComponent|safeCell)\s*\(/.test(src2)) return;
      // ⚠️ القاعدة مضيّقة على **خانات بيانات المستخدم** عن قصد.
      // النسخة الأوسع طلّعت ٧٥ تحذير أغلبها أرقام وأسماء كلاسات —
      // وقاعدة بضوضاء بتتجاهل، فبتبقى زي ما تكون مش موجودة.
      // القايمة دي هي نفس اللي tools/audit_security.py بيستخدمها.
      // `.map(…)` بيترمي: المُحلّل بيزور التعبيرات اللي **جوّه**
      // الـcallback بشكل مستقل، فالتبليغ على السلسلة الخارجية
      // تكرار — بيشاور على بلوك كامل بدل السطر اللي فيه المشكلة.
      if (R.type === 'CallExpression' && R.callee.type === 'MemberExpression' &&
          R.callee.property && /^(map|join|filter|slice)$/.test(R.callee.property.name)) return;
      if (!USER_FIELD.test(src2)) return;
      push(warns, rel, lineOf(node.start),
        'HTML بيتبني بالجمع من غير تهريب: ' + src2.slice(0, 44),
        'قيمة من القاعدة ممكن تبقى وسم — لفّها بـesc()');
    },

    // ٣ — مفتاح متكرر
    ObjectExpression(node) {
      const seen = new Map();
      for (const p of node.properties) {
        if (p.type !== 'Property' || p.computed) continue;
        const k = p.key.name || (typeof p.key.value === 'string' ? p.key.value : null);
        if (!k) continue;
        if (seen.has(k)) {
          push(errors, rel, lineOf(p.start),
            'مفتاح متكرر في نفس الكائن: «' + k + '»  (كمان في سطر ' + seen.get(k) + ')',
            'التاني بيدهس الأول في صمت — امسح الزيادة');
        } else seen.set(k, lineOf(p.start));
      }
    },
  });

  // ٦ — اسم دالة متخزّن كـ**نص** وبعدين بيتنده كأنه دالة
  //
  // ⚠️ من عطل حقيقي (٢٣ سبتمبر ٢٠٢٦): ترقيم صفحات شاشة الحسابات.
  //
  //     const fn = kind === 'expense' ? 'accGoExp' : 'accGoRev';
  //     ${__on('click', () => { (fn)(page + 1) })}
  //
  // `fn` نص، ونداء نص بيرمي TypeError جوّه المعالج — يعني زرار
  // «التالي» مابيعملش حاجة خالص ومفيش أي رسالة للمستخدم.
  //
  // ده من بقايا تحويل الـCSP: `onclick="accGoExp(2)"` كان شغّال
  // لإن المتصفح بيقرا النص ككود؛ بعد `__on()` النص فضل نص.
  //
  // لا اللينت القديم ولا `typecheck` مسكوها — الاسم معرّف فعلاً.
  // وكنس الأزرار مامسكهاش لإنه بياخد بصمة الأزرار **مرة واحدة**
  // قبل أي ضغطة، والترقيم ده مابيظهرش غير بعد ما تفتح تبويب جوّه
  // الشاشة، وكمان مش بيبان أصلاً إلا لو فيه أكتر من صفحة.
  //
  // القاعدة مضيّقة عن قصد: المتغير لازم يكون في **نفس الدالة**
  // اللي بتنده، وقيمته نص (صريح أو من شرط بين نصّين).
  const fnScope = new Map();   // دالة حاضنة → Map(اسم → سطر)
  const scopeOf = (anc) => {
    for (let i = anc.length - 2; i >= 0; i--) {
      const t = anc[i].type;
      if (t === 'FunctionDeclaration' || t === 'FunctionExpression' ||
          t === 'ArrowFunctionExpression') return anc[i];
    }
    return ast;
  };
  const isStr = (n) => n && n.type === 'Literal' && typeof n.value === 'string';
  const strishName = (n) =>
    (isStr(n) && /^[A-Za-z_$][\w$]*$/.test(n.value)) ||
    (n && n.type === 'ConditionalExpression' &&
      strishName(n.consequent) && strishName(n.alternate));

  walk.ancestor(ast, {
    VariableDeclarator(node, _st, anc) {
      if (!node.id || node.id.type !== 'Identifier') return;
      if (!strishName(node.init)) return;
      const sc = scopeOf(anc);
      if (!fnScope.has(sc)) fnScope.set(sc, new Map());
      fnScope.get(sc).set(node.id.name, lineOf(node.start));
    },
  });
  walk.ancestor(ast, {
    CallExpression(node, _st, anc) {
      if (!node.callee || node.callee.type !== 'Identifier') return;
      const name = node.callee.name;
      for (let i = anc.length - 1; i >= 0; i--) {
        const names = fnScope.get(anc[i]);
        if (names && names.has(name)) {
          push(errors, rel, lineOf(node.start),
            'نداء متغيّر فيه **نص** كأنه دالة: ' + name + '(…)  '
            + '(اتعرّف كنص في سطر ' + names.get(name) + ')',
            'TypeError جوّه المعالج ⇒ الزرار مابيعملش حاجة. '
            + 'استخدم مرجع الدالة نفسها مش اسمها');
          return;
        }
      }
    },
  });
}

// ─── التقرير ───
const show = (list, color, title) => {
  if (!list.length) return;
  console.log('\n' + color + BOLD + title + ' (' + list.length + ')' + RESET);
  const byFile = new Map();
  for (const e of list) { if (!byFile.has(e.file)) byFile.set(e.file, []); byFile.get(e.file).push(e); }
  for (const [f, items] of byFile) {
    console.log('  ' + BOLD + f + RESET);
    for (const it of items) {
      console.log('    ' + color + ':' + it.line + '  ' + it.msg + RESET);
      if (it.hint) console.log('      ' + DIM + '↳ ' + it.hint + RESET);
    }
  }
};

const files = targets().length;
console.log(BOLD + 'لينت الواجهة — ' + files + ' ملف' + RESET);
show(errors, RED, '✗ أخطاء (بتوقف النشر)');
show(warns, YEL, '⚠ تحذيرات');
if (!errors.length && !warns.length) console.log(GREEN + BOLD + '✓ نضيف' + RESET);
else if (!errors.length) console.log('\n' + GREEN + BOLD + '✓ مفيش أخطاء' + RESET + DIM + ' (' + warns.length + ' تحذير)' + RESET);
process.exit(errors.length ? 1 : 0);
