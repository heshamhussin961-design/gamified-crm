"""
نقل مسارات من `app.py` لوحدة في `modules/` — ميكانيكيًا مش بالإيد.

⚠️ **ليه أداة مش نسخ ولزق**
──────────────────────────
٧ آلاف سطر لسه محتاجة تتنقل. النقل اليدوي بيغلط في تلات حاجات مايبانوش:
  • سطر من دالة يفضل ورا في `app.py` فالدالة الجديدة ناقصة
  • ديكوريتر (`@check_role`) يتفصل عن دالته
  • تعليق عربي فوق الدالة يتسرق مع اللي قبلها

الأداة بتشتغل على **شجرة الكود** (`ast`) مش على النص، فالحدود مضبوطة:
كل دالة بتتاخد كاملة مع ديكوريتراتها والتعليق الملزوق بيها.

الأمان مش من الأداة — من `tools/route_snapshot.py` اللي بيقارن جدول
المسارات بحُرّاسه قبل وبعد. الأداة بتنقل، والصورة بتحاسب.

الاستخدام:
    python tools/extract_routes.py --list "API DOCS"        # شوف الأول
    python tools/extract_routes.py --section "API DOCS" --module api_docs
"""
import argparse
import ast
import os
import re
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, 'reconfigure'):
        _s.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'app.py')


def _read(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()


def sections(lines):
    """حدود الأقسام من لافتات `# ===== NAME =====`."""
    out = []
    for i, line in enumerate(lines):
        m = re.match(r'^# ={4,}\s*(.+?)\s*={4,}\s*$', line)
        if m:
            out.append((i, m.group(1)))
    out.append((len(lines), '<EOF>'))
    return out


def units(src, lines):
    """
    كل تعريف في المستوى الأعلى وحدوده الحقيقية.

    البداية = أول ديكوريتر (أو التعليق الملزوق فوقه)، مش سطر `def`.
    النهاية = آخر سطر في الجسم.
    """
    tree = ast.parse(src)
    out = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        start = min([d.lineno for d in node.decorator_list] + [node.lineno]) - 1
        # التعليقات الملزوقة فوق الديكوريتر بتاعت الدالة دي
        while start > 0 and lines[start - 1].lstrip().startswith('#') \
                and not re.match(r'^# ={4,}', lines[start - 1]):
            start -= 1
        out.append({'name': node.name, 'start': start, 'end': node.end_lineno,
                    'routes': [d for d in node.decorator_list
                               if isinstance(d, ast.Call)
                               and isinstance(d.func, ast.Attribute)
                               and d.func.attr == 'route']})
    return out


def pick(section, src, lines):
    """الدوال اللي جوّه القسم ده — بالترتيب."""
    secs = sections(lines)
    span = None
    for k in range(len(secs) - 1):
        if secs[k][1].startswith(section):
            span = (secs[k][0], secs[k + 1][0])
            break
    if not span:
        raise SystemExit('مفيش قسم بالاسم ده: %s' % section)
    lo, hi = span
    return [u for u in units(src, lines) if lo <= u['start'] < hi], span


HEADER = '''"""
%(title)s

اتنقل من `app.py` ضمن تقسيم الملف (شوف `docs/SPLITTING_APP.md`).
المسارات **زي ما هي بالحرف** — الـBlueprint مسجّل من غير `url_prefix`،
فأي نداء في الواجهة أو تكامل خارجي مابيتأثرش.
"""
from flask import Blueprint  # noqa: F401

bp = Blueprint('%(module)s', __name__)

'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--section')
    ap.add_argument('--functions', help='أسماء مفصولة بفاصلة — أدق من القسم')
    ap.add_argument('--module')
    ap.add_argument('--title', default='')
    ap.add_argument('--list', action='store_true')
    a = ap.parse_args()

    src = _read(APP)
    lines = src.split('\n')
    if a.functions:
        # ⚠️ اللافتات مش حدود موثوقة: قسم «API DOCS» فيه صفحات الهبوط
        # ومعالج الأخطاء العام كمان. فالاختيار بالاسم أدق.
        want = [n.strip() for n in a.functions.split(',') if n.strip()]
        allu = {u['name']: u for u in units(src, lines)}
        miss = [n for n in want if n not in allu]
        if miss:
            raise SystemExit('مش لاقي: %s' % ', '.join(miss))
        chosen = sorted((allu[n] for n in want), key=lambda u: u['start'])
        span = (chosen[0]['start'], chosen[-1]['end'])
    elif a.section:
        chosen, span = pick(a.section, src, lines)
    else:
        raise SystemExit('محتاج --section أو --functions')

    if a.list or not a.module:
        print('«%s» — أسطر %d..%d' % (a.section or a.functions, span[0] + 1, span[1]))
        for u in chosen:
            print('  %5d-%-5d  %-40s %s' % (u['start'] + 1, u['end'], u['name'],
                                            'مسار' if u['routes'] else ''))
        print('  الإجمالي: %d تعريف، %d بمسارات'
              % (len(chosen), sum(1 for u in chosen if u['routes'])))
        return 0

    body = []
    for u in chosen:
        body.append('\n'.join(lines[u['start']:u['end']]))
    moved = '\n\n\n'.join(body)
    moved = re.sub(r'^@app\.route\(', '@bp.route(', moved, flags=re.M)
    if '@app.' in moved:
        print('⚠️  لسه فيه `@app.` في المنقول — راجع بعينك:', file=sys.stderr)
        for line in moved.split('\n'):
            if '@app.' in line:
                print('    ' + line.strip(), file=sys.stderr)

    out = os.path.join(ROOT, 'modules', a.module + '.py')
    if os.path.exists(out):
        raise SystemExit('الملف موجود خلاص: %s' % out)
    open(out, 'w', encoding='utf-8', newline='\n').write(
        HEADER % {'title': a.title or a.section, 'module': a.module} + moved + '\n')

    keep, drop = [], set()
    for u in chosen:
        drop.update(range(u['start'], u['end']))
    for i, line in enumerate(lines):
        if i not in drop:
            keep.append(line)
    open(APP, 'w', encoding='utf-8', newline='\n').write('\n'.join(keep))

    print('اتنقل %d تعريف (%d سطر) → modules/%s.py'
          % (len(chosen), len(lines) - len(keep), a.module))
    print('دلوقتي: ضيف الاستيرادات من core، وسجّل الـblueprint، وشغّل:')
    print('  python -m ruff check modules/%s.py app.py' % a.module)
    print('  python tools/route_snapshot.py')
    return 0


if __name__ == '__main__':
    sys.exit(main())
