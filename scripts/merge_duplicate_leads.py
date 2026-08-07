#!/usr/bin/env python3
"""
دمج الليدز المكررة — النسخ اللي بتحمل نفس الرقم.

**بيدمج مابيمسحش.** كل نسخة بتحمل حاجة: ملاحظة مندوب، تاريخ حالة،
أكشن، رسالة واتساب. الحذف بيضيّع ده كله؛ الدمج بيجمّعه في نسخة واحدة
وبيعطّل الباقي (`is_active = false`) — يعني ينفع يترجع.

**قواعد الاختيار (بالترتيب):**
١. اللي **عند مندوب** بيكسب. لو الاتنين عند مناديب مختلفين، الأقدم
   بيكسب والتاني بيتسجّل في التقرير عشان تقرر إنت — مافيش سرقة تلقائية.
٢. لو محدش شايلهم، **الأقدم** بيكسب (عنده أطول تاريخ).
٣. الخانات الفاضية في الرابح بتتملى من الخاسر.
٤. الملاحظات بتتجمّع كلها.
٥. المراجع (أكشنات، رسايل، تاريخ الحالة) بتتنقل للرابح.

**الاستخدام:**
    python scripts/merge_duplicate_leads.py            # معاينة بس
    python scripts/merge_duplicate_leads.py --apply    # التنفيذ

⚠️ خد نسخة احتياطية قبل `--apply`:
    docker exec alsaeb-postgres pg_dump -U alsaeb -t leads alsaeb > leads_backup.sql
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db_client  # noqa: E402
from lead_upsert import PROTECTED, _blank, clean_phone  # noqa: E402

# كل جدول بيشاور على `leads(id)` بعمود `lead_id`. لازم يتنقل قبل ما
# النسخة تتعطّل، وإلا السجل بيفضل متعلّق في ليد محدش شايفه.
#
# ⚠️ النسخة الأولى من القايمة دي كتبتها **من دماغي**: ٦ جداول، تلاتة
# منهم بأسماء غلط (`messages` و`appointments` مش موجودين،
# و`documents` بيستخدم `entity_id`). والسكيما فيها ١٥.
#
# القايمة دلوقتي مولّدة من `schema_local.sql` وقت التشغيل، وفيه
# اختبار بيقارنها بالسكيما — عشان جدول جديد مايفوتش بالسكوت.
CHILD_TABLES = (
    'actions_log', 'email_log', 'invoices', 'lead_handoffs', 'lead_notes',
    'lead_status_history', 'lead_views', 'meta_leadgen_events', 'offers',
    'personal_records', 'quests', 'revenues', 'transactions', 'wa_chats',
    'whatsapp_messages',
)


def _fetch_all(db):
    rows, page, size = [], 0, 1000
    while True:
        res = db.table('leads').select(
            'id, phone_clean, name, email, assigned_to, status, notes, '
            'source, quality, created_at, is_active'
        ).eq('is_active', True).range(page * size, page * size + size - 1).execute()
        batch = res.data or []
        rows.extend(batch)
        if len(batch) < size:
            return rows
        page += 1


def _groups(rows):
    """
    التجميع على **الرقم بعد التوحيد** مش على اللي متخزّن.

    ⚠️ أول نسخة جمّعت على `phone_clean` زي ما هو، فـ`9710501233628`
    و`971501233628` عدّوا كرقمين مختلفين — ١٦ عميل فضلوا مكررين
    بعد الدمج، والفهرس الفريد مشافهمش لأن المفتاح مختلف حرفياً.
    """
    by_phone = {}
    for r in rows:
        key = clean_phone(r.get('phone_clean') or '')
        if key:
            by_phone.setdefault(key, []).append(r)
    return {p: g for p, g in by_phone.items() if len(g) > 1}


def _pick_winner(group):
    """
    بيرجّع: (الرابح، الخاسرين، تحذير|None)

    ⚠️ لو النسخ عند **مناديب مختلفين**، بنختار الأقدم بس بنرجّع تحذير.
    ده مش قرار تقني — ده قرار إنت اللي تاخده، لأن مندوب هيفقد ليد
    هو شغّال عليه.
    """
    ordered = sorted(group, key=lambda r: r.get('created_at') or '')
    owners = {r['assigned_to'] for r in ordered if r.get('assigned_to')}

    warn = None
    if len(owners) > 1:
        warn = f"عند {len(owners)} مناديب مختلفين — راجعه بنفسك"
        winner = next(r for r in ordered if r.get('assigned_to'))
    elif owners:
        winner = next(r for r in ordered if r.get('assigned_to'))
    else:
        winner = ordered[0]

    return winner, [r for r in ordered if r['id'] != winner['id']], warn


#  أسماء مالهاش قيمة — مش صيغة تانية للاسم، دي «مافيش اسم».
#  حفظها في الملاحظات بيملا الملاحظات زبالة.
_JUNK_NAMES = {'', '—', 'unknown', 'no name', 'غير معروف', 'عميل واتساب',
               'عميل', 'test', 'تست'}


def _is_junk(name) -> bool:
    n = (name or '').strip().lower()
    return n in _JUNK_NAMES or len(n) < 2


def _merge_payload(winner, losers):
    updates = {}
    notes = [(winner.get('notes') or '').strip()]
    win_name = (winner.get('name') or '').strip()

    for lo in losers:
        for k, v in lo.items():
            if k in PROTECTED or k == 'notes' or _blank(v):
                continue
            if _blank(winner.get(k)) and _blank(updates.get(k)):
                updates[k] = v

        # ⚠️ الاسم التاني كان بيتمسح خالص لو الرابح ليه اسم. لكن
        # «Mr Zahid» و«زاهد» و«Ms Roqia» و«رقية عبد الرب» نفس الشخص
        # بصيغتين — والمندوب اللي بيدوّر بالإنجليزي مش هيلاقي العربي.
        #
        # فبنحتفظ بيه في الملاحظات: البحث بيوصله، والخانة مابتتلخبطش.
        lo_name = (lo.get('name') or '').strip()
        if lo_name and not _is_junk(lo_name) and lo_name.lower() != win_name.lower():
            alt = f'اسم تاني على نفس الرقم: {lo_name}'
            if alt not in notes:
                notes.append(alt)

        n = (lo.get('notes') or '').strip()
        if n and n not in notes:
            notes.append(n)
    merged = '\n'.join(x for x in notes if x).strip()
    if merged and merged != (winner.get('notes') or '').strip():
        updates['notes'] = merged
    return updates


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true', help='نفّذ فعلاً (الافتراضي معاينة)')
    args = ap.parse_args()

    db_client.init_clients()
    db = db_client.db

    rows = _fetch_all(db)
    groups = _groups(rows)
    extra = sum(len(g) - 1 for g in groups.values())

    print(f"الليدز النشطة : {len(rows)}")
    print(f"أرقام مكررة   : {len(groups)}")
    print(f"نسخ زيادة     : {extra}")
    print('معاينة — مافيش حاجة هتتغيّر' if not args.apply else '⚠️ تنفيذ فعلي')
    print('─' * 60)

    warnings, failed, merged_n, moved_n = [], [], 0, 0

    for phone, group in sorted(groups.items()):
        winner, losers, warn = _pick_winner(group)
        updates = _merge_payload(winner, losers)
        if warn:
            warnings.append((phone, warn, winner['id'], [x['id'] for x in losers]))

        flag = ' ⚠️' if warn else ''
        print(f"\n{phone}  ({len(group)} نسخ){flag}")
        print(f"  يفضل : {winner['id']}  {winner.get('name') or '—'}"
              f"  {'[عند مندوب]' if winner.get('assigned_to') else '[في الأرشيف]'}")
        for lo in losers:
            print(f"  يندمج: {lo['id']}  {lo.get('name') or '—'}")
        if updates:
            print(f"  ينتقل: {', '.join(sorted(updates))}")

        if not args.apply:
            continue

        for lo in losers:
            for t in CHILD_TABLES:
                try:
                    res = db.table(t).update({'lead_id': winner['id']}).eq(
                        'lead_id', lo['id']).execute()
                    # ⚠️ العدّاد كان بيزيد **مع كل نداء ناجح على جدول**
                    # مش مع كل صف. أول تشغيل طبع «اتنقل ٨٤ سجل» وهو
                    # ٢٨ ليد × ٣ جداول شغّالة — ممكن يكون صفر صفوف.
                    # الرقم اللي بيوصف حاجة تانية غير اللي بيدّعيها
                    # أسوأ من مافيش رقم.
                    moved = len(res.data or [])
                    moved_n += moved
                    if moved:
                        print(f"    ↳ {t}: {moved} صف")
                except Exception as e:
                    # سجل مايتنقلش معناه إنه هيتيتم مع النسخة المعطّلة —
                    # فالفشل لازم يبان، مايتبلعش.
                    print(f"    ↯ {t}: {str(e)[:70]}")
        # ⚠️ **الترتيب هنا مش تفصيلة.** الخاسر بيتعطّل الأول، وبعدين
        # الرابح بياخد الرقم الموحّد.
        #
        # أول نسخة عكست الترتيب ووقعت على أول مجموعة:
        #   Key (phone_clean)=(963997155888) already exists
        #
        # السبب: الرابح متخزّن `971963997155888` والخاسر `963997155888`.
        # تحديث الرابح للصيغة الموحّدة والخاسر لسه نشط = الرقمين
        # يتساووا وهما الاتنين تحت الفهرس الفريد.
        #
        # الفهرس الجزئي (`WHERE is_active`) بيسيب الرقم أول ما الخاسر
        # يتعطّل — فالترتيب ده بيخلّي العملية تمشي من غير ما نلغي
        # الحارس.
        for lo in losers:
            db.table('leads').update({
                'is_active': False,
                'notes': f"[مدموج في {winner['id']}]\n{lo.get('notes') or ''}".strip(),
            }).eq('id', lo['id']).execute()
            merged_n += 1

        norm = clean_phone(winner.get('phone_clean') or '')
        if norm and norm != (winner.get('phone_clean') or ''):
            updates['phone_clean'] = norm
        if updates:
            try:
                db.table('leads').update(updates).eq('id', winner['id']).execute()
            except Exception as e:
                # مجموعة واحدة تفشل ماينفعش توقّف الباقي — بس لازم
                # تبان، لأن الرابح ساعتها فضل بالرقم القديم والخاسر
                # اتعطّل، يعني العميل بقى بصيغة واحدة غلط.
                failed.append((phone, winner['id'], str(e)[:120]))
                print(f"  ↯ تحديث الرابح فشل: {str(e)[:90]}")

    print('\n' + '─' * 60)
    if warnings:
        print(f"\n⚠️ {len(warnings)} حالة محتاجة عينك — نفس العميل عند أكتر من مندوب:")
        for phone, warn, wid, lids in warnings:
            print(f"   {phone}: {warn}")
            print(f"      فضل: {wid} | اندمج: {', '.join(lids)}")
        print("   راجعهم في النظام وحوّل الليد للمندوب الصح لو لزم.")

    if failed:
        print(f"\n↯ {len(failed)} مجموعة الرابح فيها متحدّثش — العميل فضل"
              f" بالصيغة القديمة:")
        for phone, wid, err in failed:
            print(f"   {phone} ({wid}): {err}")

    if args.apply:
        print(f"\n✅ اندمج {merged_n} نسخة، واتنقل {moved_n} سجل مرتبط.")
        print("   المدموج معطّل مش متمسوح — `is_active=false`، وينفع يترجع.")
    else:
        print(f"\nمعاينة بس. للتنفيذ: python {sys.argv[0]} --apply")


if __name__ == '__main__':
    main()
