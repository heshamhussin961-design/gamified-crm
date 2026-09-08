#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  فحص نصوص بايثون اللي بتوصل للمستخدم — المكمّل لـ`i18n_extract.js`
 * ══════════════════════════════════════════════════════════════════
 *
 *  `i18n_extract.js` بيقرا كود الواجهة، و`i18n_translate.js` بيقيس
 *  تقرير المتصفح. الاتنين مابيشوفوش نص بيتولّد في بايثون ويتبعت
 *  للشاشة — زي ردود صائب (`agent_brain.py`) ورسايل الوحدات.
 *
 *  الفجوة دي اتكشفت مرتين بالإيد (سبتمبر ٢٠٢٦): مرة في رسايل
 *  `app.py` ومرة في `modules/`. الملف ده بيخليها فحص بدل ما
 *  تتكرر.
 *
 *      node tools/i18n_scan_py.js                 # الملفات الافتراضية
 *      node tools/i18n_scan_py.js agent_brain.py  # ملف بعينه
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const fs = require('fs');
const path = require('path');
const { translate, AR } = require('./i18n_translate');

const ROOT = path.join(__dirname, '..');
const DEFAULT_FILES = [
  'agent_brain.py', 'app.py', 'core.py', 'sales_targets.py', 'lead_watchdog.py',
  ...fs.readdirSync(path.join(ROOT, 'modules'))
    .filter(f => f.endsWith('.py') && f !== '__init__.py')
    .map(f => path.join('modules', f)),
];

// نصوص بايثون: '...' و"..." و'''...''' — من غير التعليقات
function strings(src) {
  const out = [];
  const noComments = src.split('\n')
    .filter(l => !/^\s*#/.test(l))
    .join('\n');
  const re = /'''([\s\S]*?)'''|"""([\s\S]*?)"""|'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)"/g;
  let m;
  while ((m = re.exec(noComments))) {
    const s = (m[1] || m[2] || m[3] || m[4] || '').trim();
    if (s) out.push(s);
  }
  return out;
}

const files = process.argv.length > 2 ? process.argv.slice(2) : DEFAULT_FILES;
const RESET = '\x1b[0m', RED = '\x1b[31m', GREEN = '\x1b[32m', DIM = '\x1b[2m', BOLD = '\x1b[1m';

const gaps = new Map();   // نص → ملفات
let scanned = 0;

for (const rel of files) {
  const p = path.join(ROOT, rel);
  if (!fs.existsSync(p)) continue;
  for (const s of strings(fs.readFileSync(p, 'utf8'))) {
    if (!AR.test(s) || s.length < 4) continue;
    // نص فيه قيمة متغيّرة مايبقاش مفتاح قاموس — القواعد شغلها
    if (/\{[^}]*\}/.test(s)) continue;
    scanned++;
    if (AR.test(translate(s))) {
      if (!gaps.has(s)) gaps.set(s, new Set());
      gaps.get(s).add(rel);
    }
  }
}

console.log(BOLD + `فحص نصوص بايثون — ${files.length} ملف` + RESET);
console.log(DIM + '─'.repeat(70) + RESET);
console.log(`${scanned} نص عربي · ` +
  GREEN + `${scanned - gaps.size} مغطّى` + RESET + ' · ' +
  (gaps.size ? RED : GREEN) + `${gaps.size} ثغرة` + RESET);

for (const [text, srcs] of gaps) {
  console.log(`  ${text.slice(0, 70)}   ${DIM}[${[...srcs].join(', ')}]${RESET}`);
}

process.exitCode = 0;   // تقرير مش بوابة — القرار للمراجع
