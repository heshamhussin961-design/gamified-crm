#!/usr/bin/env python3
"""
فحص انحراف قاعدة البيانات (schema drift).

بيقرأ كل الأعمدة المستخدمة في app.py في استعلامات select/insert/update/eq
وبيقارنها بالأعمدة الموجودة في schema_local.sql، وبيطلع تقرير بالناقص.

الاستخدام:
    python scripts/audit_schema.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / 'app.py'
SCHEMA = ROOT / 'schema_local.sql'

# أعمدة PostgREST الخاصة أو علاقات (مش أعمدة فعلية)
IGNORE = {'count', 'id', '*'}


def schema_columns() -> dict[str, set[str]]:
    """يستخرج {table: {columns}} من ملف الـ schema."""
    sql = SCHEMA.read_text(encoding='utf-8', errors='ignore')
    tables: dict[str, set[str]] = {}

    # CREATE TABLE ... ( ... )
    for m in re.finditer(
        r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?["`]?(\w+)["`]?\s*\((.*?)\n\s*\)\s*;',
        sql, re.S | re.I,
    ):
        table, body = m.group(1).lower(), m.group(2)
        cols = tables.setdefault(table, set())
        for line in body.split('\n'):
            line = line.strip().rstrip(',')
            if not line or line.startswith('--'):
                continue
            if re.match(r'(PRIMARY|FOREIGN|UNIQUE|CHECK|CONSTRAINT|EXCLUDE)\b', line, re.I):
                continue
            cm = re.match(r'["`]?(\w+)["`]?\s+', line)
            if cm:
                cols.add(cm.group(1).lower())

    # ALTER TABLE x ADD COLUMN [IF NOT EXISTS] y
    for m in re.finditer(
        r'ALTER\s+TABLE\s+(?:ONLY\s+)?["`]?(\w+)["`]?\s+ADD\s+COLUMN\s+(?:IF\s+NOT\s+EXISTS\s+)?["`]?(\w+)["`]?',
        sql, re.I,
    ):
        tables.setdefault(m.group(1).lower(), set()).add(m.group(2).lower())

    return tables


def code_usage() -> dict[str, set[str]]:
    """يستخرج {table: {columns}} من استعلامات الكود."""
    code = APP.read_text(encoding='utf-8', errors='ignore')
    used: dict[str, set[str]] = {}

    # db.table('x').select('a, b, rel(c)')  /  .insert({...}) / .update({...})
    for m in re.finditer(r"\.table\(\s*'(\w+)'\s*\)((?:.|\n){0,600}?)\.execute\(\)", code):
        table, chain = m.group(1).lower(), m.group(2)
        cols = used.setdefault(table, set())

        # select('...')
        for sm in re.finditer(r"\.select\(\s*((?:'[^']*'\s*)+)", chain):
            raw = ' '.join(re.findall(r"'([^']*)'", sm.group(1)))
            # نشيل العلاقات: rel(a, b)  و aliases: x:tbl!fk(...)
            raw = re.sub(r'\w+\s*:\s*\w+![\w]+\([^)]*\)', ' ', raw)
            raw = re.sub(r'\w+\s*\([^)]*\)', ' ', raw)
            for part in raw.split(','):
                c = part.strip().strip('"').split('.')[0].strip()
                if c and re.fullmatch(r'\w+', c) and c not in IGNORE:
                    cols.add(c.lower())

        # .eq('col', ...) / .neq / .gte / .lte / .gt / .lt / .ilike / .like / .is_ / .in_
        for fm in re.finditer(
            r"\.(?:eq|neq|gte|lte|gt|lt|ilike|like|is_|in_|not_\.in_|order)\(\s*'(\w+)'", chain
        ):
            c = fm.group(1).lower()
            if c not in IGNORE:
                cols.add(c)

        # .insert({...}) / .update({...}) — المفاتيح على المستوى الأول فقط
        # (المفاتيح المتداخلة جوه details/metadata هي JSONB مش أعمدة)
        for im in re.finditer(r"\.(?:insert|update|upsert)\(\s*\{", chain):
            start = im.end() - 1          # عند '{'
            depth, i = 0, start
            while i < len(chain):
                ch = chain[i]
                if ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth == 0:
                        break
                elif ch == "'" and depth == 1:
                    # مفتاح على المستوى الأول؟
                    km = re.match(r"'(\w+)'\s*:", chain[i:])
                    if km:
                        c = km.group(1).lower()
                        if c not in IGNORE:
                            cols.add(c)
                        i += km.end() - 1
                i += 1

    return used


def main() -> int:
    schema = schema_columns()
    used = code_usage()

    print('=' * 68)
    print('فحص انحراف قاعدة البيانات — أعمدة مستخدمة في الكود ومش في الـ schema')
    print('=' * 68)
    print(f'جداول في الـ schema : {len(schema)}')
    print(f'جداول مستخدمة في الكود: {len(used)}')
    print()

    missing_tables: list[str] = []
    problems: dict[str, list[str]] = {}

    for table, cols in sorted(used.items()):
        if table not in schema:
            missing_tables.append(table)
            continue
        miss = sorted(c for c in cols if c not in schema[table])
        if miss:
            problems[table] = miss

    if missing_tables:
        print('⚠️  جداول مستخدمة في الكود ومش موجودة في schema_local.sql:')
        for t in sorted(missing_tables):
            print(f'   • {t}')
        print()

    if problems:
        print('❌ أعمدة ناقصة (الكود بيستخدمها والـ schema مفيهاش):')
        for t, cols in sorted(problems.items()):
            print(f'\n   جدول {t}:')
            for c in cols:
                print(f'      • {c}')
        print()
        print('   الإصلاح المقترح (SQL):')
        print('   ' + '-' * 60)
        for t, cols in sorted(problems.items()):
            for c in cols:
                print(f"   DO $$ BEGIN ALTER TABLE {t} ADD COLUMN {c} TEXT; "
                      f'EXCEPTION WHEN duplicate_column THEN NULL; END $$;')
    else:
        print('✅ مفيش أعمدة ناقصة — الكود والـ schema متطابقين.')

    print()
    print('=' * 68)
    return 1 if problems or missing_tables else 0


if __name__ == '__main__':
    sys.exit(main())
