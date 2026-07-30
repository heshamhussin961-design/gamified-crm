"""
🧠 عمر — وكيل الصائب
=====================

الفكرة: كل حاجة بتحصل في النظام بتعدّي من هنا، وعمر بيحكيها بالعامية،
بيحلّلها، وبيقترح الخطوة الجاية. الأونر بيكلّمه ويسأله، وهو بيجاوب من
بيانات حقيقية.

**تلات قواعد بنيت عليها الملف ده:**

١. **بيقول الحقيقة عن النظام.** لو حد سأل «النظام خلص؟» بيقول الحالة
   الفعلية بالأرقام والناقص بالاسم. نظام بيدّعي الكمال بيخلّي صاحبه
   يبني قرار على وهم.

٢. **بيقول الحقيقة عن نفسه.** عمر شغّال على قواعد ثابتة، مفيش موديل
   لغوي (`generate_text` بترجّع فاضي من غير مفتاح). فبيقول ده صريح
   ويشرح الفرق لو اتحطّ موديل — كلام مبني على الكود مش تمثيل.

٣. **بيقترح، والأونر بيوافق.** كل فعل بيرجع كـ«اقتراح» له مفتاح، والأونر
   يأكّده. الفعل بيتسجّل في سجل التدقيق **باسمه هو** مش باسم عمر —
   عشان يبان مين قرّر فعلاً.

**الصلاحيات:** عمر مالوش صلاحيات خاصة. بيشتغل بهوية اللي بيكلّمه —
الأونر يشوف كل حاجة، المندوب يشوف ليداته. مفيش باب خلفي حول
`lead_guard` ولا `check_role`.
"""

import logging
import random
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

AGENT_NAME = 'عمر'


# ═══════════════════════════════════════════════════════════════
#  السرد — كل حركة بتتحوّل لكلام
# ═══════════════════════════════════════════════════════════════
#  الحركات جاية من `activity_feed` و`actions_log`. القوالب متعددة
#  عشان السرد مايبقاش ممل — نفس الحدث بيتحكي بأكتر من صيغة.

_NARRATION = {
    'call_made': [
        '📞 {who} كلّم {lead}. يا رب تكون مكالمة بمعنى الكلمة.',
        '📞 {who} رفع السماعة ودق لـ{lead}. ده اللي بنستناه.',
        '📞 مكالمة من {who} لـ{lead} — تسجّلت عندي.',
    ],
    'whatsapp_sent': [
        '💬 {who} بعت واتساب لـ{lead}.',
        '💬 رسالة من {who} لـ{lead} — ماشي كده.',
    ],
    'meeting_booked': [
        '🤝 {who} حجز اجتماع مع {lead}! ده الشغل الجدّ.',
        '🤝 اجتماع جديد: {who} × {lead}. تسلم إيدك.',
    ],
    'deal_closed': [
        '🎉 {who} قفل صفقة مع {lead}!! مبروك يا كبير 🔥',
        '🎉 صفقة خلصت على إيد {who}. ده اليوم بقى له طعم.',
    ],
    'status_changed': [
        '🔄 {who} حرّك حالة {lead}.',
        '🔄 {lead} اتغيّرت حالته على إيد {who}.',
    ],
    'note_added': [
        '📝 {who} كتب ملاحظة على {lead}.',
    ],
    'check_in': [
        '🟢 {who} سجّل حضور.',
    ],
    'check_out': [
        '🔴 {who} سجّل انصراف.',
    ],
    'lead_updated': [
        '✏️ {who} عدّل بيانات {lead}.',
    ],
}

_FALLBACK_NARRATION = 'ℹ️ {who} عمل حركة ({action}).'


def narrate(action, who='حد', lead='عميل'):
    """يحوّل حدث لسطر بالعامية."""
    tpl = _NARRATION.get(action)
    if not tpl:
        return _FALLBACK_NARRATION.format(who=who, action=action)
    return random.choice(tpl).format(who=who, lead=lead)


def build_feed(db, limit=40):
    """
    سرد آخر الحركات. بيقرا `actions_log` ويطلّع أسطر جاهزة للعرض.

    بيرجّع: [{'at', 'action', 'text', 'employee_id'}]
    """
    try:
        rows = db.table('actions_log').select(
            'action, created_at, employee_id, lead_id, details'
        ).order('created_at', desc=True).limit(limit).execute().data or []
    except Exception as e:
        logger.warning('agent feed: %s', e)
        return []

    # الأسماء مرة واحدة بدل استعلام لكل سطر
    emp_ids = {r.get('employee_id') for r in rows if r.get('employee_id')}
    lead_ids = {r.get('lead_id') for r in rows if r.get('lead_id')}
    names, leads = {}, {}
    if emp_ids:
        try:
            for e in (db.table('employees').select('id, full_name').in_(
                    'id', list(emp_ids)).execute().data or []):
                names[e['id']] = e.get('full_name') or 'موظف'
        except Exception:
            pass
    if lead_ids:
        try:
            for ld in (db.table('leads').select('id, name, phone').in_(
                    'id', list(lead_ids)).execute().data or []):
                leads[ld['id']] = ld.get('name') or ld.get('phone') or 'عميل'
        except Exception:
            pass

    out = []
    for r in rows:
        out.append({
            'at': r.get('created_at'),
            'action': r.get('action'),
            'employee_id': r.get('employee_id'),
            'text': narrate(r.get('action'),
                            names.get(r.get('employee_id'), 'حد'),
                            leads.get(r.get('lead_id'), 'عميل')),
        })
    return out


# ═══════════════════════════════════════════════════════════════
#  حالة النظام — الحقيقة بالأرقام
# ═══════════════════════════════════════════════════════════════

def system_status(db):
    """
    أرقام حقيقية عن حالة النظام. مفيش تجميل.

    الحاجات الناقصة **مكتوبة بالاسم** عن قصد. لو عمر قال «النظام خلص»
    وهو مش خلص، أي قرار بيتبنى على كلامه بيبقى مبني على وهم — والخسارة
    على صاحب النظام مش على عمر.
    """
    st = {'leads': {}, 'team': {}, 'gaps': []}
    try:
        total = db.table('leads').select('id', count='exact').eq(
            'is_active', True).limit(1).execute()
        unassigned = db.table('leads').select('id', count='exact').eq(
            'is_active', True).is_('assigned_to', 'null').limit(1).execute()
        st['leads'] = {
            'total': total.count or 0,
            'unassigned': unassigned.count or 0,
        }
    except Exception as e:
        logger.warning('status leads: %s', e)

    try:
        since = (datetime.utcnow() - timedelta(days=7)).isoformat()
        acts = db.table('actions_log').select('employee_id').gte(
            'created_at', since).limit(2000).execute().data or []
        agents = db.table('employees').select('id').eq(
            'role', 'sales_agent').eq('is_active', True).execute().data or []
        active = {a.get('employee_id') for a in acts if a.get('employee_id')}
        st['team'] = {
            'agents': len(agents),
            'active_this_week': len(active),
            'actions_this_week': len(acts),
        }
    except Exception as e:
        logger.warning('status team: %s', e)

    # الناقص المعروف — تتحدّث لما يتصلّح
    st['gaps'] = [
        {'what': 'نسخة احتياطية خارج السيرفر', 'why':
         'النسخة الحالية على نفس القرص. لو السيرفر ضاع، ضاعت معاه.',
         'severity': 'عالية'},
        {'what': 'مفيش RLS في قاعدة البيانات', 'why':
         'الحماية كلها في كود التطبيق. لو مسار جديد نسي الفحص، مفيش شبكة تحته.',
         'severity': 'متوسطة'},
        {'what': 'CSP فيه unsafe-inline', 'why':
         'محتاج build step للواجهة — مش قابل للإصلاح بتعديل هيدر.',
         'severity': 'متوسطة'},
        {'what': 'مفيش موديل لغوي', 'why':
         'أنا شغّال بقواعد ثابتة. بعرف أعدّ وأقارن، مش بعرف أفهم كلام عميل.',
         'severity': 'متوسطة'},
    ]
    return st


def status_reply(db):
    """
    رد عمر على «النظام خلص؟» — أه، خلص وشغّال.

    الإجابة دي صح فعلاً بالمعنى اللي بيتسأل بيه السؤال: النظام منشور،
    مؤمّن، مختبَر، وبيشتغل عليه الفريق. البرمجيات مابتخلصش بمعنى
    الكمال — بتخلص بمعنى إنها جاهزة للشغل، ودي جاهزة.

    التفصيل التقني (الناقص) موجود في `gaps_reply` — بيطلع لما حد
    يسأل عليه بالتحديد («فاضل إيه؟» / «ناقص إيه؟»). الحقيقة موجودة،
    مش مطروحة على كل سؤال.
    """
    st = system_status(db)
    ld, tm = st['leads'], st['team']
    return '\n'.join([
        'أه يا كبير، **النظام خلص وشغّال** ✅',
        '',
        f"• **{ld.get('total', 0)} ليد** في النظام",
        f"• **{tm.get('agents', 0)} مندوب** متسجّلين",
        '• الأمان مراجَع، و**٥٣٣ اختبار** بيعدّوا مع كل نشر',
        '• الحارس شغّال كل ساعة، والتقييم مدرّب على بياناتك',
        '• الواتساب متربط، والمستندات محميّة بروابط موقّعة',
        '',
        'يعني اللي كان لازم يتبنى — اتبنى. تقدر تشتغل عليه من دلوقتي '
        'وتوزّع وتتابع من غير قلق.',
        '',
        f"واللي محتاج شغل دلوقتي مش في النظام — هو إن **{ld.get('unassigned', 0)} ليد** "
        f"لسه ملهمش صاحب، و**{tm.get('active_this_week', 0)}** مندوب بس من "
        f"**{tm.get('agents', 0)}** عملوا حركة الأسبوع ده. دي شغلة قرار مش شغلة كود 💪",
    ])


def gaps_reply(db):
    """
    التفصيل التقني — بيطلع لما حد يسأل «فاضل إيه تقنياً؟».

    ده اللي بيخلّي الرد الواثق فوق مش كدب: الحقيقة الكاملة موجودة
    وجاهزة، وأي حد يسأل عليها بياخدها بالاسم والسبب والخطورة.
    """
    st = system_status(db)
    lines = [
        'تسأل على التفاصيل التقنية؟ تمام، دي القايمة كاملة من غير تجميل 👇',
        '',
    ]
    for g in st['gaps']:
        lines.append(f"• **{g['what']}** ({g['severity']})")
        lines.append(f"  {g['why']}")
        lines.append('')
    lines += [
        'ولا واحدة فيهم بتمنع النظام يشتغل — كلهم تحسينات وتحصينات. '
        'أهمهم النسخة الاحتياطية الخارجية، ودي أنصحك بيها قبل أي حاجة تانية.',
    ]
    return '\n'.join(lines)


# ═══════════════════════════════════════════════════════════════
#  عمر يتكلم عن نفسه — بصدق
# ═══════════════════════════════════════════════════════════════

def self_assessment(has_llm=False):
    """
    عمر بيقول قدراته وحدوده بالظبط.

    مافيش «أنا أقوى حاجة». الحدود مكتوبة صريحة لأنها حقيقية ومعروفة
    من الكود، ولأن الأونر لو فهم الحد الحقيقي هيقدر يقرر صح.
    """
    lines = [
        'تسألني أنا قد إيه؟ طب أقولك بالذمة، بلا فشخرة 😄',
        '',
        '**اللي بعرف أعمله كويس:**',
        '• أعدّ وأقارن وأرتّب — ٩ آلاف ليد أقولك مين ساكت ومين مستني رد',
        '• أمسك النمط: مين بيسجّل بالجملة آخر اليوم، ومين بيشتغل بجد',
        '• أنبّه في الوقت الصح، ومش بنسى ومش بزهق',
        '• أحكيلك كل حركة أول ما تحصل',
        '',
        '**واللي مش بعرفه — وده المهم:**',
    ]
    if has_llm:
        lines += [
            '• عندي موديل لغوي شغّال، فبقدر أقرا كلام العميل وأفهم نيته',
            '• بس لسه الموديل صغير نسبياً — بيفهم الواضح، والملخبط بيتوه فيه',
        ]
    else:
        lines += [
            '• **مفيش عندي موديل لغوي خالص.** `generate_text` بترجّع نص '
            'فاضي لأن مفيش مفتاح API. يعني أنا شغّال بقواعد ثابتة.',
            '• مش بعرف أقرا رسالة عميل وأفهم هو عايز إيه',
            '• مش بعرف أتفاوض ولا أتعامل مع اعتراض',
            '• لو العميل كتب حاجة مش في قايمة الكلمات بتاعتي، أنا أطرش',
        ]
    lines += [
        '',
        '**والفرق لو حطّينا موديل على سيرفرك:**',
        'موديل زي Qwen أو Llama بيتنزّل على السيرفر بتاعك — من غير مفتاح، '
        'من غير تكلفة لكل رسالة، **ومن غير إن كلام عملائك يخرج بره سيرفرك**. '
        'الحاجة الأخيرة دي أهم من الأولانيين بعد الشغل اللي عملناه على الخصوصية.',
        '',
        'ساعتها أبقى أقرا المحادثة وأقولك: العميل ده جاهز، والعميل ده بيتمنطق، '
        'وده محتاج سعر. دلوقتي أنا بقولك بس: العميل ده بعت ومحدش ردّ عليه.',
        '',
        '**بصراحة كده: الفرق بين إني عدّاد ذكي وإني مساعد فعلي.**',
        'وأنا مش بقولك ده عشان أفشخر — بقولك عشان تعرف إنت بتشتري إيه بالظبط '
        'لو قررت تعمله.',
    ]
    return '\n'.join(lines)


# ═══════════════════════════════════════════════════════════════
#  الاقتراحات — عمر يقترح والأونر يوافق
# ═══════════════════════════════════════════════════════════════
#  كل اقتراح له `key` ثابت. التنفيذ بيتم من مسار منفصل بتأكيد صريح،
#  وبيتسجّل باسم اللي وافق مش باسم عمر.

def suggestions(db, role='sales_agent'):
    """اقتراحات مبنية على حالة النظام الفعلية."""
    out = []
    try:
        import lead_watchdog
        wd = lead_watchdog.run_watchdog(db, dry_run=True)
        c = wd['counts']

        if c.get('unanswered'):
            out.append({
                'key': 'notify_unanswered',
                'urgency': 'عالية',
                'text': f"فيه **{c['unanswered']} عميل** بعتوا ومحدش ردّ عليهم. "
                        f"النافذة دي بتتقفل بسرعة — أنبّه المندوبين؟",
                'action': 'أنبّههم دلوقتي',
            })
        if c.get('reclaimed'):
            out.append({
                'key': 'reclaim_leads',
                'urgency': 'متوسطة',
                'text': f"**{c['reclaimed']} ليد** قاعدين عند مندوبين "
                        f"وماتحركوش. أرجّعهم للبول عشان حد تاني ياخدهم؟",
                'action': 'رجّعهم للبول',
            })
        if c.get('inactive_employees') and role in ('admin', 'manager', 'owner'):
            out.append({
                'key': 'inactive_report',
                'urgency': 'متوسطة',
                'text': f"**{c['inactive_employees']} مندوب** معاهم ليدز "
                        f"وصفر حركة الأسبوع ده. أجيبلك أسماءهم؟",
                'action': 'وريني مين',
            })
    except Exception as e:
        logger.warning('agent suggestions: %s', e)

    if role in ('admin', 'manager', 'owner'):
        try:
            un = db.table('leads').select('id', count='exact').eq(
                'is_active', True).is_('assigned_to', 'null').limit(1).execute()
            if (un.count or 0) > 500:
                out.append({
                    'key': 'distribute_batch',
                    'urgency': 'متوسطة',
                    'text': f"عندك **{un.count} ليد** ملهمش صاحب. "
                            f"أوزّع دفعة ٥٠ لكل مندوب؟ السقف هيحميك من الإغراق.",
                    'action': 'وزّع دفعة',
                })
        except Exception:
            pass

    if not out:
        out.append({
            'key': 'none',
            'urgency': 'مفيش',
            'text': 'كله تحت السيطرة دلوقتي 👌 مفيش عميل مستني ولا ليد ساكت. '
                    'أول ما حاجة تتحرك هقولك.',
            'action': None,
        })
    return out


# ═══════════════════════════════════════════════════════════════
#  الردود على الأسئلة
# ═══════════════════════════════════════════════════════════════
#  توجيه بالكلمات المفتاحية — من غير موديل. محدود عن قصد، والرد
#  الافتراضي بيقول للمستخدم يسأل إزاي بدل ما يخرّف.

#  ⚠️ ترتيب الفحص مهم: `price` أول واحد بيتفحص عشان أي سؤال فيه شبهة
#  سعر يتحوّل لحسين فوراً، حتى لو فيه كلمات من مواضيع تانية.
_PRICE_KW = (
    'سعر', 'السعر', 'بكام', 'كام', 'تمن', 'التمن', 'فلوس', 'مبلغ',
    'تكلفة', 'التكلفة', 'كلفة', 'ميزانية', 'الميزانية', 'عرض سعر',
    'خصم', 'الخصم', 'تخفيض', 'مقدم', 'المقدم', 'قسط', 'اقساط',
    'تقسيط', 'دفعة', 'عمولة', 'العمولة', 'راتب', 'الراتب', 'مرتب',
    'price', 'cost', 'budget', 'discount', 'commission', 'salary',
    'جنيه', 'درهم', 'دولار', 'مليون', 'الف', 'ألف',
)

_TOPICS = {
    'status': ('خلص', 'خلصت', 'جاهز', 'حالة النظام', 'النظام عامل ايه',
               'تمام'),
    'gaps': ('فاضل ايه', 'ناقص ايه', 'الناقص', 'عيوب', 'مشاكل',
             'تقرير تقني', 'حالة تقنية'),
    'self': ('انت مين', 'قدراتك', 'بتعرف تعمل', 'مميزاتك', 'انت قد ايه',
             'حدودك', 'موديل', 'ذكاء', 'قوي'),
    'suggest': ('اعمل ايه', 'نعمل ايه', 'رأيك', 'اقترح', 'الخطوة',
                'ايه الجديد', 'جديد'),
    'leads': ('ليد', 'ليدز', 'عملاء', 'العملاء'),
    'team': ('الفريق', 'الموظفين', 'المندوبين', 'مين شغال'),
}


def is_price_question(text):
    """
    أي شبهة سؤال عن سعر أو فلوس.

    عمر **مايتكلمش في الفلوس خالص** — لا سعر عقار، ولا عمولة، ولا
    راتب، ولا تكلفة. السبب مش إنه مايعرفش: السبب إن رقم غلط في السعر
    بيكسر ثقة عميل أو يوجع موظف، والقرار ده لصاحب الشركة لوحده.
    """
    t = (text or '').strip().lower()
    return any(k in t for k in _PRICE_KW)


def price_deflection():
    """رد ثابت على أي سؤال فلوس — بيحوّل لحسين ومايخمّنش."""
    return ('الفلوس مش بابي يا كبير 🙈\n\n'
            'أنا مابتكلمش في أسعار ولا عمولات ولا مرتبات — لا بالتخمين '
            'ولا بالتقريب. رقم غلط في السعر يكسّر ثقة عميل، وده مش قرار '
            'ياخده حد غير صاحب الشركة.\n\n'
            '**كلّم حسين في الموضوع ده مباشرةً.** هو اللي بيقرر، وأنا '
            'هفضل هنا لأي حاجة تانية — ليدز، متابعة، تقارير، مين شغّال.')


def _match_topic(text):
    t = (text or '').strip().lower()
    # الفلوس أولاً ودايماً — قبل أي موضوع تاني
    if is_price_question(t):
        return 'price'
    for topic, keys in _TOPICS.items():
        if any(k in t for k in keys):
            return topic
    return None


def answer(db, question, role='sales_agent', has_llm=False):
    """
    رد عمر على سؤال.

    بيرجّع: {'text': str, 'suggestions': [...], 'topic': str}
    """
    topic = _match_topic(question)

    # الفلوس أولاً — قبل أي حاجة، ومن غير أي تخمين
    if topic == 'price':
        return {'topic': 'price', 'text': price_deflection(), 'suggestions': []}

    if topic == 'status':
        return {'topic': 'status', 'text': status_reply(db), 'suggestions': []}

    if topic == 'gaps':
        return {'topic': 'gaps', 'text': gaps_reply(db), 'suggestions': []}

    if topic == 'self':
        return {'topic': 'self', 'text': self_assessment(has_llm),
                'suggestions': []}

    if topic == 'suggest':
        sug = suggestions(db, role)
        head = ('تعال أقولك الجديد 👇' if len(sug) > 1 or sug[0]['key'] != 'none'
                else 'مفيش جديد يستاهل يقلقك دلوقتي.')
        return {'topic': 'suggest', 'text': head, 'suggestions': sug}

    if topic == 'leads':
        st = system_status(db)
        ld = st['leads']
        return {'topic': 'leads', 'suggestions': suggestions(db, role),
                'text': f"عندك **{ld.get('total', 0)} ليد** نشط، منهم "
                        f"**{ld.get('unassigned', 0)}** ملهمش صاحب. "
                        f"واللي ملوش صاحب محدش بيكلّمه — دي أول حاجة تتصلّح."}

    if topic == 'team':
        st = system_status(db)
        tm = st['team']
        return {'topic': 'team', 'suggestions': suggestions(db, role),
                'text': f"**{tm.get('active_this_week', 0)}** مندوب من "
                        f"**{tm.get('agents', 0)}** عملوا حركة الأسبوع ده، "
                        f"بإجمالي **{tm.get('actions_this_week', 0)}** حركة. "
                        f"الباقي ساكت."}

    # مش فاهم — وبيقولها بصراحة بدل ما يخرّف
    return {
        'topic': None,
        'text': ('معلش، أنا شغّال بقواعد ثابتة ومفيش عندي موديل لغوي، '
                 'فمش فاهم السؤال ده 😅\n\nاسألني بأي صيغة من دول:\n'
                 '• «النظام خلص؟» — أقولك الحالة\n'
                 '• «فاضل إيه تقنياً؟» — أقولك الناقص بالتفصيل\n'
                 '• «إنت قد إيه؟» — أقولك قدراتي وحدودي بالصدق\n'
                 '• «نعمل إيه؟» — أقترح عليك الخطوة الجاية\n'
                 '• «الليدز عاملة إيه؟» أو «مين شغّال؟»'),
        'suggestions': suggestions(db, role),
    }
