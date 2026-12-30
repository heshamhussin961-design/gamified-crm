#!/usr/bin/env python3
"""
حارس الفشل الصامت — نفس فكرة حرّاس الواجهة في `tools/`.

المشكلة اللي بيقفلها
────────────────────
النظام فيه ٧١٧ معالج استثناء، ٢١٧ منهم **بيبلعوا الخطأ من غير أي
أثر**: لا لوج، لا `raise`، لا `error_response`. يعني العملية بتفشل
والمستخدم بيشوف شاشة عادية، ومحدش يعرف إن فيه حاجة وقعت.

ده بالظبط نفس عيلة الباجات اللي `CLAUDE.md` بيوصفها في الواجهة
(«زرار مابيعملش حاجة») — بس في الباك إند، وأصعب في الاكتشاف لأن
مفيش حتى كونسول تبصله.

ليه سقّاطة مش تنضيف كامل؟
─────────────────────────
تعديل ٢١٧ معالج مرة واحدة معناه لمس ٢١٧ مسار كود شغّال — ده خطر
أكبر من المشكلة نفسها، ومحدش يقدر يراجعه بجدّية. السقّاطة بتقفل
الباب على الجديد وبتسيب القديم يتنضّف على مهل: الرقم مسموح **ينزل**
مش يزيد، وأول ما ينزل بتنزّل الخط معاه.

الاستخدام
─────────
    python tools/lint_silent_except.py            # فحص
    python tools/lint_silent_except.py --list     # عرض الأماكن
    python tools/lint_silent_except.py --update   # تثبيت خط جديد أقل

معالج بيعتبر «مش صامت» لو فيه أي واحدة من دول:
`logger.*` · `raise` · `error_response(...)` · `quiet(...)`
"""
import argparse
import ast
import json
import os
import sys

# كونسول ويندوز الافتراضي cp1252 — الرسايل العربية بترمي
# UnicodeEncodeError وتوقّع الحارس نفسه بدل ما يفحص.
with __import__('contextlib').suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

BASELINE_FILE = os.path.join(os.path.dirname(__file__), 'silent_except_baseline.json')
SKIP_DIRS = ('node_modules', '.venv', 'venv', '__pycache__', '.git', 'dist', 'build')
LOG_METHODS = {'debug', 'info', 'warning', 'error', 'exception', 'critical'}
ACKNOWLEDGED = {'error_response', 'quiet'}


# ⚠️ `print` أثر مقبول في **أدوات سطر الأوامر بس**.
#
# الفرق حقيقي مش تساهل: أداة في `tools/` بيشغّلها بني آدم وشايف
# الخرج قدامه على طول، فـ`print` وصل. نفس السطر في `app.py`
# (سيرفر تحت gunicorn) بيروح لمكان محدش بيبصله، فمش أثر.
#
# من غير التفرقة دي كان قدامي اختيارين وحشين: أضعّف الحارس على
# الكود كله، أو أخلّي أدوات الفحص نفسها تخالفه.
CLI_DIRS = ('tools', 'scripts')


def _is_cli(path):
    parts = os.path.normpath(path).split(os.sep)
    return any(p in CLI_DIRS for p in parts)


def _is_silent(handler, path=''):
    """True لو المعالج مابيسيبش أي أثر إن حاجة وقعت."""
    allowed = set(ACKNOWLEDGED)
    if _is_cli(path):
        allowed.add('print')
    for node in ast.walk(handler):
        if isinstance(node, ast.Raise):
            return False
        if isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Attribute) and fn.attr in LOG_METHODS:
                return False
            if isinstance(fn, ast.Attribute) and fn.attr in allowed:
                return False
            if isinstance(fn, ast.Name) and fn.id in allowed:
                return False
    return True


def scan(root='.'):
    found = []
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        if os.path.abspath(base) == os.path.abspath(root):
            # Reports and separate Git checkouts are not this checkout's source.
            dirs[:] = [d for d in dirs if d not in ('output', '.worktrees')]
        for name in sorted(files):
            if not name.endswith('.py'):
                continue
            path = os.path.join(base, name)
            try:
                tree = ast.parse(open(path, encoding='utf-8').read())
            except (SyntaxError, UnicodeDecodeError):
                continue
            rel = os.path.relpath(path, root).replace(os.sep, '/')
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler) and _is_silent(node, path):
                    found.append((rel, node.lineno))
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--list', action='store_true', help='اعرض كل الأماكن')
    ap.add_argument('--update', action='store_true', help='ثبّت خط جديد')
    args = ap.parse_args()

    found = scan('.')
    count = len(found)

    try:
        baseline = json.load(open(BASELINE_FILE, encoding='utf-8'))['max_silent']
    except Exception:
        baseline = count
        json.dump({'max_silent': count}, open(BASELINE_FILE, 'w', encoding='utf-8'))
        print('اتعمل خط أساس جديد: %d' % count)
        return 0

    if args.list:
        for path, line in found:
            print('%s:%d' % (path, line))

    if args.update:
        if count > baseline:
            print('❌ مش هنثبّت خط أعلى من القديم (%d > %d)' % (count, baseline))
            return 1
        json.dump({'max_silent': count}, open(BASELINE_FILE, 'w', encoding='utf-8'))
        print('✅ الخط اتنزّل من %d لـ %d' % (baseline, count))
        return 0

    if count > baseline:
        print('❌ معالجات صامتة جديدة: %d (الخط %d)' % (count, baseline))
        print('   المعالج لازم يسيب أثر: logger.* أو raise أو error_response أو quiet().')
        print('   شوف الأماكن: python tools/lint_silent_except.py --list')
        return 1

    if count < baseline:
        print('✅ %d معالج صامت (الخط %d) — نزّل الخط:' % (count, baseline))
        print('   python tools/lint_silent_except.py --update')
        return 0

    print('✅ %d معالج صامت — زي الخط بالظبط.' % count)
    return 0


if __name__ == '__main__':
    sys.exit(main())
