#!/usr/bin/env python3
"""
استيراد مشاريع الأوف بلان من ملف CSV.

⚠️ ليه الأداة دي موجودة
──────────────────────
جدول `offplan_projects` **فاضي تمامًا** (صفر صف)، و`listings` فيه
**٣ وحدات بس**. يعني لما العميل يسأل البوت «عندكم إيه؟» مفيش حاجة
يقولها — وده مش عطل في البوت، ده مخزون فاضي.

المستورد الموجود (`import_offplan.py`) بيتوقّع ملف JSON بصيغة مصدر
بعينه، وعمره ما اشتغل.

الأداة دي بتاخد **CSV عادي** — الشكل اللي المطوّرين بيبعتوه
للوسطاء (إيمار · سماناا · بن غاطي · ريبورتاج) واللي أي إكسل
بيصدّره.

الأعمدة بتتفهم بالعربي وبالإنجليزي، والناقص منها بيتساب فاضي —
مشروع بنص بياناته أحسن من مشروع مش موجود.

⚠️ **مابيكررش**: المشروع بيتعرف باسمه، واللي موجود بيتخطّى. تقدر
تشغّلها كذا مرة على نفس الملف من غير ما تتخض.

التشغيل:
    python tools/import_offplan_csv.py --file projects.csv --dry-run
    python tools/import_offplan_csv.py --file projects.csv
    python tools/import_offplan_csv.py --template          # يطلّع ملف نموذج
"""
import argparse
import csv
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ⚠️ الأسامي بالعربي والإنجليزي عن قصد. الملف الجاي من المطوّر
# إنجليزي، واللي الفريق بيكتبه بإيده عربي — والاتنين لازم يشتغلوا
# من غير ما حد يعيد تسمية أعمدة.
ALIASES = {
    'name':          ('name', 'project', 'project_name', 'اسم المشروع', 'المشروع', 'الاسم'),
    'developer':     ('developer', 'dev', 'المطور', 'المطوّر', 'شركة التطوير'),
    'location':      ('location', 'area', 'district', 'المنطقة', 'الموقع', 'الحي'),
    'city':          ('city', 'emirate', 'المدينة', 'الإمارة'),
    'handover_date': ('handover_date', 'handover', 'delivery', 'completion',
                      'التسليم', 'تاريخ التسليم'),
    'price_from':    ('price_from', 'price_min', 'starting_price', 'from',
                      'السعر من', 'أقل سعر', 'يبدأ من'),
    'price_to':      ('price_to', 'price_max', 'to', 'السعر إلى', 'أعلى سعر'),
    'total_units':   ('total_units', 'units', 'عدد الوحدات', 'الوحدات'),
    'status':        ('status', 'الحالة'),
    'description':   ('description', 'notes', 'الوصف', 'ملاحظات'),
    'amenities':     ('amenities', 'features', 'المرافق', 'المميزات'),
    'brochure_url':  ('brochure_url', 'brochure', 'pdf', 'البروشور'),
    'image_url':     ('image_url', 'images', 'image', 'photo', 'photos', 'picture',
                      'الصور', 'الصورة', 'صور'),
}

# ⚠️ الصور **بتتنزّل على السيرفر**، مابتتربطش ببرّه.
#
# رابط لصورة على موقع المطوّر بيموت: الموقع بيتغيّر، الصورة بتتشال،
# ولو المصدر قفل الوصول تفضل مكانها مربّع فاضي في كل شاشة.
#
# ده النمط الموجود أصلاً في النظام: ٣٩٠ لوجو مطوّر من ٣٩١ متنزّلين
# محليًا تحت `/files/...` وصفر مربوط ببرّه. صور المشاريع بتاخد نفس
# المعاملة عشان تفضل موجودة حتى لو المصدر اختفى.
IMG_DEST = '/app/uploads/listings/offplan'
IMG_URLB = '/files/listings/offplan'
_UA = {'User-Agent': 'Mozilla/5.0 (compatible; AlSaebCRM/1.0)'}
_IMG_EXT = ('.jpg', '.jpeg', '.png', '.webp', '.gif')

TEMPLATE_ROWS = [
    ['اسم المشروع', 'المطوّر', 'المنطقة', 'المدينة', 'تاريخ التسليم',
     'السعر من', 'السعر إلى', 'عدد الوحدات', 'الحالة', 'المرافق', 'الوصف',
     'الصور', 'البروشور'],
    ['Binghatti Skyrise', 'Binghatti', 'Business Bay', 'Dubai', '2027-06-30',
     '1250000', '3800000', '420', 'upcoming',
     'حمام سباحة|جيم|أمن 24 ساعة', 'برج سكني في قلب الخليج التجاري',
     'https://example.com/1.jpg|https://example.com/2.jpg',
     'https://example.com/brochure.pdf'],
]

_NUM_OK = '0123456789.'


def _num(v):
    """رقم من نص فيه فواصل أو عملة. بيرجّع None لو مفيش رقم."""
    s = ''.join(ch for ch in str(v or '') if ch in _NUM_OK)
    try:
        return float(s) if s else None
    except ValueError:
        return None


def _ext_of(url):
    low = (url or '').lower().split('?')[0]
    for e in _IMG_EXT:
        if low.endswith(e):
            return e
    return '.jpg'


def _download_images(name, raw):
    """ينزّل صور المشروع على السيرفر ويرجّع مسارات محلية.

    ⚠️ **بيفشل جزئيًا مش كليًا**: صورة واقعة مابتوقفش باقي الصور
    ولا المشروع نفسه. مشروع بصورة واحدة أحسن من مشروع مش موجود.
    """
    import hashlib
    import urllib.request

    urls = [u.strip() for u in str(raw or '').replace('،', ',').replace('|', ',').split(',')
            if u.strip().startswith('http')]
    if not urls:
        return [], 0, 0

    try:
        os.makedirs(IMG_DEST, exist_ok=True)
    except Exception as e:
        print('  \033[33m⚠ مقدرناش نجهّز مجلد الصور (%s) — هنكمّل من غير صور\033[0m'
              % str(e)[:60])
        return [], 0, len(urls)

    out, ok, fail = [], 0, 0
    for u in urls[:8]:
        # الاسم من بصمة الرابط: نفس الصورة مابتتنزّلش مرتين حتى لو
        # الملف اتشغّل تاني.
        stamp = hashlib.sha1(u.encode('utf-8')).hexdigest()[:12]
        fn = '%s%s' % (stamp, _ext_of(u))
        path = os.path.join(IMG_DEST, fn)
        try:
            if not (os.path.exists(path) and os.path.getsize(path) > 0):
                req = urllib.request.Request(u, headers=_UA)
                with urllib.request.urlopen(req, timeout=40) as r:
                    data = r.read()
                if not data:
                    raise ValueError('ملف فاضي')
                with open(path, 'wb') as f:
                    f.write(data)
            out.append('%s/%s' % (IMG_URLB, fn))
            ok += 1
        except Exception as e:
            fail += 1
            if fail <= 3:
                print('  \033[33m⚠ صورة فشلت (%s): %s\033[0m' % (name, str(e)[:60]))
    return out, ok, fail


def _link_developer(db, name, cache):
    """يربط المشروع بالمطوّر في جدول `developers`، وبيعمله لو مش موجود.

    ⚠️ ليه ده مهم: في النظام **٣٩١ مطوّر** و**٣٩٠ لوجو متنزّل
    محليًا**. لو المشروع دخل باسم مطوّر مش مطابق للجدول، بيفضل
    يتيم — من غير لوجو ولا صفحة مطوّر ولا ربط بباقي مشاريعه.

    المطابقة بالاسم من غير حساسية لحالة الحروف والمسافات، لأن
    ملفات المطوّرين بتيجي بأشكال مختلفة (`Binghatti` · `BINGHATTI`
    · `Binghatti Developers`).
    """
    key = (name or '').strip().lower()
    if not key:
        return None
    if key in cache:
        return cache[key]

    try:
        r = db.table('developers').select('id, name').ilike('name', name.strip()).limit(1).execute()
        if r.data:
            cache[key] = r.data[0]['id']
            return cache[key]
    except Exception as e:
        print('  \033[33m⚠ بحث المطوّر «%s» فشل: %s\033[0m' % (name, str(e)[:60]))
        return None

    # مش موجود — نعمله. مطوّر جديد أحسن من مشروع يتيم.
    try:
        r = db.table('developers').insert({'name': name.strip()}).execute()
        new_id = (r.data or [{}])[0].get('id')
        cache[key] = new_id
        print('  \033[2m+ مطوّر جديد: %s\033[0m' % name.strip())
        return new_id
    except Exception as e:
        print('  \033[33m⚠ إضافة المطوّر «%s» فشلت: %s\033[0m' % (name, str(e)[:60]))
        return None


def _map_headers(fieldnames):
    """يربط أعمدة الملف بأسامي الجدول. بيرجّع (خريطة, أعمدة مش متعرّفة)."""
    found, unknown = {}, []
    for col in (fieldnames or []):
        key = (col or '').strip().lower().lstrip('﻿')
        hit = None
        for target, names in ALIASES.items():
            if key in [n.lower() for n in names]:
                hit = target
                break
        if hit and hit not in found:
            found[hit] = col
        elif not hit:
            unknown.append(col)
    return found, unknown


def _row_to_project(row, cmap):
    def g(field):
        col = cmap.get(field)
        return (row.get(col) or '').strip() if col else ''

    name = g('name')
    if not name:
        return None

    amen = g('amenities')
    # الفاصل | أو , — الاتنين بيتقبلوا لأن الملفات بتيجي بالشكلين
    amenities = [a.strip() for a in amen.replace('،', ',').replace('|', ',').split(',')
                 if a.strip()] if amen else []

    out = {
        'name': name,
        'developer': g('developer') or None,
        'location': g('location') or None,
        'city': g('city') or 'Dubai',
        'handover_date': (g('handover_date') or '')[:10] or None,
        'price_from': _num(g('price_from')),
        'price_to': _num(g('price_to')),
        'total_units': int(_num(g('total_units')) or 0),
        'status': (g('status') or 'upcoming').lower(),
        'description': g('description') or None,
        'amenities': amenities,
        'brochure_url': g('brochure_url') or None,
    }
    out = {k: v for k, v in out.items() if v not in (None, '')}
    # ⚠️ الروابط الخام بتتمرّر بمفتاح مؤقت وبتتشال قبل الإدراج.
    # الجدول بياخد **المسارات المحلية** بعد التنزيل مش روابط برّه.
    if g('image_url'):
        out['_image_url'] = g('image_url')
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', help='ملف CSV')
    ap.add_argument('--dry-run', action='store_true', help='اعرض من غير ما تكتب')
    ap.add_argument('--template', action='store_true', help='اطلع ملف نموذج وقف')
    args = ap.parse_args()

    if args.template:
        path = 'offplan_template.csv'
        with io.open(path, 'w', encoding='utf-8-sig', newline='') as fh:
            csv.writer(fh).writerows(TEMPLATE_ROWS)
        print('✅ اتعمل الملف النموذج: %s' % path)
        print('   املاه وشغّل:  python tools/import_offplan_csv.py --file %s' % path)
        return 0

    if not args.file:
        print('لازم --file أو --template')
        return 1

    # ⚠️ utf-8-sig عشان إكسل بيحط BOM في أول الملف، ومن غيره اسم
    # أول عمود بيتقري غلط فالخريطة بتفشل من غير سبب واضح.
    with io.open(args.file, encoding='utf-8-sig', newline='') as fh:
        rows = list(csv.DictReader(fh))

    if not rows:
        print('الملف فاضي.')
        return 1

    cmap, unknown = _map_headers(rows[0].keys())
    print('\033[1mاستيراد مشاريع الأوف بلان\033[0m')
    print('\033[2m' + '─' * 62 + '\033[0m')
    print('  الملف        : %s (%d صف)' % (args.file, len(rows)))
    print('  أعمدة اتعرفت : %s' % ', '.join(sorted(cmap)) or '(مفيش)')
    if unknown:
        print('  \033[33m⚠ أعمدة مش متعرّفة (هتتجاهل): %s\033[0m' % ', '.join(unknown[:6]))
    if 'name' not in cmap:
        print('\033[31m✗ مفيش عمود لاسم المشروع — مش هينفع نكمّل.\033[0m')
        print('   الأسامي المقبولة: %s' % ', '.join(ALIASES['name']))
        return 1
    print()

    projects = [p for p in (_row_to_project(r, cmap) for r in rows) if p]
    print('  صفوف صالحة   : %d من %d' % (len(projects), len(rows)))

    from app import db  # الاستيراد ده بيهيّئ القاعدة

    try:
        cur = db.table('offplan_projects').select('name').limit(5000).execute()
        existing = {(r.get('name') or '').strip().lower() for r in (cur.data or [])}
    except Exception as e:
        print('\033[31m✗ مقدرناش نقرا الموجود: %s\033[0m' % str(e)[:120])
        return 1
    print('  موجود بالفعل : %d مشروع' % len(existing))
    print()

    added = skipped = failed = 0
    imgs_ok = imgs_fail = devs_linked = 0
    dev_cache = {}

    for p in projects:
        raw_images = p.pop('_image_url', '')
        if p['name'].strip().lower() in existing:
            skipped += 1
            continue
        if args.dry_run:
            n_imgs = len([u for u in str(raw_images).replace('|', ',').split(',')
                          if u.strip().startswith('http')])
            print('  \033[2m+ %s · %s · %s%s\033[0m'
                  % (p['name'], p.get('developer') or '؟', p.get('location') or '؟',
                     ('  · %d صورة' % n_imgs) if n_imgs else ''))
            added += 1
            continue

        # ── الصور تنزل على السيرفر قبل الإدراج ──
        if raw_images:
            paths, ok, fail = _download_images(p['name'], raw_images)
            imgs_ok += ok
            imgs_fail += fail
            if paths:
                p['images'] = paths

        # ── البروشور كمان ينزل محليًا، مش رابط بيموت ──
        if str(p.get('brochure_url') or '').startswith('http'):
            paths, ok, fail = _download_images(p['name'] + ' brochure', p['brochure_url'])
            if paths:
                p['brochure_url'] = paths[0]

        # ── الربط بالمطوّر ──
        if p.get('developer'):
            if _link_developer(db, p['developer'], dev_cache):
                devs_linked += 1

        try:
            db.table('offplan_projects').insert(p).execute()
            existing.add(p['name'].strip().lower())
            added += 1
        except Exception as e:
            failed += 1
            if failed <= 5:
                print('  \033[31m✗ %s — %s\033[0m' % (p['name'], str(e)[:90]))

    print()
    print('\033[2m' + '─' * 62 + '\033[0m')
    verb = 'هيتضاف' if args.dry_run else 'اتضاف'
    print('  \033[1m%s: %d  ·  اتخطّى (موجود): %d  ·  فشل: %d\033[0m'
          % (verb, added, skipped, failed))
    if not args.dry_run:
        print('  صور اتنزّلت على السيرفر: \033[1m%d\033[0m%s'
              % (imgs_ok, ('  ·  فشلت: %d' % imgs_fail) if imgs_fail else ''))
        print('  مشاريع اتربطت بمطوّرها: \033[1m%d\033[0m' % devs_linked)
    if args.dry_run:
        print('  \033[2mده عرض بس — شيل --dry-run عشان يتكتب فعلاً.\033[0m')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
