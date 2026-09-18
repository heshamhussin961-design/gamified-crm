"""
نقل تعريفات من المستوى الأعلى (متغيّرات/دوال) من `app.py` لملف تاني.

⚠️ مكمّل لـ`extract_routes.py`: الأداة دي بتنقل **الثوابت والمساعدات**
اللي الدوال المنقولة محتاجاها. شغّالة على شجرة الكود (`ast`)، فقاموس
ممتد على ٢٠ سطر بيتنقل كامل، والتعليق العربي الملزوق فوقه بيتنقل معاه.

    python tools/move_defs.py modules/reports.py _RPT_STATUS _RPT_SOURCE
    python tools/move_defs.py core.py LEAD_OPEN_CAP _open_leads_count

الوجهة لو وحدة: بعد سطر `bp = Blueprint(...)`.
الوجهة لو core.py: قبل أول `def` في الملف.
"""
import ast
import re
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, 'reconfigure'):
        _s.reconfigure(encoding='utf-8', errors='replace')


def _span(node, lines):
    start = min([d.lineno for d in getattr(node, 'decorator_list', [])] + [node.lineno]) - 1
    while start > 0 and lines[start - 1].lstrip().startswith('#') \
            and not re.match(r'^# ={4,}', lines[start - 1]):
        start -= 1
    return start, node.end_lineno


def _names(node):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return {node.name}
    if isinstance(node, ast.Assign):
        return {t.id for t in node.targets if isinstance(t, ast.Name)}
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return {node.target.id}
    return set()


def main():
    dest, want = sys.argv[1], set(sys.argv[2:])
    src = open('app.py', encoding='utf-8').read()
    lines = src.split('\n')
    picked = []
    for node in ast.parse(src).body:
        if _names(node) & want:
            picked.append((_span(node, lines), _names(node) & want))
    found = set().union(*[n for _, n in picked]) if picked else set()
    if want - found:
        raise SystemExit('مش لاقي في app.py: %s' % ', '.join(sorted(want - found)))
    picked.sort()
    blocks = ['\n'.join(lines[a:b]) for (a, b), _ in picked]
    drop = set()
    for (a, b), _ in picked:
        drop.update(range(a, b))
    open('app.py', 'w', encoding='utf-8', newline='\n').write(
        '\n'.join(line for i, line in enumerate(lines) if i not in drop))

    d = open(dest, encoding='utf-8').read()
    text = '\n\n\n'.join(blocks) + '\n'
    m = re.search(r"^bp = Blueprint\([^\n]*\)\n", d, re.M)
    if m:
        d = d[:m.end()] + '\n' + text + d[m.end():]
    else:
        k = d.find('\n\ndef ')
        d = d[:k] + '\n\n' + text + d[k:]
    open(dest, 'w', encoding='utf-8', newline='\n').write(d)
    print('اتنقل %d تعريف → %s' % (len(blocks), dest))


if __name__ == '__main__':
    main()
