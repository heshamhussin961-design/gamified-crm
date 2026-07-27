#!/usr/bin/env python3
"""
تغليف بيانات المستخدمين بـesc() في القوالب.

الخلفية: `esc()` موجودة في admin.html ومكتوبة صح (بتستخدم
textContent) ومستخدمة ١١٤ مرة — بس التغطية ٢٧٪ بس. الباقي
بيتحقن في innerHTML مباشرة.

الخطر مش نظري: أسماء الليدز ورسايل الواتساب جاية من برّه —
عميل يكتب اسمه `<img src=x onerror=...>` والكود بيتنفّذ في
متصفح كل موظف يفتح الصفحة.

الأداة دي **محافظة عن قصد**:
  • بتعدّل بس الأنماط اللي واضح إنها وصول لحقل بيانات
  • بتتخطى السياقات اللي esc() مش مناسبة ليها (روابط، سمات،
    استدعاءات DOM) — دي محتاجة مراجعة يدوية
  • بتطبع تقرير بكل تعديل قبل ما تكتب

الاستخدام:
    python3 tools/fix_xss.py --dry-run    # عرض بس
    python3 tools/fix_xss.py --apply      # تنفيذ
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGETS = ['templates/admin.html', 'templates/map.html']

# حقول بتوصل من مصادر خارجية (واتساب، إعلانات، استيراد إكسيل)
RISKY = (
    'full_name', 'client_name', 'profile_name', 'name',
    'notes', 'note', 'message', 'text', 'title', 'description',
    'email', 'phone', 'address', 'company', 'reason', 'comment',
)

# سياقات esc() مش الأداة الصح ليها — تتساب للمراجعة اليدوية.
# esc() بتهرب < و > و& بس، مش علامات التنصيص — فمش أمان كفاية
# جوه سمة HTML، ولا في رابط.
SKIP_LINE = re.compile(
    r'querySelector|getElementById|console\.|fetch\(|\bapi\(|'
    r'href\s*=|src\s*=|url\s*[=:]|location\.|encodeURI|JSON\.parse|'
    r'localStorage|\.value\s*=|textContent\s*='
)

# ${ شيء.حقل } أو ${ شيء.حقل || 'بديل' } — وصول واضح لحقل بيانات
EXPR = re.compile(
    r'\$\{\s*([A-Za-z_$][\w$]*(?:\?\.|\.)[\w$.]*\b(?:' + '|'.join(RISKY) + r')\b'
    r'(?:\s*\|\|\s*[^{}]*?)?)\s*\}'
)


def process(path, apply):
    full = os.path.join(ROOT, path)
    if not os.path.exists(full):
        return 0, 0
    lines = open(full, encoding='utf-8', errors='replace').read().split('\n')
    changed = skipped = 0
    out = []

    for i, ln in enumerate(lines, 1):
        if '${' not in ln:
            out.append(ln)
            continue
        if SKIP_LINE.search(ln):
            if EXPR.search(ln):
                skipped += 1
            out.append(ln)
            continue

        def wrap(m, _line=i):
            nonlocal changed
            expr = m.group(1)
            if 'esc(' in expr:
                return m.group(0)
            changed += 1
            if apply:
                print(f'  {path}:{_line}  ${{{expr[:55]}}}')
            return '${esc(' + expr + ')}'

        new = EXPR.sub(wrap, ln)
        out.append(new)

    if apply and changed:
        open(full, 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
    return changed, skipped


def main():
    apply = '--apply' in sys.argv
    total = total_skip = 0
    print('=' * 60)
    print('  تغليف بيانات المستخدمين بـesc()')
    print('=' * 60)
    for t in TARGETS:
        c, s = process(t, apply)
        total += c
        total_skip += s
        print(f'\n{t}: {c} تعديل | {s} سطر اتساب للمراجعة اليدوية')

    print('\n' + '=' * 60)
    print(f'  إجمالي التعديلات: {total}')
    print(f'  محتاج مراجعة يدوية (سمات/روابط): {total_skip}')
    if not apply:
        print('\n  (عرض فقط — شغّل بـ--apply للتنفيذ)')
    print('=' * 60)
    return 0


if __name__ == '__main__':
    sys.exit(main())
