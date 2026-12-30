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
import math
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


def _prepare(rows):
    """Map sparse CSV/JSON rows. Defaults apply to inserts only."""
    by_name = {}
    for index, row in enumerate(rows, 1):
        columns, _ = _map_headers(row.keys())
        values = {}
        for key, column in columns.items():
            value = row[column]
            if isinstance(value, list) and key in ('amenities', 'image_url'):
                if not all(isinstance(x, str) for x in value):
                    raise ValueError(f'Invalid {key} at row {index}')
                value = '|'.join(value)
            if value is None:
                continue
            if isinstance(value, (bool, list, dict)):
                raise ValueError(f'Invalid {key} at row {index}')
            text = str(value).strip()
            if text:
                values[key] = text
        if 'name' not in values:
            continue
        units = values.get('total_units')
        if units and not units.replace(',', '').isdigit():
            raise ValueError(f'Invalid total_units at row {index}')
        project = _row_to_project(values, {k: k for k in values})
        for price in ('price_from', 'price_to'):
            if price in values and ('-' in values[price] or not math.isfinite(project.get(price, math.nan))):
                raise ValueError(f'Invalid {price} at row {index}')
        key = project['name'].casefold()
        combined = by_name.setdefault(key, {'name': project['name']})
        for field, value in project.items():
            if field == 'name' or (field not in values and field != '_image_url'):
                continue
            if field in combined and combined[field] != value:
                raise ValueError(f'Conflicting project fields at row {index}: {field}')
            combined[field] = value
    if not by_name:
        raise ValueError('No project names in the feed')
    return by_name


def _existing(db, requested):
    # A missing page must never be interpreted as permission to insert again.
    from modules.report_rows import iter_report_rows

    have = {}
    columns = ','.join(('id', 'name', 'images', *_UPDATABLE))
    for row in iter_report_rows(
            lambda: db.table('offplan_projects').select(columns, count='exact'), page_size=500):
        key = (row.get('name') or '').strip().casefold()
        if key in requested:
            if key in have:
                raise ValueError('Multiple existing projects have the same name')
            have[key] = row
    return have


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

    try:
        incoming = _prepare(rows)
    except (TypeError, ValueError, OverflowError) as exc:
        print('تعذّر التحقق من صفوف المصدر: %s' % str(exc)[:120])
        _alert('مزامنة المشاريع فشلت', 'بيانات المصدر غير صالحة')
        return 1
    print('  المصدر  : %d صف · %d مشروع صالح' % (len(rows), len(incoming)))

    from app import db
    try:
        have = _existing(db, incoming)
    except Exception as e:
        print('\033[31m✗ مقدرناش نقرا الموجود: %s\033[0m' % str(e)[:120])
        return 1
    print('  مطابق   : %d مشروع' % len(have))
    print()

    added = updated = same = failed = 0
    dev_cache = {}
    for key, p in incoming.items():
        raw_images = p.pop('_image_url', '')
        old = have.get(key)
        images = []
        if raw_images and not args.dry_run:
            images, _, errors = _download_images(p['name'], raw_images)
            if errors or not images:
                failed += 1
                print('  ⚠ تعذّر تنزيل بعض صور المشروع')
                if not images:
                    continue
        if old:
            delta = _changed(old, p)
            if images:
                saved = old.get('images') or []
                if not isinstance(saved, list):
                    failed += 1
                    print('  ⚠ تنسيق الصور الحالي غير معروف')
                    continue
                merged = list(saved)
                for path in images:
                    if path not in merged:
                        merged.append(path)
                if merged != saved:
                    delta['images'] = merged
            elif raw_images and args.dry_run:
                # Preview only: do not download or print external URLs.
                delta['images'] = 'pending comparison'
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
        p = {'city': 'Dubai', 'total_units': 0, 'status': 'upcoming', 'amenities': [], **p}
        if images:
            p['images'] = list(dict.fromkeys(images))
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
