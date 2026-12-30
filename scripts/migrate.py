#!/usr/bin/env python3
"""
مشغّل المايجريشن — يعرف إيه اللي اتطبّق وإيه اللي لأ.

⚠️ **المشكلة اللي بيحلّها.** المايجريشن كان ٤٠ ملف SQL في مجلد
واحد، من غير ترتيب ولا سجل. النشر يدوي (`git push` → `deploy.sh`
→ تشغّل الـSQL بإيدك)، فالطريقة الوحيدة اللي تعرف بيها إيه اللي
اتنفّذ على السيرفر كانت **إنك تفتكر**. ودي مش طريقة.

النتيجة العملية كانت واحدة من اتنين: يا إما تعيد تشغيل ملف
اتشغّل قبل كده (معظمهم `IF NOT EXISTS` فبيعدّي بالسلامة — بس مش
كلهم)، يا إما تنسى ملف خالص وتكتشف بعد أسبوع إن عمود ناقص على
السيرفر بس موجود عندك.

الأداة دي بتعمل تلات حاجات:

  1. جدول `schema_migrations` بيسجّل اسم كل ملف اتطبّق ووقته.
  2. **بصمة (checksum)** لكل ملف — لو ملف اتعدّل بعد ما اتطبّق،
     الأداة بتقف وتقولك، مابتعدّيش في صمت.
  3. كل ملف بيتنفّذ في معاملة (transaction) لوحده — يا يتم كامل
     يا مايتمش، ومايسيبش القاعدة في النص.

## الاستخدام

    python scripts/migrate.py --status      # إيه المطبّق وإيه المستنّي
    python scripts/migrate.py --dry-run     # يقولك هيشغّل إيه من غير ما يشغّل
    python scripts/migrate.py               # طبّق المستنّي
    python scripts/migrate.py --baseline    # سجّل كل الملفات كـ«مطبّقة» من غير تشغيل

⚠️ **`--baseline` بتتشغّل مرة واحدة بس، على السيرفر الشغّال دلوقتي.**
الـ٤٠ ملف الموجودين اتطبّقوا بالفعل على الإنتاج على مدار شهور.
لو شغّلت الأداة من غير baseline على قاعدة شغّالة، هتحاول تعيد
تشغيلهم كلهم من الأول. فعلى السيرفر الحالي: `--baseline` الأول،
وبعد كده أي ملف جديد بيتطبّق عادي.

على قاعدة **فاضية** (تطوير أو سيرفر جديد) شغّل `schema_local.sql`
الأول، وبعدين `--baseline`، وبعدين المايجريشن الجديد بس.

## تسمية الملفات الجديدة

ابدأ باسم الملف بالتاريخ: `2026_09_08_وصف_قصير.sql`. الترتيب
أبجدي، فالتاريخ في الأول بيخلّي الترتيب الزمني والأبجدي نفس
الحاجة. الملفات القديمة من غير تاريخ بتتنفّذ بعد المؤرَّخة.
"""

import argparse
import hashlib
import logging
import os
import re
import sys

logger = logging.getLogger('migrate')

MIGRATIONS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'migrations')

# الملفات دي مش مايجريشن — أدوات فحص وإصلاح بتتشغّل بإيدك وقت
# اللزوم. ضمّها للتطبيق التلقائي يعني إنك بتشغّل إصلاح طارئ على
# كل نشر.
SKIP = {
    'verify_schema.sql',      # بيقرا بس — بيتأكد إن الأعمدة موجودة
    'schema_repair.sql',      # إصلاح يدوي وقت الطوارئ
    'wa_investigation.sql',   # استعلامات تحقيق مؤقتة
}

_DATED = re.compile(r'^\d{4}_\d{2}_\d{2}_')


def _dsn():
    dsn = os.getenv('LOCAL_PG_DSN')
    if not dsn:
        sys.exit('LOCAL_PG_DSN مش متظبّط — حطّه في .env أو في البيئة')
    return dsn


def _connect():
    try:
        import psycopg2
    except ImportError:
        logger.error('psycopg2 مش متسطّب', exc_info=True)
        sys.exit('psycopg2 مش متسطّب — pip install -r requirements.txt')
    return psycopg2.connect(_dsn())


def _checksum(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


# Only statement boundaries matter. SQL in a quoted function body, string,
# identifier, or comment is opaque and must remain byte-for-byte intact.
_TOKEN = re.compile(
    r"--[^\r\n]*|/\*|[Ee]'(?:[^'\\]|\\.|'')*'|'(?:[^']|'')*'"
    r'|"(?:[^"]|"")*"|\$(?:[^\W\d]\w*)?\$|[^\W\d][\w$]*|\S', re.S)
_COMMENT_EDGE = re.compile(r'/\*|\*/')


def _sql_tokens(sql):
    i = 0
    while match := _TOKEN.search(sql, i):
        token, i = match.group(), match.end()
        if token.startswith('--'):
            continue
        if token == '/*':
            depth = 1
            while depth:
                edge = _COMMENT_EDGE.search(sql, i)
                if not edge:
                    raise ValueError('Unterminated SQL comment')
                i = edge.end()
                depth += 1 if edge.group() == '/*' else -1
            continue
        if token.startswith('$') and len(token) > 1:
            close = sql.find(token, i)
            if close < 0:
                raise ValueError('Unterminated SQL body')
            i = close + len(token)
        elif token in ("'", '"'):
            raise ValueError('Unterminated SQL literal')
        yield match.start(), token.upper()


def _migration_sql(sql):
    """Remove one legacy BEGIN/COMMIT pair. The runner owns the only commit.

    Some older files have extra DDL after COMMIT. Keep that DDL inside the
    same transaction. Reject other transaction layouts before executing SQL.
    """
    commands = []
    first = []
    for pos, token in _sql_tokens(sql):
        if token == ';':
            if first:
                commands.append((first, pos + 1))
                first = []
        elif len(first) < 2:
            first.append((pos, token))
    if first:
        commands.append((first, len(sql)))
    controls = []
    for head, end in commands:
        start, word = head[0]
        if word in ('BEGIN', 'COMMIT') and len(head) == 1:
            controls.append((word, start, end))
        elif (word in ('BEGIN', 'COMMIT', 'END', 'ROLLBACK', 'ABORT', 'START', 'SAVEPOINT', 'RELEASE')
              or (word == 'PREPARE' and len(head) > 1 and head[1][1] == 'TRANSACTION')):
            raise ValueError('Unsupported transaction command in migration')
    if not controls:
        return sql
    if [item[0] for item in controls] != ['BEGIN', 'COMMIT']:
        raise ValueError('Expected a single BEGIN/COMMIT wrapper')
    (_, a, b), (_, c, d) = controls
    return sql[:a] + sql[b:c] + sql[d:]


def discover():
    """كل ملفات المايجريشن بالترتيب: المؤرَّخة الأول، وبعدين الباقي أبجديًا."""
    if not os.path.isdir(MIGRATIONS_DIR):
        sys.exit(f'مجلد المايجريشن مش موجود: {MIGRATIONS_DIR}')
    names = [n for n in os.listdir(MIGRATIONS_DIR)
             if n.endswith('.sql') and n not in SKIP]
    # (0, name) للمؤرَّخة و(1, name) للباقي — فالمؤرَّخة بتيجي الأول
    return sorted(names, key=lambda n: (0 if _DATED.match(n) else 1, n))


def ensure_table(cur):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            filename    text PRIMARY KEY,
            checksum    text NOT NULL,
            applied_at  timestamptz NOT NULL DEFAULT now(),
            applied_by  text
        )
    """)


def applied_map(cur):
    cur.execute('SELECT filename, checksum FROM schema_migrations')
    return dict(cur.fetchall())


def cmd_status(conn):
    cur = conn.cursor()
    ensure_table(cur)
    conn.commit()
    done = applied_map(cur)
    files = discover()
    pending, changed = [], []
    for name in files:
        path = os.path.join(MIGRATIONS_DIR, name)
        if name not in done:
            pending.append(name)
        elif done[name] != _checksum(path):
            changed.append(name)

    print(f'\nالمجلد: {len(files)} ملف · المطبّق: {len(done)} · المستنّي: {len(pending)}')
    if changed:
        print('\n⚠️  ملفات اتعدّلت بعد ما اتطبّقت — الفرق ده مش هيتنفّذ لوحده:')
        for n in changed:
            print(f'    {n}')
    if pending:
        print('\nمستنّي التطبيق:')
        for n in pending:
            print(f'    {n}')
    else:
        print('\n✅ مفيش حاجة مستنّية.')
    return 1 if changed else 0


def cmd_baseline(conn):
    cur = conn.cursor()
    ensure_table(cur)
    done = applied_map(cur)
    files = [n for n in discover() if n not in done]
    if not files:
        print('كل الملفات متسجّلة بالفعل — مفيش حاجة تتعمل.')
        return 0
    for name in files:
        cur.execute(
            'INSERT INTO schema_migrations (filename, checksum, applied_by) '
            'VALUES (%s, %s, %s) ON CONFLICT (filename) DO NOTHING',
            (name, _checksum(os.path.join(MIGRATIONS_DIR, name)), 'baseline'))
    conn.commit()
    print(f'✅ اتسجّل {len(files)} ملف كـ«مطبّق» من غير تشغيل.')
    print('   أي ملف جديد من دلوقتي هيتطبّق عادي.')
    return 0


def cmd_apply(conn, dry_run=False):
    if getattr(conn, 'autocommit', False):
        logger.error('Migration runner requires a transactional connection')
        return 1
    cur = conn.cursor()
    ensure_table(cur)
    conn.commit()
    done = applied_map(cur)

    # بصمة اتغيّرت = ملف اتعدّل بعد ما اتطبّق. بنقف.
    for name, old in done.items():
        path = os.path.join(MIGRATIONS_DIR, name)
        if os.path.exists(path) and _checksum(path) != old:
            print(f'❌ «{name}» اتعدّل بعد ما اتطبّق.')
            print('   المايجريشن المطبّق مايتعدّلش — اعمل ملف جديد بالفرق.')
            print('   (لو التعديل مقصود وآمن: امسح السطر من schema_migrations)')
            return 1

    pending = [n for n in discover() if n not in done]
    if not pending:
        print('✅ مفيش حاجة مستنّية.')
        return 0

    if dry_run:
        print(f'هيتطبّق {len(pending)} ملف بالترتيب ده:')
        for n in pending:
            print(f'    {n}')
        print('\n(dry-run — مااتنفّذش أي حاجة)')
        return 0

    who = os.getenv('USER') or os.getenv('USERNAME') or 'unknown'
    for name in pending:
        path = os.path.join(MIGRATIONS_DIR, name)
        print(f'  ▶ {name} ... ', end='', flush=True)
        try:
            with open(path, 'rb') as f:
                raw = f.read()
            checksum = hashlib.sha256(raw).hexdigest()
            sql = _migration_sql(raw.decode('utf-8-sig').replace('\r\n', '\n'))
            cur.execute(sql)
            cur.execute(
                'INSERT INTO schema_migrations (filename, checksum, applied_by) '
                'VALUES (%s, %s, %s)', (name, checksum, who))
            conn.commit()
            print('تمام')
        except Exception as e:
            conn.rollback()
            logger.error('فشل تطبيق المايجريشن %s', name, exc_info=True)
            print('فشل')
            print(f'\n❌ وقف عند «{name}» — القاعدة اترجّعت لحالتها قبل الملف ده.')
            print(f'   {e}')
            print('   الملفات اللي قبله اتطبّقت واتسجّلت، فبعد ما تصلّح')
            print('   شغّل الأداة تاني وهتكمّل من هنا.')
            return 1
    print(f'\n✅ اتطبّق {len(pending)} ملف.')
    _reload_postgrest(conn)
    return 0


def _reload_postgrest(conn):
    """يقول لـPostgREST يقرا السكيما من أول وجديد.

    ⚠️⚠️ **الخطوة دي مش تفصيلة — نسيانها بيكسر النظام في صمت.**

    PostgREST بيحتفظ بنسخة من السكيما في الذاكرة. جدول جديد بيتعمل
    في Postgres **مايظهرش** ليه لحد ما يتقاله. لحد ساعتها بيرجّع
    **404** على الجدول — نفس رد «الجدول مش موجود».

    اتقاس على الإنتاج يوم ١٠ سبتمبر ٢٠٢٦: هجرة `agent_runs` اتطبّقت
    من يوم، والجدول موجود في القاعدة، وPostgREST بيرجّع 404. النتيجة:

      • جدول قياس الوكيل فاضي تمامًا — صفر صف
      • والقراءة دي اتفسّرت غلط: «محدش بيستخدم الوكيل»
      • والحقيقة إن التسجيل نفسه هو اللي كان مكسور

    قراءة غلط أخطر من عطل واضح: بتاخدك تشتغل على مشكلة مش موجودة
    (التبنّي) وتسيب المشكلة الحقيقية.

    `NOTIFY` أنضف من إعادة تشغيل الحاوية: مفيش انقطاع خدمة، وبيشتغل
    من نفس الاتصال اللي طبّق الهجرة. لو فشل، الرسالة بتقول الخطوة
    اليدوية بالنص بدل ما تسيب النظام في وضع مكسور من غير ما حد يعرف.
    """
    try:
        with conn.cursor() as cur:
            cur.execute("NOTIFY pgrst, 'reload schema'")
        conn.commit()
        print('🔄 PostgREST اتقاله يحدّث السكيما.')
    except Exception as e:
        logger.warning('فشل إشعار PostgREST: %s', e)
        print('\n⚠️  مقدرناش نقول لـPostgREST يحدّث السكيما.')
        print('   **شغّل ده بإيدك دلوقتي**، وإلا أي جدول جديد هيرجّع 404:')
        print('       docker restart alsaeb-postgrest')


def main():
    ap = argparse.ArgumentParser(description='مشغّل مايجريشن AlSaeb CRM')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--status', action='store_true', help='اعرض المطبّق والمستنّي')
    g.add_argument('--dry-run', action='store_true', help='اعرض اللي هيتشغّل من غير تشغيل')
    g.add_argument('--baseline', action='store_true',
                   help='سجّل الملفات الحالية كمطبّقة من غير تشغيل (مرة واحدة)')
    args = ap.parse_args()

    conn = _connect()
    try:
        if args.status:
            return cmd_status(conn)
        if args.baseline:
            return cmd_baseline(conn)
        return cmd_apply(conn, dry_run=args.dry_run)
    finally:
        conn.close()


if __name__ == '__main__':
    sys.exit(main())
