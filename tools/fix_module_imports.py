"""
يكمّل استيرادات وحدة اتنقلت لتوّها من `app.py`.

⚠️ الأداة دي بتشتغل بعد `extract_routes.py`. النقل بيسيب الدوال من
غير استيرادات، و`ruff` بيقول بالظبط أنهي اسم ناقص (F821). بدل ما
نكتبهم بالإيد وحدة ورا وحدة — ٧ وحدات × عشرات الأسماء — بنسأل ruff
وبنوزّع كل اسم على مصدره:

    stdlib → `import x`
    flask  → `from flask import x`
    core   → `from core import x`        (بنتأكد إن الاسم موجود فيه فعلاً)
    غير كده → بنطبعه ونسيبه لك

⚠️ الأداة **مابتخمّنش**. الاسم اللي مش لاقياله مصدر أكيد بتقوله
بصوت عالي بدل ما تستورده من مكان غلط وتسيب باج صامت.
"""
import ast
import os
import re
import subprocess
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, 'reconfigure'):
        _s.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STDLIB = {'os', 're', 'json', 'time', 'io', 'math', 'csv', 'uuid', 'hmac', 'hashlib',
          'base64', 'secrets', 'random', 'string', 'logging', 'mimetypes', 'traceback',
          'threading', 'collections', 'itertools', 'functools', 'contextlib', 'copy',
          'subprocess', 'shutil', 'glob', 'socket', 'zipfile', 'tempfile', 'statistics'}
FROM_DATETIME = {'datetime', 'timedelta', 'timezone', 'date'}
FLASK = {'request', 'jsonify', 'Response', 'render_template', 'send_from_directory',
         'send_file', 'redirect', 'url_for', 'abort', 'make_response', 'current_app',
         'stream_with_context', 'session', 'g'}


def core_exports():
    src = open(os.path.join(ROOT, 'core.py'), encoding='utf-8').read()
    names = set()
    for node in ast.parse(src).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for al in node.names:
                names.add(al.asname or al.name.split('.')[0])
    return names


def undefined(path):
    out = subprocess.run([sys.executable, '-m', 'ruff', 'check', '--select', 'F821', path],
                         capture_output=True, cwd=ROOT).stdout.decode('utf-8', 'replace')
    return sorted(set(re.findall(r'Undefined name `([^`]+)`', out)))


def main():
    path = sys.argv[1]
    names = undefined(path)
    if not names:
        print('مفيش أسماء ناقصة ✅')
        return 0
    core = core_exports()
    std, dt, flask, frm_core, unknown = [], [], [], [], []
    for n in names:
        if n in STDLIB:
            std.append(n)
        elif n in FROM_DATETIME:
            dt.append(n)
        elif n in FLASK:
            flask.append(n)
        elif n in core:
            frm_core.append(n)
        else:
            unknown.append(n)

    block = []
    for n in sorted(std):
        block.append('import %s' % n)
    if dt:
        block.append('from datetime import %s' % ', '.join(sorted(dt)))
    if flask:
        block.append('from flask import %s' % ', '.join(sorted(set(flask))))
    if frm_core:
        block.append('from core import %s' % ', '.join(sorted(frm_core)))

    src = open(path, encoding='utf-8').read()
    anchor = "bp = Blueprint("
    i = src.find(anchor)
    if i < 0:
        raise SystemExit('مفيش Blueprint في %s' % path)
    src = src[:i] + '\n'.join(block) + '\n\n' + src[i:]
    open(path, 'w', encoding='utf-8', newline='\n').write(src)
    print('اتضاف: %d استيراد' % len(block))
    if unknown:
        print('⚠️  مالقيتش مصدر للأسماء دي — حلّها بإيدك:', file=sys.stderr)
        for n in unknown:
            print('    ' + n, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
