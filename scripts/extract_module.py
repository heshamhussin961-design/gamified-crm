#!/usr/bin/env python3
"""
أداة استخراج وحدة من app.py إلى modules/<name>.py كـ Flask Blueprint.

بتشيل الأقسام المطلوبة من app.py، وتحطها في ملف وحدة، وتحوّل
@app.route إلى @bp.route، وتستورد اللي محتاجاه من core.

الاستخدام:
    python scripts/extract_module.py accounting "EXPENSES & ACCOUNTING" "REVENUES" ...

مبدأ مهم: **مفيش تغيير في السلوك** — نفس المسارات ونفس الردود.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / 'app.py'


def section_ranges(lines: list[str]) -> list[tuple[int, int, str]]:
    """يرجّع (بداية, نهاية, اسم) لكل قسم معلَّم ببانر ====."""
    marks = []
    for i, ln in enumerate(lines):
        m = re.match(r'#\s*={4,}\s*(.+?)\s*={4,}', ln)
        if m:
            marks.append((i, m.group(1).strip()))
    out = []
    for j, (start, name) in enumerate(marks):
        end = marks[j + 1][0] if j + 1 < len(marks) else len(lines)
        out.append((start, end, name))
    return out


def extract(module_name: str, wanted_prefixes: list[str]) -> None:
    lines = APP.read_text(encoding='utf-8').split('\n')
    sections = section_ranges(lines)

    picked = [
        (s, e, n) for (s, e, n) in sections
        if any(n.startswith(p) for p in wanted_prefixes)
    ]
    if not picked:
        sys.exit(f'❌ مفيش أقسام مطابقة لـ {wanted_prefixes}')

    covered: set[int] = set()
    for s, e, _ in picked:
        covered |= set(range(s, e))

    body = '\n'.join('\n'.join(lines[s:e]) for s, e, _ in picked)
    remaining = [ln for i, ln in enumerate(lines) if i not in covered]

    # @app.route → @bp.route  (وكذلك errorhandler لو وُجد — نتركه لو موجود)
    body = body.replace('@app.route(', '@bp.route(')

    # الأسماء المطلوبة من core
    core_names = [
        n for n in [
            'db', 'supabase', 'supabase_auth', 'success_response', 'error_response',
            'require_auth', 'check_role', 'audit_log', 'rate_limit', 'cached_response',
        ]
        if re.search(r'(?<![\w.])' + n + r'\b', body)
    ]

    # استيرادات قياسية حسب الاستخدام
    std = []
    if re.search(r'(?<![\w.])datetime\b', body):
        std.append('from datetime import datetime')
    if re.search(r'(?<![\w.])timedelta\b', body):
        std.append('from datetime import timedelta')
    if re.search(r'(?<![\w.])date\b(?!time)', body):
        std.append('from datetime import date')
    for mod in ['os', 're', 'json', 'io', 'contextlib', 'logging', 'threading', 'time', 'secrets', 'math']:
        if re.search(r'(?<![\w.])' + mod + r'\.', body):
            std.append(f'import {mod}')
    flask_bits = [b for b in ['request', 'jsonify', 'Response', 'render_template', 'send_file']
                  if re.search(r'(?<![\w.])' + b + r'\b', body)]

    header = [
        '"""',
        f'modules/{module_name}.py — اتفصلت من app.py.',
        '',
        'الأقسام المنقولة:',
        *[f'  • {n}' for _, _, n in picked],
        '',
        'مفيش أي تغيير في السلوك — نفس المسارات ونفس الردود.',
        '"""',
        '',
        *sorted(set(std)),
        '',
        'from flask import Blueprint' + (', ' + ', '.join(sorted(flask_bits)) if flask_bits else ''),
        '',
        'from core import (',
        *[f'    {n},' for n in core_names],
        ')',
        '',
        f"bp = Blueprint('{module_name}', __name__)",
        '',
        '',
    ]

    mod_dir = ROOT / 'modules'
    mod_dir.mkdir(exist_ok=True)
    init = mod_dir / '__init__.py'
    if not init.exists():
        init.write_text('"""وحدات AlSaeb CRM — كل وحدة Blueprint بمجالها."""\n', encoding='utf-8')

    (mod_dir / f'{module_name}.py').write_text(
        '\n'.join(header) + body.strip() + '\n', encoding='utf-8')
    APP.write_text('\n'.join(remaining), encoding='utf-8')

    moved = sum(e - s for s, e, _ in picked)
    routes = body.count('@bp.route')
    print(f'✅ modules/{module_name}.py — {moved} سطر · {routes} مسار · {len(picked)} قسم')
    print(f'   الأقسام: {", ".join(n[:38] for _, _, n in picked)}')


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit('الاستخدام: extract_module.py <اسم_الوحدة> <بادئة_قسم> [...]')
    extract(sys.argv[1], sys.argv[2:])
