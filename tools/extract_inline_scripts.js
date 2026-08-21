#!/usr/bin/env node
/* ══════════════════════════════════════════════════════════════════
 *  استخراج بلوكات <script> من صفحة لملفات — عشان الـCSP الصارم
 * ══════════════════════════════════════════════════════════════════
 *
 *  الـCSP الصارم بيمنع **السكربت الـinline** زي ما بيمنع
 *  `onclick=`. يعني صفحة فيها بلوك <script> واحد جوّاها مش هتقدر
 *  تدخل `_CSP_STRICT_PATHS` مهما نضّفت سماتها.
 *
 *  الأداة بتنقل كل بلوك لملف في `static/js/pages/` وتحط مكانه
 *  وسم `src`، **من غير ما تغيّر حرف في الكود** — عشان التحويل
 *  يبقى قابل للإثبات.
 *
 *  ─── اللي بتقف عنده وترفض ───
 *  · `type="importmap"` — لازم يفضل inline بحكم المواصفة نفسها.
 *  · بلوك فيه Jinja (`{{ }}` أو `{% %}`) — القيمة بتتحسب في
 *    السيرفر ونقلها لملف ثابت بيكسرها.
 *  الصفحة اللي فيها واحد من دول مش هتقدر تبقى صارمة من غير شغل
 *  إضافي — والأداة بتقول كده بدل ما تكسرها في صمت.
 *
 *  التشغيل:
 *      node tools/extract_inline_scripts.js map --check
 *      node tools/extract_inline_scripts.js map
 * ══════════════════════════════════════════════════════════════════ */
'use strict';

const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const RESET = '\x1b[0m', RED = '\x1b[31m', GREEN = '\x1b[32m', YEL = '\x1b[33m', DIM = '\x1b[2m', BOLD = '\x1b[1m';

const args = process.argv.slice(2);
const PAGE = (args.find(a => !a.startsWith('--')) || '').replace(/\.html$/, '');
const CHECK = args.includes('--check');

if (!PAGE) { console.error('الاستخدام: node tools/extract_inline_scripts.js <صفحة> [--check]'); process.exit(2); }

const TPL = path.join(ROOT, 'templates', PAGE + '.html');
const OUT_DIR = path.join(ROOT, 'static', 'js', 'pages');
if (!fs.existsSync(TPL)) { console.error('مفيش قالب اسمه ' + PAGE + '.html'); process.exit(2); }

const src = fs.readFileSync(TPL, 'utf8');
const RE = /<script(?![^>]*\bsrc=)([^>]*)>([\s\S]*?)<\/script>/gi;

const blocks = [];
const blockers = [];
let m;
while ((m = RE.exec(src))) {
  const attrs = (m[1] || '').trim();
  const body = m[2];
  if (!body.trim()) continue;
  if (/type\s*=\s*["']?importmap/i.test(attrs)) {
    blockers.push({ why: 'importmap لازم يفضل inline بحكم المواصفة', at: m.index });
    continue;
  }
  if (/\{\{|\{%/.test(body)) {
    blockers.push({ why: 'فيه Jinja — القيمة بتتحسب في السيرفر', at: m.index });
    continue;
  }
  blocks.push({ full: m[0], attrs, body, at: m.index });
}

console.log(BOLD + 'استخراج سكربتات ' + PAGE + '.html' + RESET);
blocks.forEach((b, i) => console.log('  ' + GREEN + '✓' + RESET + ' بلوك ' + (i + 1) + ' — ' + Math.round(b.body.length / 1024) + 'ك'));
blockers.forEach(b => console.log('  ' + YEL + '⚠' + RESET + ' بلوك مش قابل للنقل — ' + b.why));

if (!blocks.length) { console.log(DIM + 'مفيش حاجة تتنقل.' + RESET); process.exit(blockers.length ? 1 : 0); }
if (CHECK) { console.log(DIM + '--check: مااتكتبش حاجة' + RESET); process.exit(0); }

fs.mkdirSync(OUT_DIR, { recursive: true });
let out = src;
const written = [];
// من الآخر للأول عشان المواضع ماتتزحلقش
for (let i = blocks.length - 1; i >= 0; i--) {
  const b = blocks[i];
  const name = PAGE + '-' + String(i + 1).padStart(2, '0') + '.js';
  const header = '/* ══════════════════════════════════════════════════════════\n' +
    ' *  اتستخرج من templates/' + PAGE + '.html — بلوك ' + (i + 1) + ' من ' + blocks.length + '\n' +
    ' * ══════════════════════════════════════════════════════════\n' +
    ' *  الكود **مانتقلش فيه حرف**. الاستخراج عشان الـCSP الصارم\n' +
    ' *  يمنع السكربت الـinline، مش عشان إعادة تنظيم — فمتعيدش\n' +
    ' *  ترتيبه من غير داعي، والترتيب في الصفحة مهم زي ما هو.\n' +
    ' *  الأداة: tools/extract_inline_scripts.js\n' +
    ' * ══════════════════════════════════════════════════════════ */\n';
  fs.writeFileSync(path.join(OUT_DIR, name), header + b.body.replace(/^\n/, ''));
  const tag = '<script src="{{ asset(\'/static/js/pages/' + name + '\') }}"' +
    (b.attrs ? ' ' + b.attrs : '') + '></script>';
  out = out.slice(0, b.at) + tag + out.slice(b.at + b.full.length);
  written.push(name);
}
fs.writeFileSync(TPL, out);

console.log(GREEN + BOLD + '\n✓ اتنقل ' + blocks.length + ' بلوك لـstatic/js/pages/' + RESET);
written.reverse().forEach(n => console.log('   ' + n));
if (blockers.length) {
  console.log(YEL + '\n⚠ ' + blockers.length + ' بلوك لسه inline — الصفحة دي مش هتقدر تبقى صارمة.' + RESET);
  process.exit(1);
}
