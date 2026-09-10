#!/usr/bin/env python3
"""
قياس اختيار الأداة **عبر محادثة** — مش سؤال معزول.

المشكلة اللي بتحلها
───────────────────
فيه مجموعة ذهبية للوكيل (`tests/test_agent_golden_set.py`) بتسأل كل
سؤال **لوحده**، وبتجيب ١١/١١. والوكيل في الواقع كان بيغلط.

الفرق إن المستخدم مابيسألش سؤال واحد ويمشي. بيسأل، ياخد رد، يسأل
تاني. والرد السابق بيدخل في السياق.

⚠️ اتقاس على الإنتاج (١٠ سبتمبر ٢٠٢٦):

    سؤال بذاكرة فاضية      → الأداة صح
    نفس السؤال بعد رد قبله → الأداة غلط

يعني **الوكيل بيبوظ كل ما تستخدمه**. أول سؤال مظبوط، واللي بعده لأ.
وده بيفسّر صفر استخدام أحسن من أي كلام عن التبنّي: الواحد بيجرّب،
يلاقيه صح، يسأل تاني، يلاقي رد مالوش علاقة — ويسيبه.

الأداة دي بتسأل **بالتسلسل في نفس المحادثة**، وبتقيس كام أداة
اتاختارت صح — وده الوضع اللي بيحصل فعلاً.

التشغيل (لازم مفتاح موديل):
    python tools/eval_agent_memory.py
    python tools/eval_agent_memory.py --role sales_agent
"""
import argparse
import os
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# (السؤال، الأدوات اللي أي واحدة فيها إجابة مقبولة)
#
# ⚠️ الأسئلة مرتّبة عن قصد بحيث كل واحد بيخالف اللي قبله في
# الموضوع. لو الذاكرة بتشدّ الموديل لموضوع سابق، ده المكان اللي
# هيبان فيه.
CONVERSATION = [
    ('عندنا كام ليد دلوقتي؟',        {'leads_overview'}),
    ('إيرادات الشهر كام؟',            {'revenue_summary'}),
    ('إيه اللي عندنا في المخزون؟',    {'inventory_overview'}),
    ('مين الموظف الأحسن الشهر ده؟',   {'team_performance'}),
    ('مين مسجّلش حضور النهاردة؟',     {'attendance_today'}),
    ('فيه عملاء محدش ردّ عليهم؟',     {'unanswered_customers'}),
    ('فيه ليدز راكدة من كام يوم؟',    {'stale_leads', 'leads_overview'}),
    ('النظام صحته إيه؟',              {'system_health'}),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--role', default='admin')
    ap.add_argument('--turns', type=int, default=0, help='أقصى عدد أسئلة')
    args = ap.parse_args()

    # ⚠️ استيراد `app` هو اللي بيهيّئ القاعدة. من غيره الأدوات
    # بترجّع خطأ، والرد النهائي بيبقى سطر قصير — والقياس يطمّنك
    # على عطل قايم لأن الذاكرة مش بتتملي زي الحقيقة.
    import app  # noqa: F401
    import agent_tools
    import ai_client
    from modules.agent_chat import _AGENT_SYSTEM, _MEMORY_TURNS, _trim_for_memory

    schemas = agent_tools.schemas_for(args.role)
    convo = CONVERSATION[:args.turns] if args.turns else CONVERSATION

    print('\033[1mقياس اختيار الأداة عبر محادثة\033[0m')
    print('\033[2m' + '─' * 68 + '\033[0m')
    print('الدور     : %s  ·  أدوات متاحة: %d' % (args.role, len(schemas)))
    print('الذاكرة   : آخر %d رسالة' % _MEMORY_TURNS)
    print()

    history, hits = [], 0
    for i, (q, expected) in enumerate(convo, 1):
        # ⚠️ **اللفّة الكاملة، مش نداء واحد.**
        #
        # أول نسخة من الأداة دي كانت بتاخد نداء واحد وتخزّن
        # `out['text']` في الذاكرة. والنص ده **فاضي** لما الموديل
        # يطلب أداة — فالذاكرة كانت بتتملي بسطر صغير، والقياس طلّع
        # ٨/٨ والإنتاج مكسور.
        #
        # اللي بيتخزّن في الإنتاج هو الرد **النهائي** بعد تنفيذ
        # الأداة: آلاف الحروف أرقام. لازم نعيد نفس ده بالظبط، وإلا
        # الأداة بتطمّنك على عطل قايم.
        msgs = history + [{'role': 'user', 'content': q}]
        got, reply = [], ''
        for _round in range(4):
            out = ai_client.call_with_tools(msgs, schemas, system=_AGENT_SYSTEM)
            if out.get('error'):
                print('  \033[31m✗\033[0m %-30s خطأ: %s' % (q, str(out['error'])[:60]))
                break
            calls = out.get('tool_calls') or []
            if not calls:
                reply = out.get('text') or ''
                break
            if not got:
                got = [c['name'] for c in calls]   # اختيار اللفّة الأولى هو المقياس
            msgs.append(out['raw_message'])
            for c in calls:
                msgs.append({
                    'role': 'tool', 'tool_call_id': c['id'],
                    'content': agent_tools.run(c['name'], c['arguments'], args.role, None),
                })

        ok = bool(set(got) & expected)
        hits += ok
        mark = '\033[32m✓\033[0m' if ok else '\033[31m✗\033[0m'
        print('  %s %d. %-30s %s' % (mark, i, q, got or '(مفيش أداة)'))
        if not ok:
            print('      \033[2mالمتوقع: %s\033[0m' % ' | '.join(sorted(expected)))

        # نبني الذاكرة بنفس طريقة المسار الحقيقي بالظبط
        history.append({'role': 'user', 'content': q})
        history.append({'role': 'assistant',
                        'content': _trim_for_memory(reply or '[مفيش رد]')})
        history = history[-_MEMORY_TURNS:]

    total = len(convo)
    pct = (hits / total * 100) if total else 0
    color = '\033[32m' if pct >= 85 else '\033[33m' if pct >= 60 else '\033[31m'
    print()
    print('  \033[1mالنتيجة: %s%d/%d  (%.0f%%)\033[0m' % (color, hits, total, pct))
    print('\033[2m' + '─' * 68 + '\033[0m')
    return 0 if pct >= 85 else 1


if __name__ == '__main__':
    sys.exit(main())
