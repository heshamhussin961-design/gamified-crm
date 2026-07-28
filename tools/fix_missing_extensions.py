#!/usr/bin/env python3
"""
إصلاح الملفات اللي اتحفظت من غير امتداد.

الخلفية: `secure_filename` بتمسح الحروف غير اللاتينية، فاسم زي
`الهوية.pdf` كان بيبقى `pdf` — يتقصّ كامتداد ويتحفظ الملف من غير
نقطة. الملفات دي شغّالة (النظام بيكشف نوعها من أول بايتات المحتوى)
بس الاسم مش مفهوم لما المستخدم ينزّلها.

السكربت بيقرا أول بايتات كل ملف، يحدد نوعه الحقيقي، يعيد تسميته،
ويحدّث الصف في القاعدة لو الملف مربوط بمستند.

⚠️ الافتراضي **معاينة بس**. لازم --apply عشان يغيّر أي حاجة.

التشغيل جوّه الحاوية:
  docker exec alsaeb-crm python3 tools/fix_missing_extensions.py
  docker exec alsaeb-crm python3 tools/fix_missing_extensions.py --apply
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

STORAGE = os.getenv('FILE_STORAGE_PATH', '/app/uploads')
URL_BASE = os.getenv('FILE_STORAGE_URL', '/files').rstrip('/')

# نفس جدول البصمات المستخدم في app.py — لو زوّدت هنا زوّد هناك
MAGIC = (
    (b'%PDF',              '.pdf'),
    (b'\xff\xd8\xff',      '.jpg'),
    (b'\x89PNG\r\n\x1a\n', '.png'),
    (b'GIF87a',            '.gif'),
    (b'GIF89a',            '.gif'),
    (b'PK\x03\x04',        '.zip'),   # ممكن تكون docx/xlsx — نميّزها تحت
)


def sniff(path):
    """الامتداد الحقيقي من محتوى الملف، أو None لو مش معروف."""
    try:
        with open(path, 'rb') as fh:
            head = fh.read(4096)
    except OSError:
        return None
    for sig, ext in MAGIC:
        if head.startswith(sig):
            if ext != '.zip':
                return ext
            # ملفات Office كلها zip — الفرق في مسار جوّه الأرشيف
            if b'word/' in head:
                return '.docx'
            if b'xl/' in head:
                return '.xlsx'
            if b'ppt/' in head:
                return '.pptx'
            return '.zip'
    return None


def find_broken():
    """كل ملف من غير امتداد، مع نوعه الحقيقي."""
    out = []
    for root, _dirs, files in os.walk(STORAGE):
        for fn in files:
            if '.' in fn:
                continue
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, STORAGE).replace(os.sep, '/')
            out.append((rel, full, sniff(full)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true',
                    help='نفّذ فعلاً (الافتراضي معاينة بس)')
    args = ap.parse_args()

    broken = find_broken()
    if not broken:
        print('✅ مفيش ملفات من غير امتداد.')
        return 0

    print(f'لقيت {len(broken)} ملف من غير امتداد في {STORAGE}\n')

    # الصفوف اللي بتشاور على الملفات دي.
    #
    # ⚠️ لازم `import db_client` مش `from db_client import db`:
    # `db` بيبتدي None وبيتعيّن جوّه init_clients() كمتغير عام،
    # فاستيراد الاسم بيثبّت الـNone القديم.
    import db_client
    rows_by_url = {}
    try:
        if db_client.db is None:
            db_client.init_clients()
        res = db_client.db.table('documents') \
            .select('id,file_url,file_name,title').execute()
        rows_by_url = {r['file_url']: r for r in (res.data or []) if r.get('file_url')}
        print(f'قريت {len(rows_by_url)} مستند من القاعدة.\n')
    except Exception as e:
        # ⛔ التنفيذ من غير القاعدة بيكسر الروابط: الملف بيتغيّر اسمه
        # والصف بيفضل يشاور على الاسم القديم. المعاينة مسموحة، التنفيذ لأ.
        print(f'❌ مش قادر أقرا جدول المستندات: {e}')
        if args.apply:
            print('   التنفيذ متوقّف — من غير القاعدة الروابط هتتكسر.')
            return 1
        print('   المعاينة تحت مش دقيقة: مش عارف أنهي ملف مربوط بمستند.\n')

    fixed = skipped = 0
    for rel, full, ext in broken:
        old_url = f'{URL_BASE}/{rel}'
        row = rows_by_url.get(old_url)
        tag = f'مستند «{row["title"]}»' if row else 'مش مربوط بمستند'

        if not ext:
            print(f'  ⏭️  {rel}  — نوع مش معروف، سايبه زي ما هو ({tag})')
            skipped += 1
            continue

        new_full = full + ext
        if os.path.exists(new_full):
            print(f'  ⏭️  {rel}  — {os.path.basename(new_full)} موجود خلاص')
            skipped += 1
            continue

        print(f'  ✏️  {rel}  →  {os.path.basename(new_full)}   ({tag})')
        if not args.apply:
            fixed += 1
            continue

        # القرص الأول: لو القاعدة فشلت بعدها، الملف لسه موجود بالاسمين
        os.rename(full, new_full)
        if row:
            try:
                fname = (row.get('file_name') or os.path.basename(full))
                db_client.db.table('documents').update({
                    'file_url': old_url + ext,
                    'file_name': fname if fname.endswith(ext) else fname + ext,
                }).eq('id', row['id']).execute()
            except Exception as e:
                # نرجّع الاسم عشان الصف والقرص ميختلفوش
                os.rename(new_full, full)
                print(f'      ❌ فشل تحديث القاعدة ({e}) — رجّعت الاسم')
                skipped += 1
                continue
        fixed += 1

    print()
    if args.apply:
        print(f'✅ اتصلح {fixed}   ⏭️ اتساب {skipped}')
    else:
        print(f'معاينة: {fixed} هيتصلحوا، {skipped} هيتسابوا.')
        print('للتنفيذ الفعلي زوّد --apply')
    return 0


if __name__ == '__main__':
    sys.exit(main())
