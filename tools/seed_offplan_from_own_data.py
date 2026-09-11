#!/usr/bin/env python3
"""
يطلّع مشاريع الأوف بلان من **بيانات الشركة نفسها** — من غير أي مصدر برّه.

⚠️ المشكلة اللي بتحلها
──────────────────────
جدول `offplan_projects` فاضي، والبوت لما العميل يسأله «عندكم إيه؟»
مالوش حاجة يقولها. والمالك مش معاه ملف مشاريع يدخّله.

بس البيانات **موجودة في النظام أصلاً** ومحدش واخد باله:

  • أسماء الحملات الإعلانية فيها أسامي المشاريع الحقيقية
    (THE POINT YAS BEACH FRONT · THE DISTRICT · Verdana Townhouse)
  • وعمود `developer` في الليدز فيه المطوّرين بالأرقام
    (فيردانا ٣٠٠٤ · سماناا ١٨٩٣ · بن غاطي ١٧١٣ · إيمار ١٧٣٠)
  • و٣٩١ مطوّر بلوجوهاتهم متنزّلة عندنا

يعني الشركة **بتبيع المشاريع دي فعلاً** — الدليل إنها صارفة عليها
إعلانات وجايبة منها ليدز.

⚠️ **مابيخترعش أي رقم.** الاسم والمطوّر والمدينة بيتاخدوا من
البيانات؛ السعر وتاريخ التسليم والصور بتتساب **فاضية** عشان
تتملي من المطوّر. سعر مخترع في CRM بيوصل لعميل حقيقي على
الواتساب — ده أوحش بكتير من خانة فاضية.

التشغيل:
    python tools/seed_offplan_from_own_data.py            # عرض بس
    python tools/seed_offplan_from_own_data.py --apply    # يكتب فعلاً
"""
import argparse
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ⚠️ كلمات تسويقية بتتشال من اسم الحملة عشان يفضل اسم المشروع.
# «THE DISTRICT REPORTAGE WHTSAP CAMPAIGN» → «THE DISTRICT»
_NOISE = (
    'whtsap campaign', 'whatsapp campaign', 'whtsap', 'whatsapp', 'campaign',
    'contents', 'content', 'engagement', 'leads', 'lead gen', 'iphone only',
    'new', 'retarget', 'retargeting', 'video', 'story', 'reels',
)

_MONTHS = ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep',
           'oct', 'nov', 'dec', 'january', 'february', 'march', 'april',
           'june', 'july', 'august', 'september', 'october', 'november',
           'december', 'augest')

# المطوّر من كلمة في اسم المشروع. المفتاح بيتدوّر عليه في الاسم.
_DEV_HINTS = {
    'verdana': 'Reportage',
    'reportage': 'Reportage',
    'district': 'Reportage',
    'the point': 'Aldar',
    'aldar': 'Aldar',
    'yas': 'Aldar',
    'samana': 'Samana',
    'binghatti': 'Binghatti',
    'bin ghati': 'Binghatti',
    'emaar': 'Emaar',
    'barari': 'Barari',
}

# المنطقة والمدينة من اسم المشروع
_AREA_HINTS = {
    'yas': ('Yas Island', 'Abu Dhabi'),
    'reem island': ('Reem Island', 'Abu Dhabi'),
    'saadiyat': ('Al Saadiyat', 'Abu Dhabi'),
    'district': ('Reem Island', 'Abu Dhabi'),
    'verdana': ('Dubai Investment Park', 'Dubai'),
    'business bay': ('Business Bay', 'Dubai'),
    'marina': ('Dubai Marina', 'Dubai'),
    'downtown': ('Downtown Dubai', 'Dubai'),
}


def _clean(name):
    """اسم الحملة → اسم مشروع، أو None لو مفيش مشروع فيه."""
    s = ' ' + (name or '').strip().lower() + ' '
    for n in _NOISE:
        s = s.replace(' ' + n + ' ', ' ')
    # شيل الأرقام والشهور والسنين من الآخر: «Verdana TownHouse - Nov»
    s = re.sub(r'[-–—]\s*\d+\s*$', ' ', s)
    s = re.sub(r'\b(19|20)\d{2}\b', ' ', s)
    for m in _MONTHS:
        # ⚠️ الشهر ملزوق بالسنة كمان: «augest2026» توكن واحد، والفحص
        # بـ`\b` لوحده مابيمسكهوش — فطلع مشروع اسمه «Aldar Augest2026».
        s = re.sub(r'\b' + m + r'\d*\b', ' ', s)
    s = re.sub(r'[-–—]+', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()

    # ⚠️ اللي فاضل لازم يبقى فيه حروف كفاية يبقى اسم مشروع. حملة
    # اسمها «july» أو «may iphone only» **مش مشروع** — دي تسمية
    # داخلية للفريق، وإدخالها كمشروع بيوسّخ المخزون.
    if len(s) < 5 or not re.search(r'[a-z؀-ۿ]{4,}', s):
        return None
    return ' '.join(w.capitalize() if w.isascii() else w for w in s.split())


def _guess(name, key_map):
    low = (name or '').lower()
    for k, v in key_map.items():
        if k in low:
            return v
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true', help='اكتب فعلاً (الافتراضي عرض بس)')
    args = ap.parse_args()

    from app import db

    print('\033[1mمشاريع من بيانات الشركة نفسها\033[0m')
    print('\033[2m' + '─' * 68 + '\033[0m')

    # ── ١. أسامي المشاريع من الحملات ──
    try:
        camps = db.table('ad_campaigns').select('name').limit(500).execute().data or []
    except Exception as e:
        print('\033[31m✗ مقدرناش نقرا الحملات: %s\033[0m' % str(e)[:100])
        return 1

    # ⚠️ اسم المطوّر مش اسم مشروع.
    #
    # أول تشغيلة طلّعت «Reportage» كمشروع (من حملة اسمها «reportage
    # 2026») و«The District Reportage» جنب «The District» — نفس
    # المشروع مكتوب معاه اسم المطوّر.
    #
    # مشروع وهمي في المخزون أوحش من مخزون فاضي: البوت بيعرضه على
    # العميل، والعميل يسأل عنه، ومفيش حاجة تتقال.
    # ⚠️ «فيردانا» **مش** في القايمة دي عن قصد: هي اسم مشروع
    # (مجمّع سكني) والمطوّر بتاعه Reportage. أول محاولة حطّتها
    # كمطوّر، فـ«Verdana Townhouse» بقت «Townhouse» و«Reportage
    # Village» بقت «Village» — أسامي مالهاش أي معنى.
    _dev_words = {'aldar', 'reportage', 'samana', 'binghatti', 'emaar', 'barari'}

    def _strip_dev(txt):
        """يشيل اسم المطوّر من طرف الاسم — «The District Reportage».

        ⚠️ **بيقف لو اللي فاضل كلمة واحدة.** الشيل هدفه يوحّد
        «X» و«X + المطوّر»، مش إنه يقصّ الاسم لحد ما يبقى بلا
        معنى. «Reportage Village» اسم مشروع كامل — الشيل بيخلّيه
        «Village».
        """
        parts = txt.split()
        while len(parts) > 2 and parts[-1].lower() in _dev_words:
            parts.pop()
        while len(parts) > 2 and parts[0].lower() in _dev_words:
            parts.pop(0)
        return ' '.join(parts)

    found = {}
    for c in camps:
        clean = _clean(c.get('name'))
        if not clean:
            continue
        clean = _strip_dev(clean)
        # اللي فاضل اسم مطوّر لوحده؟ يبقى مش مشروع.
        if not clean or clean.lower() in _dev_words:
            continue
        found.setdefault(clean.lower(), clean)

    # ── ٢. المطوّرين اللي الشركة شغّالة معاهم فعلاً ──
    try:
        rows = db.table('leads').select('developer').not_.is_(
            'developer', 'null').limit(20000).execute().data or []
    except Exception as e:
        print('  \033[33m⚠ مقدرناش نقرا مطوّري الليدز: %s\033[0m' % str(e)[:60])
        rows = []
    dev_counts = {}
    for r in rows:
        d = (r.get('developer') or '').strip()
        if d:
            dev_counts[d.lower()] = dev_counts.get(d.lower(), 0) + 1

    print('  حملات مقروءة      : %d' % len(camps))
    print('  مشاريع اتعرفت     : \033[1m%d\033[0m' % len(found))
    print('  مطوّرين في الليدز  : %d' % len(dev_counts))
    print()

    try:
        cur = db.table('offplan_projects').select('name').limit(5000).execute()
        existing = {(r.get('name') or '').strip().lower() for r in (cur.data or [])}
    except Exception as e:
        print('\033[31m✗ مقدرناش نقرا الموجود: %s\033[0m' % str(e)[:100])
        return 1

    added = skipped = failed = 0
    for key, name in sorted(found.items()):
        if key in existing:
            skipped += 1
            continue
        dev = _guess(name, _DEV_HINTS)
        area = _guess(name, _AREA_HINTS)
        row = {'name': name, 'status': 'upcoming'}
        if dev:
            row['developer'] = dev
        if area:
            row['location'], row['city'] = area

        label = '  %s  \033[2m·\033[0m %s  \033[2m·\033[0m %s' % (
            name, dev or '\033[2m؟ مطوّر\033[0m', (area[0] if area else '\033[2m؟ منطقة\033[0m'))
        if not args.apply:
            print('  +' + label)
            added += 1
            continue
        try:
            db.table('offplan_projects').insert(row).execute()
            print('  \033[32m✓\033[0m' + label)
            added += 1
        except Exception as e:
            failed += 1
            print('  \033[31m✗ %s — %s\033[0m' % (name, str(e)[:80]))

    print()
    print('\033[2m' + '─' * 68 + '\033[0m')
    print('  \033[1m%s: %d  ·  موجود خلاص: %d  ·  فشل: %d\033[0m'
          % ('هيتضاف' if not args.apply else 'اتضاف', added, skipped, failed))
    print('  \033[2mالسعر والتسليم والصور اتسابوا فاضيين عن قصد — يتمليوا من المطوّر.\033[0m')
    if not args.apply:
        print('  \033[2mده عرض بس — ضيف --apply عشان يتكتب.\033[0m')
    return 0


if __name__ == '__main__':
    sys.exit(main())
