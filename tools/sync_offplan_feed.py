#!/usr/bin/env python3
"""
مزامنة مشاريع الأوف بلان من مصدر خارجي — تلقائيًا كل يوم.

⚠️ الفرق عن `import_offplan_csv.py`
──────────────────────────────────
المستورد ده **مرة واحدة**: بيضيف الجديد وبيتخطّى اللي موجود.

والمزامنة بتشتغل **كل يوم من غير ما حد يلمسها**، وبتعمل حاجة
المستورد مابيعملهاش: **بتحدّث اللي موجود**.

وده مش تفصيلة — أسعار الأوف بلان بتتغيّر، والوحدات بتتباع،
وتواريخ التسليم بتتأجّل. مصدر بيضيف الجديد وبس معناه إن مشاريعك
بتتقادم من غير ما حد ياخد باله، والبوت يقول للعميل سعر السنة
اللي فاتت.

⚠️ **المصدر مش متحدّد عن قصد.** الأنبوبة دي شغّالة مع أي حاجة
بترجّع CSV أو JSON:

    • شيت على Google Drive المطوّر بيحدّثه   (مجانًا)
    • رابط ملف من المطوّر مباشرة              (مجانًا)
    • Reelly API                              (لما تشترك)
    • أي مجمّع تاني

يعني الأنبوبة بتتبني دلوقتي والمصدر بيتوصّل بعدين — سطر واحد في
`.env`.

⚠️ **مابيمسحش أبدًا.** لو المصدر رجع ناقص (عطل عندهم، ملف اتقص
في النص)، مشاريعك مابتتشالش. المزامنة بتضيف وتحدّث بس.

الإعداد:
    OFFPLAN_FEED_URL=https://.../projects.csv

التشغيل:
    python tools/sync_offplan_feed.py --dry-run
    python tools/sync_offplan_feed.py
    python tools/sync_offplan_feed.py --url https://.../x.csv
"""
import argparse
import csv
import io
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)
sys.path.insert(0, os.path.join(_ROOT, 'tools'))

# ⚠️ إعادة استخدام مقصودة: نفس خريطة الأعمدة، ونفس تنزيل الصور
# بحراسته (رفض العناوين الداخلية · سقف الحجم · فحص نوع الملف)،
# ونفس الربط بالمطوّر. نسخة تانية من المنطق ده معناها إن إصلاح
# في واحدة مايوصلش للتانية.
from import_offplan_csv import (  # noqa: E402
    _download_images,
    _link_developer,
    _map_headers,
    _row_to_project,
    _safe_url,
)

# الحقول اللي بتتحدّث لو اتغيّرت في المصدر. `name` مش فيهم —
# ده المفتاح اللي بنطابق بيه.
_UPDATABLE = ('developer', 'location', 'city', 'handover_date',
              'price_from', 'price_to', 'total_units', 'status',
              'description', 'amenities', 'brochure_url')

_MAX_FEED_BYTES = 20 * 1024 * 1024


def _fetch(url):
    """يجيب الملف من المصدر. بيرجّع (نص, خطأ)."""
    import urllib.request
    bad = _safe_url(url)
    if bad:
        return None, bad
    try:
        req = urllib.request.Request(
            url, headers={'User-Agent': 'AlSaebCRM-FeedSync/1.0'})
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read(_MAX_FEED_BYTES + 1)
        if len(raw) > _MAX_FEED_BYTES:
            return None, 'الملف أكبر من %dMB' % (_MAX_FEED_BYTES // 1048576)
        return raw.decode('utf-8-sig', errors='replace'), None
    except Exception as e:
        # ⚠️ بيتطبع **وبيترجّع**. اللي بينده بيحوّله لإنذار على
        # ديسكورد، بس المهمة المجدولة بتكتب في لوج كمان — ومن غير
        # السطر ده، فشل المصدر بيبان في الإنذار وبس، واللي بيفتح
        # اللوج مايعرفش السبب.
        print('  \033[31mالمصدر مش راد: %s\033[0m' % str(e)[:120])
        return None, str(e)[:150]


def _parse(text):
    """CSV ولا JSON — بيتحدد من المحتوى مش من امتداد الرابط."""
    head = text.lstrip()[:1]
    if head in ('[', '{'):
        data = json.loads(text)
        rows = data if isinstance(data, list) else (
            data.get('projects') or data.get('data') or data.get('results') or [])
        return [{k: ('' if v is None else v) for k, v in r.items()}
                for r in rows if isinstance(r, dict)]
    return list(csv.DictReader(io.StringIO(text)))


def _changed(old, new):
    """الحقول اللي فعلاً اتغيّرت — عشان مانكتبش من غير داعي."""
    out = {}
    for k in _UPDATABLE:
        if k not in new:
            continue
        a, b = old.get(k), new[k]
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            if abs(float(a) - float(b)) > 0.01:
                out[k] = b
        elif str(a or '') != str(b or ''):
            out[k] = b
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', default=os.getenv('OFFPLAN_FEED_URL', ''))
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    print('\033[1mمزامنة مشاريع الأوف بلان\033[0m')
    print('\033[2m' + '─' * 64 + '\033[0m')

    if not args.url:
        # ⚠️ مفيش مصدر = وضع صالح مش عطل. الأنبوبة متبنية والمصدر
        # لسه مااتوصلش — المهمة المجدولة لازم تخرج بهدوء مش بخطأ
        # كل يوم في اللوج.
        print('  \033[2mمفيش مصدر متظبط (OFFPLAN_FEED_URL) — مفيش حاجة تتعمل.\033[0m')
        return 0

    text, err = _fetch(args.url)
    if err:
        print('\033[31m✗ مقدرناش نجيب الملف: %s\033[0m' % err)
        _alert('مزامنة المشاريع فشلت', 'المصدر مش راد: %s' % err)
        return 1

    try:
        rows = _parse(text)
    except Exception as e:
        print('\033[31m✗ الملف مش مقروء: %s\033[0m' % str(e)[:120])
        _alert('مزامنة المشاريع فشلت', 'الملف مش مقروء: %s' % str(e)[:150])
        return 1

    if not rows:
        print('  \033[33m⚠ المصدر رجع فاضي — مش هنلمس أي مشروع.\033[0m')
        return 0

    cmap, _unknown = _map_headers(rows[0].keys())
    if 'name' not in cmap:
        print('\033[31m✗ مفيش عمود لاسم المشروع في المصدر.\033[0m')
        _alert('مزامنة المشاريع فشلت', 'مفيش عمود اسم في الملف')
        return 1

    incoming = [p for p in (_row_to_project(r, cmap) for r in rows) if p]
    print('  المصدر  : %d صف · %d مشروع صالح' % (len(rows), len(incoming)))

    from app import db
    try:
        cur = db.table('offplan_projects').select('*').limit(5000).execute()
        have = {(r.get('name') or '').strip().lower(): r for r in (cur.data or [])}
    except Exception as e:
        print('\033[31m✗ مقدرناش نقرا الموجود: %s\033[0m' % str(e)[:120])
        return 1
    print('  عندنا   : %d مشروع' % len(have))
    print()

    added = updated = same = failed = 0
    dev_cache = {}
    for p in incoming:
        raw_images = p.pop('_image_url', '')
        key = p['name'].strip().lower()
        old = have.get(key)

        if old:
            delta = _changed(old, p)
            if not delta:
                same += 1
                continue
            if args.dry_run:
                print('  \033[33m~\033[0m %s  \033[2m%s\033[0m'
                      % (p['name'], ' · '.join('%s→%s' % (k, v) for k, v in delta.items())[:90]))
                updated += 1
                continue
            try:
                db.table('offplan_projects').update(delta).eq('id', old['id']).execute()
                print('  \033[33m~\033[0m %s  \033[2m%s\033[0m'
                      % (p['name'], ' · '.join(delta)[:70]))
                updated += 1
            except Exception as e:
                failed += 1
                print('  \033[31m✗ %s — %s\033[0m' % (p['name'], str(e)[:80]))
            continue

        # ── مشروع جديد ──
        if args.dry_run:
            print('  \033[32m+\033[0m %s' % p['name'])
            added += 1
            continue
        if raw_images:
            paths, _ok, _f = _download_images(p['name'], raw_images)
            if paths:
                p['images'] = paths
        if p.get('developer'):
            _link_developer(db, p['developer'], dev_cache)
        try:
            db.table('offplan_projects').insert(p).execute()
            print('  \033[32m+\033[0m %s' % p['name'])
            added += 1
        except Exception as e:
            failed += 1
            print('  \033[31m✗ %s — %s\033[0m' % (p['name'], str(e)[:80]))

    print()
    print('\033[2m' + '─' * 64 + '\033[0m')
    print('  \033[1mجديد: %d  ·  اتحدّث: %d  ·  زي ما هو: %d  ·  فشل: %d\033[0m'
          % (added, updated, same, failed))

    # ⚠️ الإشعار **بس لو فيه تغيير**. مزامنة بتبعت كل يوم «مفيش
    # جديد» بتتكتم بعد أسبوع، وساعتها اليوم اللي فيه ٥ مشاريع
    # جديدة مايوصلش.
    if not args.dry_run and (added or updated or failed):
        _alert('مشاريع الأوف بلان اتحدّثت',
               'جديد: %d · اتحدّث: %d · فشل: %d' % (added, updated, failed))
    if args.dry_run:
        print('  \033[2mده عرض بس — شيل --dry-run عشان يتنفّذ.\033[0m')
    return 0 if failed == 0 else 1


def _alert(title, body):
    try:
        import alerting
        alerting.send(title, body, key='offplan_sync')
    except Exception as e:
        print('  \033[2m(الإنذار مااتبعتش: %s)\033[0m' % str(e)[:60])


if __name__ == '__main__':
    sys.exit(main())
