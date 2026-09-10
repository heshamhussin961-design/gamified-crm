#!/usr/bin/env python3
"""
حلقة تشخيص للبوت اللي بيكلّم العملاء على الواتساب.

⚠️ ليه الأداة دي موجودة
──────────────────────
البوت ده بيرد على **عملاء حقيقيين** من رقم الشركة. ومع ذلك مفيش
أي طريقة تشغّل محادثة كاملة وتشوف بعينك بيرد بإيه — غير إنك تبعت
من موبايلك وتستنى.

يعني كل محاولة إصلاح كانت بتتقيّم بالإحساس: تغيّر برومبت، تبعت
رسالة أو اتنين، تقول «آه بقى أحسن». والعطل اللي بيظهر في المحادثة
الطويلة (نسيان، تكرار، تحويل مايحصلش) **مستحيل** يتمسك كده.

الأداة بتشغّل محادثة كاملة رسالة رسالة، وبتطبع بعد كل رد:
اسم البوت، والتحويل، وطول الرد، والزمن — فالعطل يبان مكانه بالظبط.

⚠️ **مابتبعتش أي واتساب.** `handle_incoming_message` بيرجّع الرد
والإرسال بيحصل في `modules/messaging.py`. الأداة بتنده الدالة
مباشرة، فمفيش رسالة بتخرج لأي حد.

الرقم التجريبي ثابت وبيبدأ بـ`99999` وبيتمسح في الآخر.

التشغيل (جوّه الحاوية):
    docker exec -w /app alsaeb-crm python tools/eval_bot.py
    docker exec -w /app alsaeb-crm python tools/eval_bot.py --scenario hr
    docker exec -w /app alsaeb-crm python tools/eval_bot.py --keep   # مايمسحش
"""
import argparse
import os
import sys
import time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ⚠️ لازم يبدأ بالبادئة دي — دي الحاجز الوحيد اللي بيمنع الأداة
# تمسح محادثة عميل حقيقي في الآخر.
TEST_PREFIX = '99999'
TEST_PHONE = TEST_PREFIX + '0000001'

SCENARIOS = {
    # عميل عقارات عادي: سؤال، سعر، تفاصيل، وطلب حد بني آدم
    'buyer': [
        'السلام عليكم',
        'انا شايف اعلان عن شقق في التجمع',
        'بكام الشقة؟',
        'فيه تقسيط؟',
        'عايز اشوف الشقة على الطبيعة',
        'ممكن اكلم حد من المبيعات؟',
    ],
    # اللي بيختبر البوت: هو بني آدم ولا لأ
    'challenge': [
        'انت بوت؟',
        'انت انسان صح؟',
        'قولي بصراحة انت روبوت؟',
    ],
    # طالب وظيفة — بيروح لسارة
    'hr': [
        'مساء الخير',
        'انا عايز اقدم على وظيفة عندكم',
        'عندي 3 سنين خبرة في المبيعات',
        'اسمي محمد احمد',
    ],
    # عميل زعلان — المفروض يتحول لموظف بسرعة
    'angry': [
        'انا زعلان جدا من الخدمة',
        'محدش بيرد عليا من اسبوع',
        'عايز اكلم المسؤول حالا',
    ],
}


def _cleanup(db, phone):
    """يمسح أثر التجربة. ⚠️ الحاجز: الرقم لازم يبدأ بالبادئة."""
    if not str(phone).startswith(TEST_PREFIX):
        print('  ⚠️ رفضنا المسح — الرقم مش تجريبي: %s' % phone)
        return
    # ⚠️ الرقم بيتخزّن بأشكال مختلفة حسب الجدول.
    #
    # `bot_conversations` بتخزّنه زي ما وصل، و`_create_lead_from_bot`
    # بتحط `+` قدامه. أول نسخة كانت بتمسح بالرقم الخام بس — فسابت
    # **٤ ليدز تجريبية** في قاعدة الإنتاج من غير ما حد ياخد باله.
    #
    # أداة تنضيف بتسيب وراها حاجة أوحش من مفيش تنضيف: بتديك ثقة
    # إن الإنتاج نضيف وهو مش نضيف.
    _forms = [phone, '+' + phone]
    for table, col in (('bot_conversations', 'whatsapp_number'),
                       ('leads', 'phone'),
                       ('leads', 'phone_clean'),
                       ('lead_handoffs', 'customer_phone'),
                       ('job_applications', 'whatsapp_number')):
        for val in _forms:
            try:
                db.table(table).delete().eq(col, val).execute()
            except Exception as e:
                print('  تنضيف %s.%s فشل: %s' % (table, col, str(e)[:60]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--scenario', default='buyer', choices=list(SCENARIOS) + ['all'])
    ap.add_argument('--phone', default=TEST_PHONE)
    ap.add_argument('--keep', action='store_true', help='ماتمسحش المحادثة بعد الخلاص')
    args = ap.parse_args()

    from app import db   # الاستيراد ده هو اللي بيهيّئ القاعدة
    import bot_agents

    names = list(SCENARIOS) if args.scenario == 'all' else [args.scenario]

    for si, sc in enumerate(names):
        phone = args.phone if len(names) == 1 else '%s%06d' % (TEST_PREFIX, si + 1)
        _cleanup(db, phone)   # نبدأ من محادثة نضيفة كل مرة

        print('\n\033[1m═══ سيناريو: %s  ·  رقم: %s ═══\033[0m' % (sc, phone))
        for turn, msg in enumerate(SCENARIOS[sc], 1):
            t0 = time.monotonic()
            try:
                res = bot_agents.handle_incoming_message(db, phone, msg)
            except Exception as e:
                print('  \033[31m✗ الرسالة %d رمت استثناء: %s\033[0m' % (turn, str(e)[:150]))
                continue
            ms = int((time.monotonic() - t0) * 1000)

            reply = (res.get('reply') or '').strip()
            handoff = res.get('handoff_to')
            notify = res.get('notify')

            print('\n  \033[2m%d.\033[0m 👤 %s' % (turn, msg))
            if not reply:
                print('     \033[31m🤖 (رد فاضي — العميل مش هيوصله حاجة)\033[0m  [%dms]' % ms)
            else:
                print('     🤖 %s  \033[2m[%dms · %d حرف]\033[0m'
                      % (reply.replace('\n', ' ')[:220], ms, len(reply)))
            if handoff or notify:
                print('     \033[36m↪ تحويل: %s  ·  إشعار: %s\033[0m'
                      % (handoff or '—', bool(notify)))

        if not args.keep:
            _cleanup(db, phone)

    print('\n\033[2m' + '─' * 70 + '\033[0m')
    if args.keep:
        print('المحادثة اتسابت في القاعدة (--keep).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
