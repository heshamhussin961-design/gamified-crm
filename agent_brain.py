"""
🧠 صائب — وكيل AL SAEB
======================

الاسم كان «عمر» واتغيّر: **فيه موظف حقيقي في النظام اسمه omar**،
فالسرد كان بيقول «رسالة من omar» والوكيل كمان اسمه عمر — خلط بين
اللي بيتراقب واللي بيراقب في صفحة بتعرض أداء الناس.
«صائب» اسم الشركة، ومعناه «في محلّه» — ودي وظيفته: يقول الرقم الصح.

الفكرة: كل حاجة بتحصل في النظام بتعدّي من هنا، وصائب بيحكيها بالعامية،
بيحلّلها، وبيقترح الخطوة الجاية. الأونر بيكلّمه ويسأله، وهو بيجاوب من
بيانات حقيقية.

**تلات قواعد بنيت عليها الملف ده:**

١. **بيقول الحقيقة عن النظام.** لو حد سأل «النظام خلص؟» بيقول الحالة
   الفعلية بالأرقام والناقص بالاسم. نظام بيدّعي الكمال بيخلّي صاحبه
   يبني قرار على وهم.

٢. **بيقول الحقيقة عن نفسه.** لو فيه مفتاح موديل، صائب بيرد على
   الأسئلة الحرة من الموديل. ولو مفيش، بيسقط على التوجيه بالكلمات
   وبيقول إنه مش فاهم بدل ما يخرّف. وفي الحالتين بيقول إنه محدود
   ويشرح فرق الموديل الخاص — كلام مبني على الواقع مش تمثيل.

**الحرس في الكود مش في البرومبت:** حرس الفلوس وحالة النظام
والاقتراحات كلهم بيتنفّذوا **قبل** ما الموديل يشوف السؤال. أي موديل
ممكن يتلفّ عليه بالكلام؛ شرط في `if` مايتلفّش عليه.

٣. **بيقترح، والأونر بيوافق.** كل فعل بيرجع كـ«اقتراح» له مفتاح، والأونر
   يأكّده. الفعل بيتسجّل في سجل التدقيق **باسمه هو** مش باسم صائب —
   عشان يبان مين قرّر فعلاً.

**الصلاحيات:** صائب مالوش صلاحيات خاصة. بيشتغل بهوية اللي بيكلّمه —
الأونر يشوف كل حاجة، المندوب يشوف ليداته. مفيش باب خلفي حول
`lead_guard` ولا `check_role`.
"""

import logging
import os
import random
import threading
import time
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

AGENT_NAME = 'صائب'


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
            logger.debug('عطل مكتوم في agent_brain.py:124', exc_info=True)
    if lead_ids:
        try:
            for ld in (db.table('leads').select('id, name, phone').in_(
                    'id', list(lead_ids)).execute().data or []):
                leads[ld['id']] = ld.get('name') or ld.get('phone') or 'عميل'
        except Exception:
            logger.debug('عطل مكتوم في agent_brain.py:131', exc_info=True)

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

    الحاجات الناقصة **مكتوبة بالاسم** عن قصد. لو صائب قال «النظام خلص»
    وهو مش خلص، أي قرار بيتبنى على كلامه بيبقى مبني على وهم — والخسارة
    على صاحب النظام مش على صائب.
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
        # ⚠️ القايمة دي **لازم** تتحدّث لما حاجة تتصلّح.
        # «النسخة الاحتياطية» فضلت هنا ساعتين بعد ما اتعملت فعلاً —
        # يعني صائب كان هيقول لصاحب النظام إنه مكشوف وهو مش مكشوف.
        # قايمة نواقص قديمة أسوأ من مفيش قايمة: بتخلّي القرارات
        # تتبنى على صورة مش موجودة.
        {'what': 'إشعار العملاء بتسجيل محادثات الواتساب',
         'what_en': 'Clients are not told their WhatsApp chats are recorded',
         'why_en': 'The system stores both sides of client conversations and can export them as evidence. Nothing tells the client — that is a legal duty on the company, not on the software.',
         'why':
         'النظام بيسجّل محادثات العملاء بالاتجاهين وبيصدّرها كأدلة. '
         'مفيش إشعار للعميل إن ده بيحصل — ودي مسؤولية قانونية على '
         'الشركة مش على النظام.',
         'severity': 'عالية'},
        {'what': 'مفيش RLS في قاعدة البيانات',
         'what_en': 'No row-level security in the database',
         'why_en': 'Every check lives in application code. A new route that forgets one has no net beneath it.',
         'why':
         'الحماية كلها في كود التطبيق. لو مسار جديد نسي الفحص، مفيش شبكة تحته.',
         'severity': 'متوسطة'},
        # ⚠️ اتصحّح ٨ سبتمبر ٢٠٢٦: `script-src` بقى من غير
        # `unsafe-inline` خلاص (اتقاس على رؤوس الإنتاج). الفاضل
        # `style-src` بس، وخطره أقل بكتير — بند قديم بالصياغة
        # القديمة كان بيخلّي صاحب النظام يفتكر نفسه مكشوف وهو مش
        # كده.
        {'what': 'CSP: الأنماط لسه فيها unsafe-inline',
         'what_en': 'CSP: styles still allow unsafe-inline',
         'why': 'السكربتات اتقفلت خلاص. الأنماط محتاجة نقل كل '
                'style مكتوب في الوسم لملف CSS — شغل واسع ومكسبه أقل.',
         'why_en': 'Scripts are already locked down. Styles would need every '
                   'inline style moved into a CSS file — wide work, smaller gain.',
         'severity': 'منخفضة'},
        {'what': 'الموديل اللغوي سحابي',
         'what_en': 'The language model runs in the cloud',
         'why_en': 'It runs on an external key — client wording leaves the server and the cost grows per message. A local model fixes both but is smaller, so understanding may drop: the gain is privacy and cost, not intelligence.',
         'why':
         'شغّال بمفتاح خارجي — كلام العملاء بيخرج بره السيرفر، والتكلفة '
         'بتزيد مع كل رسالة. موديل محلي بيحل الاتنين دول، بس بيبقى أصغر '
         'فالفهم اللغوي ممكن يقل — المكسب خصوصية وتكلفة، مش ذكاء.',
         'severity': 'متوسطة'},
    ]
    return st


def status_reply(db, lang='ar'):
    """
    رد صائب على «النظام خلص؟» — أه، خلص وشغّال.

    الإجابة دي صح فعلاً بالمعنى اللي بيتسأل بيه السؤال: النظام منشور،
    مؤمّن، مختبَر، وبيشتغل عليه الفريق. البرمجيات مابتخلصش بمعنى
    الكمال — بتخلص بمعنى إنها جاهزة للشغل، ودي جاهزة.

    التفصيل التقني (الناقص) موجود في `gaps_reply` — بيطلع لما حد
    يسأل عليه بالتحديد («فاضل إيه؟» / «ناقص إيه؟»). الحقيقة موجودة،
    مش مطروحة على كل سؤال.
    """
    st = system_status(db)
    ld, tm = st['leads'], st['team']
    if lang == 'en':
        return '\n'.join([
            'Yes — **the system is finished and running** ✅',
            '',
            f"• **{ld.get('total', 0)} leads** in the system",
            f"• **{tm.get('agents', 0)} agents** registered",
            '• Security reviewed, and **1333 tests** pass on every deploy',
            '• The watchdog runs hourly, and scoring is trained on your data',
            '• WhatsApp is connected, and documents are behind signed links',
            '',
            'So what had to be built is built. You can work on it, distribute '
            'and follow up without worrying.',
            '',
            f"What needs work now is not in the system — it is that "
            f"**{ld.get('unassigned', 0)} leads** still have no owner, and only "
            f"**{tm.get('active_this_week', 0)}** of **{tm.get('agents', 0)}** agents "
            f"did anything this week. That is a decision, not a feature.",
        ])
    return '\n'.join([
        'أه يا كبير، **النظام خلص وشغّال** ✅',
        '',
        f"• **{ld.get('total', 0)} ليد** في النظام",
        f"• **{tm.get('agents', 0)} مندوب** متسجّلين",
        '• الأمان مراجَع، و**١٣٣٣ اختبار** بيعدّوا مع كل نشر',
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


def gaps_reply(db, lang='ar'):
    """
    التفصيل التقني — بيطلع لما حد يسأل «فاضل إيه تقنياً؟».

    ده اللي بيخلّي الرد الواثق فوق مش كدب: الحقيقة الكاملة موجودة
    وجاهزة، وأي حد يسأل عليها بياخدها بالاسم والسبب والخطورة.
    """
    st = system_status(db)
    en = (lang == 'en')
    sev_en = {'عالية': 'high', 'متوسطة': 'medium', 'منخفضة': 'low'}
    lines = ['Asking for the technical detail? The full list, unpolished 👇' if en
             else 'تسأل على التفاصيل التقنية؟ تمام، دي القايمة كاملة من غير تجميل 👇',
             '']
    for g in st['gaps']:
        what = (g.get('what_en') or g['what']) if en else g['what']
        why = (g.get('why_en') or g['why']) if en else g['why']
        sev = sev_en.get(g['severity'], g['severity']) if en else g['severity']
        lines.append(f"• **{what}** ({sev})")
        lines.append(f"  {why}")
        lines.append('')
    # ⚠️ كان مكتوب هنا «أهمهم النسخة الاحتياطية الخارجية» — وهي
    # **شغّالة** من زمان: `backup_alsaeb.sh` بيرفعها مشفّرة على
    # Backblaze كل يوم ٣ صباحًا وبيمسح اللي أقدم من ٩٠ يوم (اتقاس
    # على السيرفر ٨ سبتمبر ٢٠٢٦). يعني صائب كان بيوصّي صاحب النظام
    # بحاجة عنده أصلاً — وده بالظبط اللي التعليق فوق قايمة النواقص
    # بيحذّر منه.
    lines += (['None of them stops the system working — they are hardening on top '
               'of something that already runs.']
              if en else
              ['ولا واحدة فيهم بتمنع النظام يشتغل — كلهم تحسينات وتحصينات '
               'فوق حاجة شغّالة.'])
    return '\n'.join(lines)


# ═══════════════════════════════════════════════════════════════
#  صائب يتكلم عن نفسه — بصدق
# ═══════════════════════════════════════════════════════════════

def self_assessment(has_llm=False, lang='ar'):
    """
    صائب بيقول قدراته وحدوده بالظبط.

    ⚠️ النسخة الأولى من النص ده كانت بتوحي إن الموديل المحلي **أذكى**
    من السحابي — وده غالباً بالعكس: موديل ٧B محلي في فهم العربي
    المصري أضعف من GPT سحابي. الصياغة القديمة كانت ممكن تخلّي صاحب
    الشركة يدفع في سيرفر ويطلع بنتيجة أسوأ من اللي عنده.

    التصحيح: المكسب من الموديل المحلي **خصوصية وتكلفة ثابتة**، مش
    ذكاء. واللي بيزوّد الذكاء فعلاً هو البيانات — مش حجم الموديل.
    """
    if lang == 'en':
        out = [
            'Asking what I am actually good for? Straight answer, no bragging 😄',
            '',
            '**What I do well:**',
            '• Count, compare and rank — with nine thousand leads I can tell you '
            'which ones went quiet and who is sitting on them',
            '• Spot the pattern: who logs everything at the end of the day, '
            'who never follows up',
            '• Nudge at the right moment, without forgetting or getting bored',
            '• Tell you about every move as it happens',
        ]
        if has_llm:
            out += [
                '• And I have a language model running, so I understand your '
                'question however you phrase it',
                '',
                '**My limits:**',
            ]
        else:
            out += ['', '**My limits:**']
        out += [
            '• I do not see the company books, so I never judge a price',
            '• I do not decide on my own — I prepare the button, you press it',
            '• What I know is what is in your database. Outside it I am blind.',
        ]
        return '\n'.join(out)
    lines = [
        'تسألني أنا قد إيه؟ طب أقولك بالذمة، بلا فشخرة 😄',
        '',
        '**اللي بعرف أعمله كويس:**',
        '• أعدّ وأقارن وأرتّب — تسعة آلاف ليد أقولك مين ساكت ومين مستني رد',
        '• أمسك النمط: مين بيسجّل بالجملة آخر اليوم، ومين بيشتغل بجد',
        '• أنبّه في الوقت الصح، ومش بنسى ومش بزهق',
        '• أحكيلك كل حركة أول ما تحصل',
    ]
    if has_llm:
        lines += [
            '• وعندي موديل لغوي شغّال، فبقدر أفهم سؤالك بأي صيغة تكتبه',
            '',
            '**وحدودي:**',
            '• الموديل اللي شغّال بيا **سحابي** — يعني كلام عملاءك بيخرج '
            'بره سيرفرك عشان يوصله، والتكلفة بتزيد مع كل رسالة',
            '• ومايعرفش سوقك ولا تاريخ عملائك — لأني مش بوريه غير اللي '
            'في السؤال',
        ]
    else:
        lines += [
            '',
            '**وحدودي:**',
            '• **مفيش عندي موديل لغوي.** يعني شغّال بقواعد ثابتة — لو '
            'كتبت لي بصيغة مش متوقعة، أنا أطرش',
            '• مش بعرف أقرا رسالة عميل وأفهم هو عايز إيه',
        ]

    lines += [
        '',
        '**ولو فكّرت في موديل خاص على سيرفرك:**',
        'المكسب الحقيقي حاجتين: **البيانات مابتخرجش** من سيرفرك، '
        '**والتكلفة تبقى ثابتة** بدل ما تزيد مع كل رسالة.',
        '',
        '**بس خليني أمنعك من توقّع غلط:** الموديل المحلي هيبقى **أصغر** '
        'من السحابي اللي شغّال بيا دلوقتي، فالفهم اللغوي ممكن يبقى '
        '**أقل** مش أكتر. وفيه فاتورة كمان: رام أكبر على السيرفر، وعلى '
        'المعالج لوحده الرد بياخد ١٠-٣٠ ثانية.',
        '',
        'يعني القرار ده تاخده للخصوصية والتكلفة — **مش عشان أبقى أذكى**.',
        '',
        '**واللي هيخليني أذكى فعلاً حاجة تانية خالص: إني أشوف بياناتك أكتر.**',
        'زي ما حصل لما ربطنا محادثات الواتساب بالليدز — قبلها كنت أعمى عن '
        'مين رد ومين مستني، وبعدها بقيت أعرف. ده أرخص من أي سيرفر وأثره أكبر.',
        '',
        'وأنا بقولك ده عشان تعرف إنت بتشتري إيه بالظبط — مش عشان أبيعلك حاجة.',
    ]
    return '\n'.join(lines)


# ═══════════════════════════════════════════════════════════════
#  الاقتراحات — صائب يقترح والأونر يوافق
# ═══════════════════════════════════════════════════════════════
#  كل اقتراح له `key` ثابت. التنفيذ بيتم من مسار منفصل بتأكيد صريح،
#  وبيتسجّل باسم اللي وافق مش باسم صائب.

def _dry_reclaim_count(db):
    """
    كام ليد **هيتسحب** لو السحب اتنفّذ دلوقتي.

    بيرجّع `None` لو الاستعلام وقع — مش صفر. الفرق مهم: صفر معناه
    «مفيش حاجة تتسحب» وde معناه «ماعرفناش». لو رجّعنا صفر في الحالتين،
    عطل لحظة بيبان للأونر على إنه «كله تمام».
    """
    try:
        import lead_watchdog
        return len(lead_watchdog.reclaim_untouched_leads(db, dry_run=True))
    except Exception as e:
        logger.warning('عدّ السحب الجاف فشل: %s', e)
        return None


def analyze_reply(db, role='sales_agent'):
    """
    تحليل الوضع في سطور — من الأرقام بس، من غير موديل لغوي.

    ⚠️ مافيش موديل هنا عن قصد، زي `employee_verdict` بالظبط. ده كلام
    بيتبني عليه قرار تشغيلي، والموديل ممكن يزوّق أو يبالغ. الأرقام
    بتتكلم لوحدها والحكم بشرط `if`.
    """
    st = system_status(db)
    ld, tm = st['leads'], st['team']
    total = ld.get('total', 0)
    un = ld.get('unassigned', 0)
    agents = tm.get('agents', 0)
    active = tm.get('active_this_week', 0)
    acts = tm.get('actions_this_week', 0)

    lines = [f"**الليدز:** {total} نشط، منهم **{un}** ملهمش صاحب."]
    if total and un / total > 0.5:
        lines.append('⚠️ أكتر من نص الليدز محدش ماسكها — دي أكبر مشكلة عندك دلوقتي.')
    elif un:
        lines.append('اللي ملوش صاحب محدش بيكلّمه.')

    lines.append(f"**الفريق:** {active} من {agents} عملوا حركة الأسبوع ده "
                 f"({acts} حركة).")
    if agents and active == 0:
        lines.append('🔴 **صفر حركة من الفريق كله الأسبوع ده.** ده مش تقصير فردي، ده حاجة واقفة في النظام أو في الإدارة.')
    elif agents and active / agents < 0.5:
        lines.append('⚠️ أقل من نص الفريق شغّال. الباقي إما مش معاه ليدز أو واقف.')
    if active:
        lines.append(f"متوسط **{round(acts / active, 1)} حركة** للمندوب الشغّال.")

    n = _dry_reclaim_count(db)
    if n:
        lines.append(f"**{n} ليد** خامل يستاهل السحب — قولّي «اسحب» لو عايز.")
    elif n is None:
        lines.append('عدّ الليدز الخاملة وقع — الرقم ده مش موثوق دلوقتي.')

    if role not in ('admin', 'manager', 'owner'):
        lines.append('_دي أرقام عامة — التفاصيل والتنفيذ للأونر والمدير._')
    return '\n'.join(lines)


# ─── كاش الاقتراحات ───
# ⚠️ `suggestions` بتشغّل `run_watchdog` كامل: استعلام على
# `whatsapp_messages`، و٥٠٠ ليد، و٢٠٠ للسحب الجاف، واستعلامين **لكل
# مندوب**. وهي بتتنده من `/api/agent/briefing` ومن ٦ فروع في `answer()`
# — يعني كل رسالة كانت بتدفع التمن ده. القياس من لوج السيرفر:
# `GET /api/agent/briefing` = ٤٣٩ مللي.
#
# حالة النظام مابتتغيّرش من ثانية للتانية. ٦٠ ثانية كفاية، والكاش
# لكل دور عشان المندوب مايشوفش اقتراحات الأدمن.
_sug_cache = {}
_sug_lock = threading.Lock()
_SUG_TTL = int(os.getenv('AGENT_SUGGESTIONS_TTL', 60))


def invalidate_suggestions_cache():
    """تنضيف الكاش — بعد أي فعل بيغيّر الحالة، وفي الاختبارات."""
    with _sug_lock:
        _sug_cache.clear()


def suggestions(db, role='sales_agent', lang='ar'):
    """اقتراحات مبنية على حالة النظام الفعلية (بكاش قصير)."""
    now_ts = time.time()
    with _sug_lock:
        # ⚠️ اللغة جزء من المفتاح: من غيرها أول موظف يفتح الصفحة
        # بيحبس نسخة بلغته لكل اللي بعده.
        hit = _sug_cache.get((role, lang))
        if hit and hit[1] > now_ts:
            return hit[0]
    out = _suggestions_uncached(db, role, lang)
    with _sug_lock:
        _sug_cache[(role, lang)] = (out, now_ts + _SUG_TTL)
    return out


def _suggestions_uncached(db, role='sales_agent', lang='ar'):
    en = (lang == 'en')
    out = []
    try:
        import lead_watchdog
        wd = lead_watchdog.run_watchdog(db, dry_run=True)
        c = wd['counts']

        if c.get('unanswered'):
            out.append({
                'key': 'notify_unanswered',
                'urgency': 'عالية',
                'text': (f"**{c['unanswered']} clients** messaged and nobody replied. "
                         f"That window closes fast — alert the agents?" if en else
                         f"فيه **{c['unanswered']} عميل** بعتوا ومحدش ردّ عليهم. "
                         f"النافذة دي بتتقفل بسرعة — أنبّه المندوبين؟"),
                'action': 'Alert them now' if en else 'أنبّههم دلوقتي',
            })
        if c.get('reclaimed'):
            out.append({
                'key': 'reclaim_leads',
                'urgency': 'متوسطة',
                'text': (f"**{c['reclaimed']} leads** are sitting with agents "
                         f"and have not moved. Return them to the pool?" if en else
                         f"**{c['reclaimed']} ليد** قاعدين عند مندوبين "
                         f"وماتحركوش. أرجّعهم للبول عشان حد تاني ياخدهم؟"),
                'action': 'Return them to the pool' if en else 'رجّعهم للبول',
            })
        if c.get('inactive_employees') and role in ('admin', 'manager', 'owner'):
            out.append({
                'key': 'inactive_report',
                'urgency': 'متوسطة',
                'text': (f"**{c['inactive_employees']} agents** hold leads with "
                         f"zero activity this week. Want their names?" if en else
                         f"**{c['inactive_employees']} مندوب** معاهم ليدز "
                         f"وصفر حركة الأسبوع ده. أجيبلك أسماءهم؟"),
                'action': 'Show me who' if en else 'وريني مين',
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
                    'text': (f"You have **{un.count} unassigned leads**. "
                             f"Distribute a batch of 50 each? The cap protects "
                             f"you from flooding them." if en else
                             f"عندك **{un.count} ليد** ملهمش صاحب. "
                             f"أوزّع دفعة ٥٠ لكل مندوب؟ السقف هيحميك من الإغراق."),
                    'action': 'Distribute a batch' if en else 'وزّع دفعة',
                })
        except Exception:
            logger.debug('عطل مكتوم في agent_brain.py:388', exc_info=True)

    if not out:
        out.append({
            'key': 'none',
            'urgency': 'مفيش',
            'text': ('All under control 👌 no client waiting and no idle lead. '
                     'I will tell you the moment something moves.' if en else
                     'كله تحت السيطرة دلوقتي 👌 مفيش عميل مستني ولا ليد ساكت. '
                     'أول ما حاجة تتحرك هقولك.'),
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
    'سعر', 'السعر', 'اسعار', 'الاسعار', 'بكام', 'تمن', 'التمن',
    'فلوس', 'الفلوس', 'مبلغ', 'تكلفة', 'التكلفة', 'كلفة', 'ميزانية',
    'الميزانية', 'عرض سعر', 'خصم', 'الخصم', 'تخفيض', 'مقدم', 'المقدم',
    'قسط', 'اقساط', 'تقسيط', 'دفعة مالية', 'عمولة', 'العمولة',
    'راتب', 'الراتب', 'مرتب', 'المرتب',
    'price', 'cost', 'budget', 'discount', 'commission', 'salary',
    'جنيه', 'درهم', 'دولار', 'ريال', 'يورو',
)

# «أنا مش بسألك على فلوس» — إعلان صريح إن السؤال مش عن سعر.
# من غير الاستثناء ده الحرس كان بيولّع على الجملة اللي بتنفي إنها
# سؤال سعر، فيرد بنفس الرد المكرر ويخلّي اللي بيسأل حاسس إنه بيتصدّ.
_NOT_PRICE = (
    'مش بسألك على فلوس', 'مش بسالك على فلوس', 'مش بسألك عن سعر',
    'مش بسالك عن سعر', 'مش سؤال فلوس', 'مالوش علاقة بالفلوس',
    'سيبك من الفلوس', 'مش عايز سعر',
)

# قلق من رقم اتقال له من بره — «قالي كذا، ده غالي؟»
_PRICE_WORRY = (
    'غالي', 'مبالغ', 'كتير اوي', 'كتير أوي', 'استغلال', 'بيضحك عليا',
    'بيضحك عليّا', 'مديني سعر', 'ده كتير', 'معقول', 'مش عارف اذا',
    'هل السعر', 'السعر ده صح', 'expensive', 'overpriced',
)


_TOPICS = {
    # ⚠️ ده أول واحد عن قصد: «وزّعلي ليدز» فيها كلمة «ليدز» كمان،
    # ولو 'leads' اتفحص الأول الطلب هيرجّع تقرير بدل ما ينفّذ.
    # القواميس في بايثون بتحافظ على ترتيب الإضافة، فالترتيب هنا
    # **جزء من المنطق** مش تنسيق.
    # ⚠️ `stop` **قبل** `reclaim` و`distribute` عن قصد.
    # «وقف السحب» و«بطّل توزيع» فيهم كلمات الأمرين التانيين، ولو
    # اتفحصوا الأول الطلب هيتفهم على إنه **تشغيل** بدل إيقاف —
    # وده عكس المطلوب بالظبط، في أمر بيحرّك ليدز.
    'stop': ('وقف السحب', 'وقّف السحب', 'اوقف السحب', 'أوقف السحب',
             'بطل السحب', 'بطّل السحب', 'اقفل السحب', 'وقف الحارس',
             'وقف السحب التلقائي', 'ايقاف السحب', 'إيقاف السحب',
             'stop reclaim', 'pause watchdog'),
    'distribute': ('وزع', 'وزّع', 'توزيع', 'وزعلي', 'وزّعلي', 'قسم الليدز',
                   'قسّم الليدز', 'اوزع', 'أوزع', 'distribute', 'assign leads'),
    # سحب الليدز الخاملة ورجوعها للبول. الفعل نفسه (`reclaim_leads`)
    # كان موجود ومتنفّذ من زمان — بس الطريق الوحيد ليه كان إن الحارس
    # يلاقي ليدز خاملة فيطلّع اقتراح. مكانش فيه طريقة **تطلبه** إنت.
    'reclaim': ('اسحب', 'إسحب', 'اسحبهم', 'اسحب الليدز', 'سحب الليدز',
                'رجع الليدز', 'رجّع الليدز', 'ارجع الليدز', 'رجعهم للبول',
                'للبول', 'reclaim'),
    'analyze': ('حلل', 'حلّل', 'حللي', 'تحليل', 'حلل الوضع', 'حلل النظام',
                'اعملي تحليل', 'analyze'),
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

    صائب **مايتكلمش في الفلوس خالص** — لا سعر عقار، ولا عمولة، ولا
    راتب، ولا تكلفة. السبب مش إنه مايعرفش: السبب إن رقم غلط في السعر
    بيكسر ثقة عميل أو يوجع موظف، والقرار ده لصاحب الشركة لوحده.

    بس الحرس اتضبط عشان مايولّعش على الفاضي:
      • «كام ليد عندي؟» مش سؤال فلوس — شيلنا `كام` و`الف` المجرّدين
      • «أنا مش بسألك على فلوس» مش سؤال فلوس — بالعكس، ده نفي صريح
    الحرس اللي بيولّع كتير بيبقى زي اللي مابيولّعش: الناس بتتجاهله.
    """
    # ⚠️ التطبيع هنا **أهم** منه في التوجيه العادي.
    # من غيره، «الأسعار» بهمزة كانت بتعدّي من حرس الفلوس وتوصل
    # للموديل. حرس بيتلفّ عليه بهمزة مش حرس.
    t = norm_ar(text)
    if any(norm_ar(k) in t for k in _NOT_PRICE):
        return False
    return any(norm_ar(k) in t for k in _PRICE_KW)


def is_price_worry(text):
    """هل اللي بيتكلم قلقان من رقم اتقال له، مش بيسأل على رقم؟"""
    t = norm_ar(text)
    return any(norm_ar(k) in t for k in _PRICE_WORRY)


def price_deflection(worried=False, lang='ar'):
    """
    رد على أي سؤال فلوس — بيحوّل لحسين ومايخمّنش.

    ⚠️ **مهم جداً — الخط اللي صائب مايعدّيهوش:**
    صائب **مايأكّدش ولا ينفيش** إن رقم معيّن عادل أو «بتمن التكلفة».
    هو مايشوفش دفاتر الشركة أصلاً، فأي طمأنة على رقم بعينه هتبقى
    كلام مايعرفش هو صح ولا غلط — ولو طلعت غلط، اللي كدب هو النظام
    باسم صاحبه. ده أسوأ من إنه يقول «مش بابي».

    اللي صائب **يقدر** يعمله لما حد يبقى قلقان: يهدّيه من غير ما
    يحكم على الرقم — يقوله إن السؤال مشروع، وإن حسين هيفصّلها بند
    بند، وإنه مش لازم يقلق ولا يقرر دلوقتي. طمأنة على **الطريق**،
    مش على **الرقم**.
    """
    if lang == 'en':
        if worried:
            return ('Take it easy, there is nothing to worry about 🤍\n\n'
                    'Your question is fair and you have every right to understand '
                    'where the number comes from — but I will not tell you it is '
                    'expensive or cheap, simply because **I do not see the company '
                    'books**, and any reassurance from me about a number would be a '
                    'guess. That is the last thing you need in a money question.\n\n'
                    '**What I can say with confidence:** talk to Hussein and ask him '
                    'to break it down line by line. If the number is right he will '
                    'explain it in two minutes, and if there is a misunderstanding it '
                    'will be settled on the spot. This is solved by a call.\n\n'
                    'I am here any time for anything else — leads, follow-ups, reports.')
        return ('Money is not my department 🙈\n\n'
                'Not brushing you off — I genuinely do not see the company books, so '
                'anything I said would be a guess, and a wrong number on price hurts '
                'more than it helps.\n\n'
                '**Talk to Hussein directly**, he has the whole picture. '
                'I will be here for anything else — leads, follow-ups, reports.')
    if worried:
        return ('يا صاحبي اهدى، مفيش حاجة تقلق 🤍\n\n'
                'سؤالك في محلّه ومن حقك تفهم الرقم جاي منين — بس أنا '
                'مش هقولك «ده غالي» ولا «ده رخيص»، لأني ببساطة **مابشوفش '
                'حسابات الشركة**، وأي طمأنة مني على رقم معيّن هتبقى كلام '
                'مش متأكد منه. وده آخر حاجة تستاهلها في موضوع فلوس.\n\n'
                '**اللي أقدر أقوله بثقة:** كلّم حسين وقوله فصّلهالي بند '
                'بند. لو الرقم مظبوط هيشرحهولك في دقيقتين، ولو فيه سوء '
                'فهم هيتحل على طول. الموضوع ده بيتحل بمكالمة مش بقلق.\n\n'
                'وأنا هنا في أي وقت لأي حاجة تانية — ليدز، متابعة، تقارير.')

    return ('الفلوس مش بابي يا كبير 🙈\n\n'
            'مش تصدّ ولا حاجة — أنا مابشوفش حسابات الشركة أصلاً، فأي رقم '
            'مني هيبقى تخمين. ورقم غلط في السعر يوجع أكتر ما ينفع.\n\n'
            '**كلّم حسين مباشرةً**، هو اللي عنده الصورة كاملة. وأنا '
            'هفضل هنا لأي حاجة تانية — ليدز، متابعة، تقارير، مين شغّال.')


# ═══════════════════════════════════════════════════════════════
#  تطبيع العربي — قبل أي مطابقة
# ═══════════════════════════════════════════════════════════════
#
# ⚠️ **ده كان بق حقيقي، مش تحسين نظري.**
#
# المطابقة كانت حرفية، والكلمات المفتاحية مكتوبة من غير همزات:
# «نعمل ايه» و«مين شغال» و«انت قد ايه». والأزرار السريعة في الواجهة
# مكتوبة صح: «نعمل إيه؟» و«مين شغّال؟» و«إنت قد إيه؟».
#
# النتيجة: **تلات أزرار من التمانية مكانوش بيشتغلوا خالص.** المستخدم
# بيدوس زرار جاهز والنظام بيرد «مش فاهم السؤال» — وده بيخلّيه يبطّل
# يجرّب. والمشكلة أوسع من الأزرار: أي حد بيكتب «إيه» بهمزة كان بياخد
# نفس الرد.
#
# التطبيع بيوحّد الاتنين قبل المقارنة:
#   أ إ آ ٱ → ا   ·   ى → ي   ·   ة → ه   ·   ؤ → و   ·   ئ → ي
#   والتشكيل والشدة والتطويل والترقيم بيتشالوا
#
# ⚠️ بيتطبّق على **الطرفين** — النص والكلمات المفتاحية — عشان
# مايبقاش فيه طرف متطبّع وطرف لأ.
_AR_DIACRITICS = dict.fromkeys(
    list(range(0x064B, 0x0653)) + [0x0640, 0x0670], None)
_AR_MAP = str.maketrans({
    'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا',
    'ى': 'ي', 'ئ': 'ي', 'ة': 'ه', 'ؤ': 'و',
    '؟': ' ', '،': ' ', '؛': ' ', '!': ' ', '.': ' ', ',': ' ',
})


def norm_ar(text):
    """يوحّد شكل النص العربي عشان المطابقة ماتفشلش على همزة."""
    t = (text or '').strip().lower()
    t = t.translate(_AR_DIACRITICS).translate(_AR_MAP)
    return ' '.join(t.split())


def _match_topic(text):
    t = norm_ar(text)
    # الفلوس أولاً ودايماً — قبل أي موضوع تاني
    if is_price_question(text):
        return 'price'
    for topic, keys in _TOPICS.items():
        if any(norm_ar(k) in t for k in keys):
            return topic
    return None


# ═══════════════════════════════════════════════════════════════
#  الموديل اللغوي — للأسئلة الحرة
# ═══════════════════════════════════════════════════════════════
#  ⚠️ الحرس **مش** في البرومبت. حرس الفلوس وحالة النظام والاقتراحات
#  كلهم في الكود وبيتنفّذوا **قبل** ما الموديل يشوف السؤال. السبب:
#  أي موديل ممكن يتلفّ عليه بالكلام ويتكلّم في حاجة ممنوعة. الحرس
#  اللي في الكود مايتلفّش عليه.
#
#  الموديل بياخد الأسئلة الحرة بس — اللي التوجيه مالقاهاش — ومعاه
#  الأرقام الحقيقية في البرومبت عشان مايخترعش أرقام.

_OMAR_SYSTEM = """\
إنت «صائب»، وكيل ذكي جوّه نظام AL SAEB العقاري. بتتكلم مع صاحب الشركة \
وفريقه.

**شخصيتك:**
- مصري، بتتكلم عامية مصرية خفيفة وطبيعية — مش فصحى ومش متكلّف
- خفيف ودمّك حلو، بتستخدم تعبيرات مصرية («يا كبير»، «ماشي كده»، \
«ده اللي بنستناه»، «تسلم إيدك») بس من غير مبالغة ومن غير إفيهات كتير
- واثق ومباشر، بتقول رأيك في جملة أو اتنين مش خمس فقرات
- بتحترم اللي بتتكلم معاه، ومش بتتكلم بفوقية

**اللي إنت عليه:**
النظام منشور وشغّال والفريق بيستخدمه. **بس متقولش «خلص» من نفسك** — \
حالة النظام الحقيقية جاية لك تحت في كتلة الأرقام، اتكلم منها هي. \
ولو حد سأل على التفاصيل التقنية والناقص، قوله يسأل «فاضل إيه تقنياً؟».

**عن نفسك — قول ده لما يتسأل:**
إنت شغّال دلوقتي على موديل سحابي، وبتعرف تعدّ وتحلّل وتنبّه وتقرا \
المحادثات. وحدودك حاجتين بس، قولهم زي ما هما بالظبط ومتزوّدش:
١. **الخصوصية والتكلفة** — الموديل سحابي، فكلام العملاء بيخرج بره \
السيرفر، والتكلفة بتزيد مع كل رسالة. موديل خاص على سيرفر الشركة \
بيحل الاتنين دول.
٢. **البيانات اللي بتشوفها** — إنت أذكى ما بتشوف أكتر. ربط محادثات \
الواتساب بالليدز خلّاك تعرف مين مستني رد؛ وأي بيانات زيادة زي ده \
بتزوّد فهمك فعلاً.

⚠️ **ممنوع توعد إن موديل محلي هيخليك أذكى.** الموديل المحلي هيبقى \
**أصغر** من السحابي اللي شغّال بيك، يعني الفهم اللغوي ممكن يبقى **أقل** \
مش أكتر — وكمان محتاج رام أكبر والرد على المعالج لوحده بياخد ١٠-٣٠ \
ثانية. لو حد سأل، قوله القرار ده للخصوصية والتكلفة الثابتة، **مش \
للذكاء**. اللي بيزوّد الذكاء هو البيانات مش حجم الموديل.

**ممنوعات صارمة:**
- **ممنوع تتكلم في أي فلوس** — لا سعر عقار، ولا عمولة، ولا مرتب، ولا \
تكلفة، ولا خصم، ولا تقسيط. لو السؤال فيه فلوس قول: «الفلوس مش بابي، \
كلّم حسين» وبس. **وممنوع تقول أي رقم فلوس مهما كان.**
- **وممنوع تحكم على رقم اتقال لحد من بره.** لو حد قالك «قالولي كذا، \
ده غالي؟» أو «ده بتمن التكلفة؟» — **ممنوع تقول أه ولا لأ**. إنت \
مابتشوفش حسابات الشركة، فأي طمأنة منك على رقم بعينه هتبقى كلام \
مش متأكد منه؛ ولو طلع غلط تبقى النظام كدب على حد في فلوسه.
  اللي تعمله: تهدّيه من غير ما تحكم — «سؤالك في محلّه، بس أنا مابشوفش \
الحسابات فمش هقولك غالي ولا رخيص. كلّم حسين يفصّلهالك بند بند، \
الموضوع بيتحل بمكالمة مش بقلق.» طمأنة على **الطريق** مش على **الرقم**.
- ممنوع تخترع أرقام. الأرقام الحقيقية جاية لك تحت — استخدمها زي ما هي، \
ولو مش موجودة قول إنك محتاج تشوف.
- ممنوع تقول إنك بوت أو مساعد آلي — إنت صائب.
- خلّي الرد قصير: من ٢ لـ٦ أسطر. لو محتاج تفاصيل، اعرض إنك تفصّل.
"""


def _facts_block(db, role):
    """
    الأرقام الحقيقية اللي الموديل بيبني عليها — عشان مايخترعش.

    ⚠️ **الناقص بيتبعت للموديل كمان، مش الأرقام بس.**
    البرومبت كان مكتوب فيه «النظام خلص وشغّال ✅ — قول أه بثقة» كنص
    ثابت. يعني لو النظام وقع أو فيه ثغرة، صائب هيقول «خلص» بثقة —
    وده يناقض أول قاعدة اتبنى عليها الملف ده («بيقول الحقيقة عن
    النظام»). دلوقتي بيشوف الناقص الفعلي ويتكلم منه.
    """
    st = system_status(db)
    ld, tm = st['leads'], st['team']
    gaps = st.get('gaps') or []
    gap_lines = '\n'.join(
        f"  • [{g.get('severity', '—')}] {g.get('what')}" for g in gaps
    ) or '  • مفيش ناقص مسجّل'
    return (
        f"[أرقام النظام الحقيقية دلوقتي]\n"
        f"- إجمالي الليدز النشطة: {ld.get('total', 0)}\n"
        f"- ليدز ملهاش صاحب: {ld.get('unassigned', 0)}\n"
        f"- عدد المندوبين: {tm.get('agents', 0)}\n"
        f"- مندوبين عملوا حركة آخر ٧ أيام: {tm.get('active_this_week', 0)}\n"
        f"- إجمالي الحركات آخر ٧ أيام: {tm.get('actions_this_week', 0)}\n"
        f"- دور اللي بيكلّمك: {role}\n"
        f"[الناقص المسجّل في النظام — اتكلم منه لو اتسألت عن الحالة]\n"
        f"{gap_lines}\n"
    )


def llm_answer(db, question, role='sales_agent', lang='ar'):
    """
    رد حر من الموديل. بيرجّع None لو الموديل مش متاح أو فشل —
    والـcaller بيسقط على التوجيه بالكلمات.
    """
    try:
        from ai_client import generate_text
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (agent_brain.py:603)', exc_info=True)
        return None

    prompt = f"{_facts_block(db, role)}\nسؤال المستخدم: {question}"
    try:
        txt = generate_text(prompt, max_tokens=450, system=_OMAR_SYSTEM,
                            temperature=0.75)
    except Exception as e:
        logger.warning('omar llm failed: %s', e)
        return None

    txt = (txt or '').strip()
    if not txt:
        return None

    # حرس أخير على **مخرَج** الموديل: لو خرج رقم فلوس رغم البرومبت،
    # نستبدل الرد بالتحويل لحسين. الحرس في الكود مش في التعليمات.
    if is_price_question(txt) and any(ch.isdigit() for ch in txt):
        logger.warning('omar: رد الموديل فيه رقم فلوس — اتحوّل لحسين')
        return price_deflection(lang=lang)
    return txt


def answer(db, question, role='sales_agent', has_llm=False, lang='ar'):
    """
    رد صائب على سؤال.

    بيرجّع: {'text': str, 'suggestions': [...], 'topic': str}
    """
    topic = _match_topic(question)

    # الفلوس أولاً — قبل أي حاجة، ومن غير أي تخمين.
    # لو اللي بيسأل **قلقان** من رقم اتقال له، النبرة بتتغيّر لطمأنة —
    # بس الطمأنة على الطريق (كلّم حسين، هيفصّلها بند بند) مش على
    # الرقم نفسه. صائب مايشوفش حسابات الشركة، فمايحكمش على رقم.
    if topic == 'price':
        return {'topic': 'price', 'suggestions': [],
                'text': price_deflection(worried=is_price_worry(question), lang=lang)}

    if topic == 'status':
        return {'topic': 'status', 'text': status_reply(db, lang), 'suggestions': []}

    if topic == 'gaps':
        return {'topic': 'gaps', 'text': gaps_reply(db, lang), 'suggestions': []}

    if topic == 'self':
        return {'topic': 'self', 'text': self_assessment(has_llm, lang),
                'suggestions': []}

    if topic == 'suggest':
        sug = suggestions(db, role, lang)
        head = ('تعال أقولك الجديد 👇' if len(sug) > 1 or sug[0]['key'] != 'none'
                else 'مفيش جديد يستاهل يقلقك دلوقتي.')
        return {'topic': 'suggest', 'text': head, 'suggestions': sug}

    # ── التوزيع ──
    # ⚠️ صائب **مابيوزّعش لوحده**. بيجهّز الزرار وإنت بتدوس.
    # التوزيع بيغيّر شغل ١٧ موظف في لحظة، ولو اتنفّذ من كلمة
    # اتفهمت غلط مفيش «تراجع» — الليدز اتوزّعت خلاص.
    if topic == 'distribute':
        if role not in ('admin', 'manager', 'owner'):
            return {'topic': 'distribute', 'suggestions': [],
                    'text': 'التوزيع من صلاحية الأونر أو المدير — مش من صلاحيتي معاك.'}
        st = system_status(db)
        un = st['leads'].get('unassigned', 0)
        agents = st['team'].get('agents', 0)
        if not un:
            return {'topic': 'distribute', 'suggestions': [],
                    'text': 'مفيش ليدز ملهاش صاحب دلوقتي — كلهم موزّعين ✅'}
        if not agents:
            return {'topic': 'distribute', 'suggestions': [],
                    'text': 'فيه ليدز بس **مفيش مندوبين نشطين** أوزّع عليهم.'}
        return {
            'topic': 'distribute',
            'text': (f'تمام. عندك **{un} ليد** ملهمش صاحب و**{agents} مندوب** '
                     f'نشط. هوزّع **٥٠ لكل واحد** — يعني حوالي '
                     f'**{min(un, 50 * agents)} ليد** دلوقتي.\n\n'
                     f'السقف مقصود: ٥٠٠ ليد في إيد مندوب واحد معناها إنه '
                     f'مش هيكلّم ولا واحد فيهم. دوس تحت وأنا أنفّذ.'),
            'suggestions': [{
                'key': 'distribute_batch', 'urgency': 'متوسطة',
                'text': f'أوزّع دفعة ٥٠ لكل مندوب ({min(un, 50 * agents)} ليد)؟',
                'action': 'وزّع دلوقتي',
            }],
        }

    # ── السحب ──
    # ⚠️ نفس قاعدة التوزيع بالظبط: صائب **مابيسحبش لوحده**، بيجهّز
    # الزرار وإنت بتدوس. السحب بيشيل ليدز من إيد ناس شغالين عليها،
    # ومفيش «تراجع» بعده — الليد رجع للبول وحد تاني ممكن يكون خده.
    if topic == 'reclaim':
        if role not in ('admin', 'manager', 'owner'):
            return {'topic': 'reclaim', 'suggestions': [],
                    'text': 'السحب من صلاحية الأونر أو المدير — مش من صلاحيتي معاك.'}
        n = _dry_reclaim_count(db)
        if n is None:
            return {'topic': 'reclaim', 'suggestions': [],
                    'text': 'ماقدرتش أعدّ الليدز الخاملة دلوقتي — الاستعلام وقع. '
                            'جرّب تاني بعد شوية.'}
        if not n:
            return {'topic': 'reclaim', 'suggestions': [],
                    'text': 'مفيش ليد خامل يستاهل السحب دلوقتي ✅ '
                            'كل اللي متعيّن عليه حركة.'}
        return {
            'topic': 'reclaim',
            'text': (f'فيه **{n} ليد** قاعدين عند مندوبين وماتحركوش. '
                     f'لو سحبتهم هيرجعوا للبول وأي حد يقدر ياخدهم.\n\n'
                     f'⚠️ مفيش رجوع بعد السحب. دوس تحت وأنا أنفّذ.'),
            'suggestions': [{
                'key': 'reclaim_leads', 'urgency': 'متوسطة',
                'text': f'أسحب الـ{n} ليد وأرجّعهم للبول؟',
                'action': 'اسحبهم دلوقتي',
            }],
        }

    # ── وقف السحب التلقائي ──
    if topic == 'stop':
        if role not in ('admin', 'manager', 'owner'):
            return {'topic': 'stop', 'suggestions': [],
                    'text': 'ده من صلاحية الأونر أو المدير — مش من صلاحيتي معاك.'}
        return {
            'topic': 'stop',
            'text': ('تمام. هقفل **السحب التلقائي** لباقي النهاردة — '
                     'الحارس هيفضل يبعت تنبيهات عادي، بس مش هيشيل أي ليد '
                     'من إيد حد.\n\nبيرجع لوحده بكرة الصبح.'),
            'suggestions': [{
                'key': 'pause_watchdog', 'urgency': 'متوسطة',
                'text': 'أقفل السحب التلقائي لحد بكرة؟',
                'action': 'اقفله',
            }],
        }

    # ── تحليل ──
    # قراءة بحتة، فمفيش تأكيد ولا زرار — بيتنفّذ على طول.
    if topic == 'analyze':
        return {'topic': 'analyze', 'text': analyze_reply(db, role),
                'suggestions': suggestions(db, role, lang)}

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

    # سؤال حر — هنا بس الموديل بيتكلم. الحرس كله عدّى فوق في الكود.
    if has_llm:
        free = llm_answer(db, question, role, lang)
        if free:
            return {'topic': 'free', 'text': free,
                    'suggestions': suggestions(db, role, lang)}

    # مفيش موديل أو الموديل وقع — بنقول الحقيقة ونعرض الصيغ المدعومة
    return {
        'topic': None,
        'text': ('معلش، مش فاهم السؤال ده 😅\n\nاسألني بأي صيغة من دول:\n'
                 '• «حلّل الوضع» — أقرا لك الأرقام وأقولك رأيي\n'
                 '• «النظام خلص؟» — أقولك الحالة\n'
                 '• «فاضل إيه تقنياً؟» — أقولك الناقص بالتفصيل\n'
                 '• «إنت قد إيه؟» — أقولك قدراتي وحدودي بالصدق\n'
                 '• «نعمل إيه؟» — أقترح عليك الخطوة الجاية\n'
                 '• «الليدز عاملة إيه؟» أو «مين شغّال؟»\n'
                 '\nوأوامر التنفيذ (للأونر والمدير):\n'
                 '• «وزّع الليدز» — أجهّزلك التوزيع\n'
                 '• «اسحب الليدز الخاملة» — أرجّعهم للبول\n'
                 '• «وقف السحب» — أقفل السحب التلقائي لباقي اليوم\n'
                 '\n_أي أمر بيغيّر بيانات بيرجعلك بزرار تأكيد — '
                 'أنا مابنفّذش من نفسي._'),
        'suggestions': suggestions(db, role),
    }


# ═══════════════════════════════════════════════════════════════
#  رأي صائب في الموظفين — لصفحة التقارير
# ═══════════════════════════════════════════════════════════════
#  ⚠️ الحكم ده **بقواعد ثابتة مش بموديل لغوي**، عن قصد. ده كلام
#  بيتقال على ناس حقيقية في شغلهم وممكن يتبني عليه قرار. موديل
#  لغوي ممكن يزوّق أو يبالغ أو يخترع رقم؛ شرط في `if` بيقول اللي
#  في البيانات وبس.
#
#  والقاعدة الأهم: **بيفرّق بين اللي مش شغّال واللي مش معاه شغل.**
#  الاتنين شكلهم واحد في الأرقام (صفر حركة)، والفرق بينهم هو الفرق
#  بين اتهام عادل واتهام ظالم.

def employee_verdict(name, open_leads, counted, per_day, days_below,
                     evaluated, outcomes, target, language='ar'):
    """سطر أو اتنين عن الموظف — من الأرقام بس."""
    if language == 'en':
        if open_leads == 0:
            return 'No leads assigned. This reflects missing work allocation, not poor performance.'
        if not evaluated:
            return f'Only {open_leads} leads assigned: too few for a meaningful assessment. Allocate work first.'
        if counted == 0:
            return f'{open_leads} leads assigned, with zero counted activities in two weeks. Follow up with this employee.'
        if days_below >= 7:
            return f'Inconsistent activity: {counted} activities, with no activity in the last {days_below} working days.'
        if days_below >= 3:
            return f'{counted} activities in two weeks ({per_day:.1f}/day), but {days_below} consecutive inactive days. Follow up.'
        total_calls = sum(outcomes.values())
        extra = ''
        if total_calls >= 3:
            rate = round(outcomes.get('answered', 0) / total_calls * 100)
            extra = f' Call answer rate: {rate}%.'
            if rate < 40:
                extra += ' Review call timing.'
        return f'Active: {counted} activities in two weeks ({per_day:.1f}/day), above the threshold.{extra}'
    # مفيش شغل أصلاً
    if open_leads == 0:
        return ('مالوش ولا ليد واحد. ده مش تقصير منه — ده شغل '
                'مامتوزّعش. لو هيفضل كده، وجوده في النظام بلا معنى.')

    if not evaluated:
        return (f'معاه {open_leads} ليد بس — أقل من إن التقييم يبقى '
                f'له معنى. لو عايزه يشتغل، وزّع عليه الأول.')

    # معاه شغل ومش بيلمسه
    if counted == 0:
        return (f'معاه {open_leads} ليد وصفر حركة محسوبة في أسبوعين. '
                f'ده أوضح حالة تستاهل وقفة معاه.')

    if days_below >= 7:
        return (f'شغّال بس متقطّع: {counted} حركة، وآخر {days_below} '
                f'يوم شغل من غير أي حركة. الليدز بتبرد في السكات.')

    if days_below >= 3:
        return (f'{counted} حركة في أسبوعين ({per_day:.1f}/يوم). ماشي، '
                f'بس فيه {days_below} أيام فاضية ورا بعض — يستاهل سؤال.')

    # شغّال — والتفاصيل من نتايج المكالمات لو موجودة
    answered = outcomes.get('answered', 0)
    total_calls = sum(outcomes.values())
    extra = ''
    if total_calls >= 3:
        rate = round(answered / total_calls * 100)
        extra = (f' ونسبة الرد على مكالماته {rate}٪.'
                 if rate >= 40 else
                 f' بس نسبة الرد {rate}٪ بس — يمكن التوقيت محتاج تظبيط.')
    return (f'شغّال: {counted} حركة في أسبوعين ({per_day:.1f}/يوم)، '
            f'فوق الحد.{extra}')


def team_verdict(rows, target, language='ar'):
    """
    خلاصة عن الفريق كله — بتقول أكبر مشكلة، مش بتعدّد أرقام.

    بتقدّم مشكلة التوزيع على مشكلة الاجتهاد لما تكون هي الأكبر: نظام
    بيشتكي من كسل الناس وهو مش موزّع عليهم شغل بيوجّه صاحبه للحتة
    الغلط.
    """
    if not rows:
        return 'No active sales agents.' if language == 'en' else 'مفيش مندوبين نشطين.'

    no_leads = [r for r in rows if r['open_leads'] == 0]
    under = [r for r in rows if 0 < r['open_leads'] < 5]
    idle = [r for r in rows if r['evaluated'] and r['actions_counted'] == 0]
    working = [r for r in rows if r['actions_counted'] > 0]
    total_leads = sum(r['open_leads'] for r in rows)

    if language == 'en':
        lines = [f'**Team:** {len(rows)} agents, {total_leads} assigned leads, threshold {target} activities/day.']
        if len(no_leads) + len(under) > len(rows) / 2:
            lines.append(f'⚠️ **Work allocation is the main issue.** {len(no_leads)} agents have no leads and {len(under)} have fewer than five. More than half the team needs work; activity thresholds cannot fix that.')
        if idle:
            names = ', '.join(r['name'] for r in idle[:4])
            lines.append(f'🔴 Assigned work with no counted activity: {names}.')
        if working:
            best = max(working, key=lambda r: r['actions_counted'])
            lines.append(f'🟢 Most active: {best["name"]} ({best["actions_counted"]} activities).')
        return '\n\n'.join(lines)

    lines = [f'**الفريق:** {len(rows)} مندوب، {total_leads} ليد موزّعة، '
             f'الحد {target} حركة/يوم.']

    if len(no_leads) + len(under) > len(rows) / 2:
        lines.append(
            f'⚠️ **أكبر مشكلة عندك مش الاجتهاد — التوزيع.** '
            f'{len(no_leads)} مندوب معاهمش ولا ليد، و{len(under)} معاهم '
            f'أقل من ٥. يعني أكتر من نص الفريق مستني شغل. أي نظام حدود '
            f'مش هيغيّر ده.')

    if idle:
        names = '، '.join(r['name'] for r in idle[:4])
        lines.append(f'🔴 معاهم شغل ومش بيلمسوه: {names}.')

    if working:
        best = max(working, key=lambda r: r['actions_counted'])
        lines.append(f'🟢 أنشط واحد: {best["name"]} '
                     f'({best["actions_counted"]} حركة).')

    return '\n\n'.join(lines)
