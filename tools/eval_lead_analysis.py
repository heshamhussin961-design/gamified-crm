#!/usr/bin/env python3
"""
قياس جودة تحليل العميل — «التحليل بقى أحسن ولا أنا بس حاسس؟»

المشكلة اللي بتحلها
───────────────────
`analyze_lead()` بيرجّع `lead_score` من ٠ لـ١٠٠، والرقم ده بيتعرض
للمندوب وبيرتّبله شغله. ومفيش **ولا اختبار واحد** بيسأل: الرقم ده
بيفرّق فعلاً بين عميل هيشتري وعميل مش هيشتري؟

يعني أي تغيير في البرومبت أو الموديل بيتقيّم بالإحساس. والإحساس
بيقول «أحسن» بعد أي تغيير، لأن اللي غيّره هو اللي بيحكم.

⚠️ ده **مش** اختبار للموديل. ده اختبار للحاجة اللي تحت إيدنا:
البرومبت، والإشارات اللي بنبعتها، والموديل اللي بنختاره.

الحقيقة الأرضية
───────────────
ليدز الإنتاج اللي وصلت لنتيجة معروفة:

  • إيجابي = interested · meeting_set · negotiation · hot
  • سلبي   = rejected

⚠️ **الحالة بتتخفي قبل التحليل.** لو سبناها، الموديل بيقرا
«rejected» ويرجّع سكور واطي — واحنا نقول «شوف هو عبقري». ده
تسريب للإجابة، والاختبار بيبقى بيقيس نفسه.

كل الليدز بتتبعت بحالة واحدة محايدة (`contacted`)، فالموديل
مضطر يقرا الملاحظات والمصدر والتفاعل عشان يفرّق.

المقياس
───────
**AUC** = احتمال إن ليد إيجابي عشوائي ياخد سكور أعلى من ليد سلبي
عشوائي.

  ٠.٥٠ = عشوائي تمامًا (الرقم مالوش معنى)
  ٠.٧٠ = مفيد
  ٠.٨٥ = قوي

وكمان **الثبات**: نفس الليد بيتحلّل مرتين، والفرق بين السكورين
لازم يبقى صغير. سكور بيتحرك ٢٥ نقطة على نفس البيانات مالوش قيمة
مهما كان الـAUC حلو.

⚠️ البيانات **مابتتحفظش في الريبو**. الأداة بتسحبها من القاعدة وقت
التشغيل — أسامي وأرقام عملاء حقيقيين مالهمش مكان في جيت.

التشغيل (لازم مفتاح موديل + قاعدة):
    python tools/eval_lead_analysis.py
    python tools/eval_lead_analysis.py --limit 20    # أرخص وأسرع
    python tools/eval_lead_analysis.py --stability 8 # عيّنة الثبات
"""
import argparse
import os
import random
import statistics
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

POSITIVE = ('interested', 'meeting_set', 'negotiation', 'hot')
NEGATIVE = ('rejected',)

# ⚠️ الحالة المحايدة اللي بتتحط مكان الحالة الحقيقية. لازم تكون
# **واحدة لكل الليدز** — لو المجموعتين خدوا حالات مختلفة، الفرق
# اللي هنقيسه بيبقى فرق الحالة مش فرق التحليل.
MASK_STATUS = 'contacted'


def _fetch(limit_per_group):
    """يسحب الليدز المصنّفة من القاعدة — مافيش ملف بيانات مخزّن."""
    # ⚠️ `db_client.db` بيبقى `None` لحد ما التطبيق يهيّئه. استيراد
    # `app` هو اللي بيشغّل التهيئة — استيراد `db_client` لوحده
    # بيديك `None` وبيقع على `AttributeError` مالوش أي دلالة.
    from app import db

    cols = ('id, name, phone, status, quality, source, language, developer, '
            'notes, contact_count, preferred_location')

    def grab(statuses):
        rows = db.table('leads').select(cols).in_('status', list(statuses)).execute().data or []
        return rows

    pos, neg = grab(POSITIVE), grab(NEGATIVE)

    # ملاحظات المندوبين — أغنى إشارة في البيانات كلها
    ids = [r['id'] for r in pos + neg]
    notes_by_lead = {}
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        try:
            rows = db.table('lead_notes').select('lead_id, note_text').in_(
                'lead_id', chunk).execute().data or []
        except Exception as e:
            print('  تحذير: مقدرناش نجيب الملاحظات — %s' % e)
            rows = []
        for r in rows:
            notes_by_lead.setdefault(r['lead_id'], []).append(r.get('note_text') or '')

    for r in pos + neg:
        r['_notes'] = notes_by_lead.get(r['id'], [])

    rnd = random.Random(1729)   # ثابت عشان التشغيلتين يقارنوا نفس العيّنة
    rnd.shuffle(pos)
    rnd.shuffle(neg)
    if limit_per_group:
        pos, neg = pos[:limit_per_group], neg[:limit_per_group]
    return pos, neg


def _as_lead(row):
    """يحوّل صف القاعدة لشكل `analyze_lead` — **من غير الحالة الحقيقية**."""
    lead = dict(row)
    lead['status'] = MASK_STATUS          # ← إخفاء الإجابة
    lead.pop('_notes', None)
    return lead


def _as_messages(row):
    """يجيب نفس السياق اللي الإنتاج بيشوفه بالظبط.

    ⚠️ كانت بتبعت الملاحظات بس. ومن ١٠ سبتمبر ٢٠٢٦ الإنتاج بقى
    بيستخدم `gather_lead_context` اللي بيجمّع أربع مصادر — فلو
    القياس فضل على الملاحظات، بيبقى بيقيس نظام مش موجود.

    القياس لازم يشوف اللي المستخدم بيشوفه، وإلا الرقم بيطمّن على
    حاجة والواقع حاجة تانية.
    """
    import ai_client
    from app import db
    try:
        ctx = ai_client.gather_lead_context(db, row)
        if ctx:
            return ctx
    except Exception as e:
        print('  تحذير: جمع السياق فشل — %s' % str(e)[:70])
    return [{'direction': 'note', 'message_text': n} for n in (row.get('_notes') or []) if n]


def _score(row, analyze):
    try:
        out = analyze(_as_lead(row), _as_messages(row))
        s = out.get('lead_score')
        return float(s) if s is not None else None
    except Exception as e:
        print('  فشل تحليل %s — %s' % (str(row.get('id'))[:8], str(e)[:90]))
        return None


def auc(pos_scores, neg_scores):
    """
    احتمال إن إيجابي عشوائي > سلبي عشوائي. التعادل بنص نقطة.

    حسبناها بالمقارنة المباشرة مش برتب — العدد صغير والوضوح أهم
    من السرعة هنا.
    """
    if not pos_scores or not neg_scores:
        return None
    wins = 0.0
    for p in pos_scores:
        for n in neg_scores:
            wins += 1.0 if p > n else (0.5 if p == n else 0.0)
    return wins / (len(pos_scores) * len(neg_scores))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0,
                    help='أقصى عدد لكل مجموعة (٠ = الكل)')
    ap.add_argument('--stability', type=int, default=6,
                    help='كام ليد يتحلّل مرتين لقياس الثبات')
    args = ap.parse_args()

    from ai_client import analyze_lead

    print('\033[1mقياس تحليل العميل\033[0m')
    print('\033[2m' + '─' * 66 + '\033[0m')

    pos, neg = _fetch(args.limit or None)
    if not pos or not neg:
        print('\033[31m✗ مفيش بيانات مصنّفة كفاية — إيجابي %d · سلبي %d\033[0m'
              % (len(pos), len(neg)))
        return 1

    print('الليدز    : %d إيجابي · %d سلبي' % (len(pos), len(neg)))
    print('الحالة    : متخفية للكل (\033[2m%s\033[0m) — عشان مايبقاش تسريب' % MASK_STATUS)
    print('الموديل   : %s' % (os.getenv('AI_MODEL') or 'الافتراضي في الكود'))
    print()

    ps = [s for s in (_score(r, analyze_lead) for r in pos) if s is not None]
    ns = [s for s in (_score(r, analyze_lead) for r in neg) if s is not None]
    if not ps or not ns:
        print('\033[31m✗ مفيش نتايج كفاية\033[0m')
        return 1

    a = auc(ps, ns)
    gap = statistics.mean(ps) - statistics.mean(ns)

    print('  متوسط الإيجابي : \033[1m%5.1f\033[0m   (وسيط %.0f · مدى %.0f-%.0f)'
          % (statistics.mean(ps), statistics.median(ps), min(ps), max(ps)))
    print('  متوسط السلبي   : \033[1m%5.1f\033[0m   (وسيط %.0f · مدى %.0f-%.0f)'
          % (statistics.mean(ns), statistics.median(ns), min(ns), max(ns)))
    print('  الفجوة         : \033[1m%+.1f\033[0m نقطة' % gap)

    verdict = ('عشوائي' if a < 0.60 else 'ضعيف' if a < 0.70
               else 'مفيد' if a < 0.85 else 'قوي')
    color = '\033[31m' if a < 0.60 else '\033[33m' if a < 0.70 else '\033[32m'
    print('  \033[1mAUC            : %s%.3f\033[0m  (%s)' % (color, a, verdict))

    # ── الثبات ──
    if args.stability:
        sample = (pos + neg)[:args.stability]
        deltas = []
        for r in sample:
            a1, a2 = _score(r, analyze_lead), _score(r, analyze_lead)
            if a1 is not None and a2 is not None:
                deltas.append(abs(a1 - a2))
        if deltas:
            print()
            print('  الثبات (نفس الليد مرتين على %d):' % len(deltas))
            print('    متوسط الفرق : \033[1m%.1f\033[0m نقطة · أكبر فرق %.0f'
                  % (statistics.mean(deltas), max(deltas)))
            if statistics.mean(deltas) > 10:
                print('    \033[33m⚠ السكور بيتأرجح — الرقم ده مايتبنيش عليه قرار\033[0m')

    print('\033[2m' + '─' * 66 + '\033[0m')
    return 0


if __name__ == '__main__':
    sys.exit(main())
