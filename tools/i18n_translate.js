/* ══════════════════════════════════════════════════════════════
 *  i18n_translate.js — نفس منطق الترجمة بتاع المتصفح، بس في Node
 * ══════════════════════════════════════════════════════════════
 *  بيحمّل نفس القواميس ونفس مصفوفة القواعد اللي في
 *  `static/js/i18n.js`، فينفع تجرّب نص من غير ما تفتح متصفح.
 *
 *  الاستخدام:
 *      const { translate, stats } = require('./tools/i18n_translate');
 *      translate('🎯 5 حركة')   →  '🎯 5 actions'
 *
 *  أو من الطرفية — بيمرّر كل نص في scripts/i18n_missing.json:
 *      node tools/i18n_translate.js
 * ══════════════════════════════════════════════════════════════ */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.join(__dirname, '..');

// ─── القواميس ───
const sandbox = { window: {} };
vm.createContext(sandbox);
for (const f of ['i18n-dict.js', 'i18n-dict-extra.js', 'i18n-dict-ui.js', 'i18n-dict-full.js', 'i18n-dict-pages.js', 'i18n-dict-server.js']) {
  const p = path.join(ROOT, 'static', 'js', f);
  if (!fs.existsSync(p)) continue;
  vm.runInContext(fs.readFileSync(p, 'utf8'), sandbox, { filename: f });
}
const DICT = sandbox.window.I18N_AR_EN || {};

// ─── القواعد: بنقصّها من الملف نفسه عشان تفضل مصدر واحد للحقيقة ───
const engineSrc = fs.readFileSync(path.join(ROOT, 'static', 'js', 'i18n.js'), 'utf8');
const start = engineSrc.indexOf('var RULES = [');
if (start < 0) throw new Error('ما لقيتش مصفوفة RULES في static/js/i18n.js');
const end = engineSrc.indexOf('\n  ];', start);
if (end < 0) throw new Error('ما لقيتش نهاية مصفوفة RULES');
const rulesSrc = engineSrc.slice(start + 'var RULES = '.length, end + '\n  ]'.length);
const RULES = vm.runInNewContext('(' + rulesSrc.trim() + ')');

const AR = /[؀-ۿݐ-ݿ]/;
const norm = s => s.replace(/\s+/g, ' ').trim();

function translate(raw) {
  const key = norm(raw);
  if (!key) return raw;
  if (DICT[key]) return DICT[key];
  let out = key;
  for (const [re, rep] of RULES) {
    re.lastIndex = 0;
    if (re.test(out)) { re.lastIndex = 0; out = out.replace(re, rep); }
  }
  return out;
}

function stats() {
  return { dict: Object.keys(DICT).length, rules: RULES.length };
}

module.exports = { translate, stats, DICT, RULES, AR };

// ─── التشغيل المباشر: يفحص آخر تقرير من i18n_audit ───
if (require.main === module) {
  const RESET = '\x1b[0m', RED = '\x1b[31m', GREEN = '\x1b[32m',
        DIM = '\x1b[2m', BOLD = '\x1b[1m';
  const missPath = process.argv[2] ||
    path.join(ROOT, 'scripts', 'i18n_missing.json');
  const s = stats();
  console.log(BOLD + `القاموس: ${s.dict} مدخل · القواعد: ${s.rules}` + RESET);
  if (!fs.existsSync(missPath)) {
    console.log(DIM + 'مفيش تقرير — شغّل node tools/i18n_audit.js الأول' + RESET);
    process.exit(0);
  }
  const rows = JSON.parse(fs.readFileSync(missPath, 'utf8'));
  const still = [];
  for (const r of rows) {
    const out = translate(r.text);
    if (AR.test(out)) still.push({ ar: r.text, out, count: r.count });
  }
  console.log(DIM + '─'.repeat(74) + RESET);
  console.log(`${rows.length} نص متفحوص · ` +
    GREEN + `${rows.length - still.length} اتغطّى` + RESET + ' · ' +
    (still.length ? RED : GREEN) + `${still.length} لسه فيه عربي` + RESET);
  for (const s2 of still) {
    console.log(`  ${String(s2.count).padStart(4)}×  ${s2.ar.slice(0, 46).padEnd(46)} → ${s2.out.slice(0, 46)}`);
  }
}
