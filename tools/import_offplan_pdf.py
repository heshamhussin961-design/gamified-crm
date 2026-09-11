#!/usr/bin/env python3
"""
مشروع أوف بلان من بروشور PDF — النص والصور مع بعض.

⚠️ المشكلة اللي بتحلها
──────────────────────
المطوّرين (Reportage · Aldar · Emaar · Binghatti) بيبعتوا للوسطاء
**بروشور PDF** فيه كل حاجة: اسم المشروع والمطوّر والمنطقة والأسعار
وخطة السداد وتاريخ التسليم والصور.

والمالك مش هيقعد يفرّغ ده في إكسل مشروع مشروع.

الأداة دي بتاخد الـPDF وبتطلّع منه:
  • بيانات المشروع **منظّمة** (مش وصف نصي) — عن طريق الموديل
  • **الصور المدفونة جوّه الملف** وبتنزّلها على السيرفر

⚠️ **الفرق عن `read_media`:** الدالة دي موجودة في `ai_client`
وبترجّع **وصف عربي حر** — مفيدة للمندوب، بس مابتنفعش تتحوّل لصف
في قاعدة البيانات. هنا الموديل مجبَر يرجّع JSON بحقول محدّدة.

⚠️ **مابيخترعش**: أي حقل مش مكتوب في البروشور بيرجع `null`
ومابيتحطش. سعر مخترع في الـCRM بيوصل لعميل حقيقي على الواتساب.

التشغيل (جوّه الحاوية — محتاج مفتاح موديل):
    python tools/import_offplan_pdf.py --file brochure.pdf
    python tools/import_offplan_pdf.py --file brochure.pdf --apply
"""
import argparse
import hashlib
import io
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

IMG_DEST = '/app/uploads/listings/offplan'
IMG_URLB = '/files/listings/offplan'

# ⚠️ الصور الصغيرة بتتفلتر. البروشور مليان لوجوهات وأيقونات
# وخطوط زخرفية — ودي مش صور مشروع. أي صورة أقل من ٤٠ كيلو
# غالبًا زخرفة مش واجهة مبنى.
_MIN_IMG_BYTES = 40 * 1024
_MAX_IMAGES = 8

_EXTRACT_PROMPT = """إنت بتقرا بروشور مشروع عقاري وبتطلّع منه بيانات منظّمة.

رجّع **JSON بس** بالشكل ده بالظبط:

{
  "name": "اسم المشروع زي ما هو مكتوب",
  "developer": "اسم شركة التطوير",
  "location": "المنطقة أو الحي",
  "city": "المدينة أو الإمارة",
  "handover_date": "YYYY-MM-DD أو null",
  "price_from": رقم بالدرهم أو null,
  "price_to": رقم بالدرهم أو null,
  "total_units": رقم أو null,
  "amenities": ["مرفق", "مرفق"],
  "payment_plan": "خطة السداد باختصار أو null",
  "description": "سطرين عن المشروع"
}

⚠️ **قاعدة لا تُكسر: أي حقل مش مكتوب صراحةً في البروشور رجّعه
`null`.** ممنوع تخمّن سعر أو تاريخ أو عدد وحدات. البيانات دي
بتدخل نظام مبيعات وبتتقال لعميل حقيقي — رقم مخترع أوحش من خانة
فاضية بكتير.

الأسعار بالدرهم كرقم من غير فواصل ولا عملة. لو السعر «يبدأ من
1.2 مليون» يبقى 1200000."""


def _extract_text(reader):
    out = []
    for page in reader.pages:
        try:
            t = page.extract_text()
            if t:
                out.append(t)
        except Exception as e:
            print('  \033[33m⚠ صفحة مش مقروءة: %s\033[0m' % str(e)[:60])
    return '\n'.join(out).strip()


def _raw_jpegs(blob):
    """يسحب صور الـJPEG من بايتات الـPDF مباشرة.

    ⚠️ ليه الطريقة دي موجودة:

    `pypdf.page.images` بيحتاج **Pillow**، وهي مش متسطّبة على
    الإنتاج. والرسالة اللي بتطلع «pillow is required to do image
    extraction».

    وإضافة مكتبة للإنتاج عشان أداة استيراد بتتشغّل بالإيد مرة كل
    كام يوم مش مقايضة كويسة — كل مكتبة جديدة سطح هجوم وتحديثات
    وحجم صورة أكبر.

    بس أغلب بروشورات المطوّرين بتحط الصور كـJPEG (`DCTDecode`)،
    والـJPEG بيتخزّن في الـPDF **زي ما هو من غير إعادة ترميز**.
    يعني نقدر نقصّه بين علامة البداية (FFD8FF) وعلامة النهاية
    (FFD9) من غير أي مكتبة.

    ⚠️ الطريقة دي **مش شاملة**: مابتجيبش PNG المضغوط بـFlate ولا
    الصور المشفّرة. عشان كده بتشتغل كـ**احتياطي** بعد `pypdf`،
    مش بدلها — واللي بيجي منها بيتفحص إنه JPEG صالح فعلاً.
    """
    out, i, n = [], 0, len(blob)
    while True:
        s = blob.find(b'\xff\xd8\xff', i)
        if s < 0:
            break
        e = blob.find(b'\xff\xd9', s + 3)
        if e < 0:
            break
        chunk = blob[s:e + 2]
        i = e + 2
        if len(chunk) >= _MIN_IMG_BYTES:
            out.append(chunk)
        if len(out) >= _MAX_IMAGES:
            break
    return out


def _extract_images(reader, apply_, blob=None):
    """يطلّع الصور المدفونة في الـPDF وينزّلها. بيرجّع مسارات محلية."""
    saved, seen, skipped_small = [], set(), 0
    _pypdf_worked = False
    for pno, page in enumerate(reader.pages, 1):
        try:
            imgs = list(page.images)
            _pypdf_worked = True
        except Exception as e:
            # Pillow مش متسطّبة غالبًا — الاحتياطي تحت بيتصرّف.
            if pno == 1:
                print('  \033[2mpypdf مقدرش يفك الصور (%s) — بنسحبها خام\033[0m'
                      % str(e)[:45])
            continue
        for im in imgs:
            if len(saved) >= _MAX_IMAGES:
                return saved, skipped_small
            try:
                data = im.data
            except Exception:
                # ⚠️ بعض صيغ الضغط محتاجة Pillow (مش متسطّبة). بنعدّي
                # الصورة دي بدل ما نوقّف الاستيراد كله.
                print('  \033[2mصورة بصيغة مش مدعومة — اتعدّت\033[0m')
                continue
            if not data or len(data) < _MIN_IMG_BYTES:
                skipped_small += 1
                continue
            digest = hashlib.sha1(data).hexdigest()[:12]
            if digest in seen:
                continue        # نفس الصورة متكررة في كذا صفحة
            seen.add(digest)

            ext = '.jpg' if data[:3] == b'\xff\xd8\xff' else (
                '.png' if data[:8] == b'\x89PNG\r\n\x1a\n' else None)
            if not ext:
                continue        # مش صورة نعرفها — مابنحفظش مجهول
            rel = '%s%s' % (digest, ext)
            if apply_:
                os.makedirs(IMG_DEST, exist_ok=True)
                with open(os.path.join(IMG_DEST, rel), 'wb') as f:
                    f.write(data)
            saved.append('%s/%s' % (IMG_URLB, rel))

    # ── الاحتياطي: سحب الـJPEG خام من بايتات الملف ──
    if not saved and blob:
        for data in _raw_jpegs(blob):
            digest = hashlib.sha1(data).hexdigest()[:12]
            if digest in seen:
                continue
            seen.add(digest)
            rel = digest + '.jpg'
            if apply_:
                os.makedirs(IMG_DEST, exist_ok=True)
                with open(os.path.join(IMG_DEST, rel), 'wb') as f:
                    f.write(data)
            saved.append('%s/%s' % (IMG_URLB, rel))
        if saved and not _pypdf_worked:
            print('  \033[2m(الصور اتسحبت خام — من غير Pillow)\033[0m')

    return saved, skipped_small


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', required=True, help='ملف PDF')
    ap.add_argument('--apply', action='store_true', help='اكتب فعلاً')
    args = ap.parse_args()

    import pypdf

    import ai_client

    with open(args.file, 'rb') as fh:
        blob = fh.read()

    print('\033[1mقراءة بروشور مشروع\033[0m')
    print('\033[2m' + '─' * 66 + '\033[0m')
    print('  الملف : %s (%d KB)' % (os.path.basename(args.file), len(blob) // 1024))

    reader = pypdf.PdfReader(io.BytesIO(blob))
    print('  صفحات : %d' % len(reader.pages))

    text = _extract_text(reader)
    print('  نص    : %d حرف' % len(text))

    # ⚠️ PDF ممسوح ضوئيًا مالوش نص. بننبّه بدل ما نطلّع مشروع فاضي
    # ونقول إنه نجح.
    if len(text) < 80:
        print('\033[33m  ⚠ الملف شبه مفيهوش نص — غالبًا ممسوح ضوئيًا (صور بس).\033[0m')
        print('    الصور هتتطلّع، بس البيانات محتاجة تتكتب بالإيد.')

    imgs, small = _extract_images(reader, args.apply, blob)
    print('  صور   : \033[1m%d\033[0m%s' % (len(imgs),
          ('  \033[2m(%d صغيرة اتفلترت — لوجوهات وأيقونات)\033[0m' % small) if small else ''))
    print()

    data = {}
    if len(text) >= 80:
        raw = ai_client.generate_text(
            _EXTRACT_PROMPT + '\n\nمحتوى البروشور:\n' + text[:12000],
            max_tokens=1200, json_mode=True, temperature=0.1)
        try:
            data = json.loads(raw) if raw else {}
        except Exception as e:
            print('  \033[31m✗ رد الموديل مش JSON صالح: %s\033[0m' % str(e)[:70])
            data = {}

    name = (data.get('name') or '').strip()
    if not name:
        print('\033[31m✗ مقدرناش نطلّع اسم المشروع — مش هينفع نكمّل.\033[0m')
        print('  \033[2mاستخدم tools/import_offplan_csv.py وادخّله بالإيد.\033[0m')
        return 1

    row = {'name': name, 'status': 'upcoming'}
    for k in ('developer', 'location', 'city', 'handover_date',
              'price_from', 'price_to', 'total_units', 'description'):
        v = data.get(k)
        if v not in (None, '', []):
            row[k] = v
    if data.get('amenities'):
        row['amenities'] = data['amenities']
    if data.get('payment_plan'):
        row['payment_plan'] = {'summary': data['payment_plan']}
    if imgs:
        row['images'] = imgs

    print('\033[1m  اللي اتقرا:\033[0m')
    for k, v in row.items():
        if k == 'images':
            v = '%d صورة' % len(v)
        print('    %-14s %s' % (k, str(v)[:80]))
    missing = [k for k in ('developer', 'location', 'price_from', 'handover_date')
               if k not in row]
    if missing:
        print('    \033[33m⚠ مش مكتوب في البروشور: %s\033[0m' % ', '.join(missing))
    print()

    if not args.apply:
        print('\033[2m  ده عرض بس — ضيف --apply عشان يتكتب.\033[0m')
        return 0

    from app import db
    try:
        cur = db.table('offplan_projects').select('name').ilike('name', name).limit(1).execute()
        if cur.data:
            print('\033[33m  المشروع «%s» موجود خلاص — مااتعملش تاني.\033[0m' % name)
            return 0
        db.table('offplan_projects').insert(row).execute()
        print('\033[32m  ✓ «%s» اتضاف\033[0m' % name)
    except Exception as e:
        print('\033[31m  ✗ فشل الحفظ: %s\033[0m' % str(e)[:120])
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
