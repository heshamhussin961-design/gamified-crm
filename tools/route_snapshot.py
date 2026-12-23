"""
صورة جدول المسارات — إثبات إن تقسيم `app.py` مامشيّعش حاجة.

⚠️ **ليه الملف ده موجود**
────────────────────────
`app.py` بقى ١٣ ألف سطر و٢٧١ مسار، والقرار إنه يتقسّم. أخطر حاجة في
تقسيم زي ده مش إن الكود يقع — لو وقع هنشوفه فورًا. الخطر إن **مسار
واحد يضيع في الطريق** أو يفقد `@check_role` وهو بينتقل، والنظام يفضل
شغّال عادي… ومسار بقى مفتوح للكل من غير ما حد ياخد باله.

لما قسّمنا `app-admin.js` كان الأمان جاي من `npm run split:check`:
إثبات إن لصق الأجزاء = الأصل بايت ببايت. بايثون مابيتلصقش كده،
فالإثبات هنا شكله تاني:

  **نصوّر الجدول كله قبل التقسيم، ونقارن بالصورة بعد كل خطوة.**

الصورة بتمسك لكل مسار:
  • القاعدة نفسها (`/api/leads/<lead_id>`)
  • الميثودز
  • اسم الدالة الأصلي
  • **الديكوريترز** — الأدوار المسموحة، الحد الزمني، التدقيق

الديكوريترز هي الجزء المهم. مسار اتنقل وفقد `@check_role(['admin'])`
مابيبانش في أي اختبار وظيفي: هو شغّال، بس بقى شغّال **للكل**.

الاستخدام:
    python tools/route_snapshot.py --write    # صوّر (قبل ما تبدأ بس)
    python tools/route_snapshot.py            # قارن بالصورة
"""
import argparse
import ast
import inspect
import json
import os
import re
import sys

# ويندوز بيفتح الكونسول بـcp1252، والرسايل هنا عربي — من غير السطرين
# دول الأداة بتقع بـUnicodeEncodeError وهي شغّالة من `npm run`.
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, 'reconfigure'):
        _s.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLDEN = os.path.join(ROOT, 'tests', 'route_table.golden.json')

# الديكوريترز اللي بتحدد مين يعدّي ومين لأ — دي اللي بنحرسها
GUARD_DECORATORS = (
    'check_role', 'require_auth', 'require_permission', 'rate_limit',
    'audit_log', 'require_data_owner', 'require_csrf', 'admin_required',
)


def _source_guards(view_sources=None):
    """
    الديكوريترز من **المصدر** مش من وقت التشغيل.

    ⚠️ من وقت التشغيل مش هينفع: الديكوريترز بتلفّ الدالة و`functools.wraps`
    بيخفي اللي تحتها، فـ`app.view_functions` بيدّيك دالة واحدة مالهاش
    تاريخ. المصدر هو المكان الوحيد اللي الطبقات فيه مكتوبة بصراحة.

    بنمشي على كل ملفات المشروع عشان لما المسارات تتنقل لملفات تانية
    نلاقيها في مكانها الجديد.
    """
    out = {}
    for dirpath, dirnames, files in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames
                       if d not in ('node_modules', '.git', 'venv', '.venv', '__pycache__')]
        if os.path.abspath(dirpath) == os.path.abspath(ROOT):
            dirnames[:] = [d for d in dirnames if d not in ('output', '.worktrees')]
        for fn in files:
            if not fn.endswith('.py'):
                continue
            path = os.path.join(dirpath, fn)
            if view_sources is not None and os.path.normcase(os.path.realpath(path)) not in view_sources:
                continue
            # ملف مش UTF-8 أو مش مقروء: بنعدّيه **بصوت** — السكوت هنا
            # معناه مسارات مختفية من الصورة من غير ما حد يعرف.
            try:
                with open(path, encoding='utf-8') as fh:
                    src = fh.read()
            except (OSError, UnicodeDecodeError) as exc:
                print('⚠️  مااتقراش: %s (%s)' % (os.path.relpath(path, ROOT), exc),
                      file=sys.stderr)
                continue
            if '.route(' not in src:
                continue
            # A maintenance script can contain an old route inside a multiline
            # string. Only decorators attached to actual functions count.
            tree = ast.parse(src.removeprefix('\ufeff'), filename=path)
            decorators = {
                dec.lineno for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                for dec in node.decorator_list
            }
            lines = src.split('\n')
            for i, line in enumerate(lines):
                if i + 1 not in decorators:
                    continue
                m = re.match(r"\s*@(?:app|bp|\w+_bp)\.route\(\s*['\"]([^'\"]+)['\"]", line)
                if not m:
                    continue
                rule = m.group(1)
                guards, name = [], None
                for nxt in lines[i + 1:i + 25]:
                    d = re.match(r'\s*@([\w.]+)', nxt)
                    if d:
                        if d.group(1).rsplit('.', 1)[-1] in GUARD_DECORATORS:
                            guards.append(nxt.strip())
                        continue
                    f = re.match(r'\s*def\s+(\w+)', nxt)
                    if f:
                        name = f.group(1)
                        break
                    if nxt.strip() and not nxt.strip().startswith(('#', '"', "'", ')')):
                        break
                if name:
                    previous = out.get(rule, {}).get(name)
                    if previous is not None and previous != sorted(guards):
                        raise ValueError(f'Conflicting route guards for {rule} ({name})')
                    out.setdefault(rule, {})[name] = sorted(guards)
    return out


def snapshot():
    sys.path.insert(0, ROOT)
    os.environ.setdefault('PYTEST_CURRENT_TEST', 'route_snapshot')
    import tests.conftest  # noqa: F401  — بيحط إعدادات وهمية قبل الاستيراد
    import app as app_module

    # Scan the modules defining the registered views, including moved blueprints.
    # Historical migration scripts may contain old application source as data.
    view_sources = {
        os.path.normcase(os.path.realpath(inspect.getfile(inspect.unwrap(view))))
        for view in app_module.app.view_functions.values()
    }
    guards = _source_guards(view_sources)
    rules = []
    for r in app_module.app.url_map.iter_rules():
        methods = sorted(m for m in r.methods if m not in ('HEAD', 'OPTIONS'))
        fn = r.endpoint.rsplit('.', 1)[-1]
        rules.append({
            'rule': str(r.rule),
            'endpoint': fn,
            'methods': methods,
            'guards': guards.get(str(r.rule), {}).get(fn, []),
        })
    rules.sort(key=lambda x: (x['rule'], x['endpoint']))
    return rules


def _key(r):
    return (r['rule'], r['endpoint'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--write', action='store_true', help='اكتب الصورة الذهبية (قبل التقسيم بس)')
    args = ap.parse_args()

    now = snapshot()
    if args.write:
        open(GOLDEN, 'w', encoding='utf-8', newline='\n').write(
            json.dumps(now, ensure_ascii=False, indent=1) + '\n')
        print('اتصوّر %d مسار → %s' % (len(now), os.path.relpath(GOLDEN, ROOT)))
        return 0

    if not os.path.exists(GOLDEN):
        print('مفيش صورة ذهبية. شغّل --write الأول.')
        return 2

    old = json.loads(open(GOLDEN, encoding='utf-8').read())
    o = {_key(r): r for r in old}
    n = {_key(r): r for r in now}

    missing = [k for k in o if k not in n]
    added = [k for k in n if k not in o]
    changed = [(k, o[k], n[k]) for k in o if k in n and o[k] != n[k]]

    if not (missing or added or changed):
        print('\u2705 %d مسار — الجدول زي الصورة بالظبط' % len(now))
        return 0

    for k in missing:
        print('\u274c ضاع:   %s  (%s)' % (k[0], k[1]))
    for k, a, b in changed:
        if a['guards'] != b['guards']:
            print('\u274c الحُرّاس اتغيّروا: %s (%s)\n      كان: %s\n      بقى: %s'
                  % (k[0], k[1], a['guards'] or '\u2014', b['guards'] or '\u2014'))
        if a['methods'] != b['methods']:
            print('\u274c الميثودز اتغيّروا: %s  %s \u2192 %s' % (k[0], a['methods'], b['methods']))
    for k in added:
        print('\u26a0\ufe0f  جديد: %s  (%s)' % (k[0], k[1]))

    # مسار جديد تحذير؛ مسار ضايع أو حارس اتغيّر = وقوف
    return 1 if (missing or changed) else 0


if __name__ == '__main__':
    sys.exit(main())
