"""
🐕 حارس الليدز — المتابعة والتحليل على جدول `leads`
====================================================

**المشكلة اللي الملف ده اتعمل لها:**

منظومة المتابعة الموجودة (`bot_agents.run_followups`،
`reactivate_stale_handoffs`، `escalation.run_escalations`) بتراقب
`bot_conversations` و`handoffs` — يعني **مسار البوت على الواتساب بس**.

الكرون بيشتغل كل ساعة بأمانة، بيلاقي محادثات بوت قليلة، بيتصرف فيها،
ويسيب جدول `leads` كله بره مجال نظره. النتيجة الفعلية (يوليو ٢٠٢٦):

    ٩,٤٨٩ ليد حالتهم `new` من شهرين — صفر مراقبة
    ٦١٠ ليد بس عليهم تقييم، وبقيمتين مختلفتين بس

الملف ده بيسدّ الفراغ: نفس فكرة `run_followups` بالظبط، بس على
`leads`، وبيرجّع **تنبيهات** الـcaller يبعتها (نفس نمط الملفات
التانية — الدالة مابتبعتش بنفسها عشان تبقى قابلة للاختبار).

**مفيش أي موديل لغوي هنا.** الذكاء في التوقيت والانتباه:
مين سكت، ومين رد ومحدش ردّ عليه، ومين قرّب يقفل وسايبينه.
"""

import logging
import os
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════
#  الإعدادات — كلها من البيئة عشان تتظبط من غير نشر
# ═══════════════════════════════════════════════════════════════


def _num(name, default):
    raw = (os.getenv(name) or '').split('#', 1)[0].strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        logger.warning('lead_watchdog.threshold: invalid %s, using default', name)
        return default


# ليد متعيّن ومحدش لمسه — تنبيه للموظف
IDLE_DAYS = _num('WATCHDOG_IDLE_DAYS', 3)
# ليد وصل مرحلة متقدمة وواقف — أولوية أعلى، المدة أقصر
HOT_IDLE_DAYS = _num('WATCHDOG_HOT_IDLE_DAYS', 2)
# ليد `new` متعيّن وماتحرّكش — يرجع للبول
RECLAIM_DAYS = _num('WATCHDOG_RECLAIM_DAYS', 7)
# أقصى عدد تنبيهات في التشغيل الواحد — حماية من إغراق الفريق
MAX_ALERTS = _num('WATCHDOG_MAX_ALERTS', 40)

# الحالات اللي معناها «العميل مهتم» — دي أغلى حاجة عندك وأولى بالانتباه
HOT_STATUSES = ('interested', 'meeting_set', 'negotiation')
TERMINAL_STATUSES = ('closed_won', 'closed_lost', 'rejected')


def _iso(days_ago):
    return (datetime.utcnow() - timedelta(days=days_ago)).isoformat()


def _last_touch(lead):
    """آخر لمسة حقيقية للليد — تواصل، أو تغيير حالة، أو التعيين."""
    return (lead.get('last_contact_at')
            or lead.get('last_status_change')
            or lead.get('assigned_at')
            or lead.get('created_at'))


def _reclaim_touch(lead):
    """آخر لمسة **بعد التعيين** — للسحب بس، ومن غير `created_at`.

    ⚠️ الفرق عن `_last_touch` مقصود وحرج. `_last_touch` بيسقط على
    `created_at` عشان التنبيهات — وده مقبول هناك. لكن في السحب كان
    كارثة: الـ٨,٧٤١ ليد المستوردين `created_at` بتاعهم `2026-06-23`،
    و`assigned_at` مكانش بيتكتب خالص. فأي ليد `new` يتعيّن النهاردة
    كان بيتحسب خامل ٤٥ يوم ويتسحب في **أول لفّة للحارس**.

    من غير أي لمسة بعد التعيين → `None` → الليد **مايتسحبش**.
    """
    return (lead.get('last_contact_at')
            or lead.get('last_status_change')
            or lead.get('assigned_at'))


def _days_since(ts, *, invalid=9999):
    if not ts:
        return invalid
    try:
        activity = datetime.fromisoformat(str(ts).replace('Z', '+00:00'))
        now = datetime.now(activity.tzinfo) if activity.tzinfo else datetime.utcnow()
        return (now - activity).days
    except (TypeError, ValueError, OverflowError) as exc:
        logger.warning('lead_watchdog.timestamp: invalid activity time (%s)', type(exc).__name__)
        return invalid


# ═══════════════════════════════════════════════════════════════
#  ١. ليدز ساكتة عند موظف
# ═══════════════════════════════════════════════════════════════

def find_idle_leads(db, idle_days=None, hot_idle_days=None, limit=500):
    """
    ليدز متعيّنة ومحدش لمسها.

    الليد في مرحلة متقدمة (`interested` وما بعدها) بياخد مدة أقصر —
    عميل قال "مهتم" وسايبينه أسبوع أغلى بكتير من ليد `new`.

    بيرجّع قايمة مرتّبة بالأولوية (الأهم الأول).
    """
    idle_days = IDLE_DAYS if idle_days is None else idle_days
    hot_idle_days = HOT_IDLE_DAYS if hot_idle_days is None else hot_idle_days

    try:
        rows = db.table('leads').select(
            'id, name, phone, status, assigned_to, assigned_at, '
            'last_contact_at, last_status_change, created_at, lead_score'
        ).eq('is_active', True).not_.is_(
            'assigned_to', 'null'
        ).not_.in_('status', list(TERMINAL_STATUSES)).limit(limit).execute().data or []
    except Exception as e:
        logger.error('watchdog: تعذّر جلب الليدز: %s', e)
        return []

    out = []
    for ld in rows:
        status = ld.get('status') or 'new'
        is_hot = status in HOT_STATUSES
        threshold = hot_idle_days if is_hot else idle_days
        days = _days_since(_last_touch(ld))
        if days < threshold:
            continue
        out.append({
            'lead_id': ld['id'],
            'employee_id': ld.get('assigned_to'),
            'name': ld.get('name') or 'عميل',
            'phone': ld.get('phone'),
            'status': status,
            'days_idle': days,
            'is_hot': is_hot,
            # الأولوية: المرحلة المتقدمة أولاً، وبعدها الأطول سكوتاً
            'priority': (100 if is_hot else 0) + min(days, 90),
        })

    out.sort(key=lambda x: x['priority'], reverse=True)
    return out


# ═══════════════════════════════════════════════════════════════
#  ٢. العميل رد ومحدش ردّ عليه — أخطر حالة
# ═══════════════════════════════════════════════════════════════

def find_unanswered_customers(db, hours=6, limit=200):
    """
    عميل بعت رسالة وآخر حاجة في المحادثة **منه** مش من الموظف.

    دي أغلى حالة في الملف كله: العميل بادر، والنافذة بتتقفل بسرعة.
    بنقارن آخر رسالة واردة بآخر رسالة صادرة لنفس الليد.
    """
    from whatsapp_client import is_contact

    cutoff = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
    try:
        msgs = db.table('whatsapp_messages').select(
            'lead_id, direction, wa_status, created_at'
        ).or_(
            'direction.eq.inbound,wa_status.is.null,wa_status.not.in.(failed,skipped,unknown)'
        ).order('created_at', desc=True).limit(2000).execute().data or []
    except Exception as exc:
        logger.warning('lead_watchdog.unanswered: messages unavailable (%s)', type(exc).__name__)
        return []

    # آخر وارد وآخر صادر لكل ليد
    last_in, last_out = {}, {}
    for m in msgs:
        lid = m.get('lead_id')
        if not lid or not is_contact(m):
            continue
        bucket = last_in if m.get('direction') == 'inbound' else last_out
        if lid not in bucket:
            bucket[lid] = m.get('created_at')

    stuck = []
    for lid, in_ts in last_in.items():
        out_ts = last_out.get(lid)
        # العميل آخر واحد اتكلم، والرسالة أقدم من الحد
        if (out_ts is None or str(out_ts) < str(in_ts)) and str(in_ts) < cutoff:
            stuck.append({'lead_id': lid, 'last_inbound_at': in_ts})
        if len(stuck) >= limit:
            break

    if not stuck:
        return []

    # نجيب بيانات الليدز دي مرة واحدة
    ids = [s['lead_id'] for s in stuck]
    try:
        leads = db.table('leads').select(
            'id, name, phone, status, assigned_to'
        ).in_('id', ids).eq('is_active', True).execute().data or []
    except Exception as exc:
        logger.warning('lead_watchdog.unanswered: lead records unavailable (%s)', type(exc).__name__)
        return []

    by_id = {ld['id']: ld for ld in leads}
    out = []
    for s in stuck:
        ld = by_id.get(s['lead_id'])
        if not ld or ld.get('status') in TERMINAL_STATUSES:
            continue
        out.append({
            'lead_id': ld['id'],
            'employee_id': ld.get('assigned_to'),
            'name': ld.get('name') or 'عميل',
            'phone': ld.get('phone'),
            'status': ld.get('status'),
            'last_inbound_at': s['last_inbound_at'],
        })
    return out


# ═══════════════════════════════════════════════════════════════
#  ٣. استرجاع الليدز الميتة للبول
# ═══════════════════════════════════════════════════════════════

def reclaim_untouched_leads(db, days=None, limit=200, dry_run=False,
                            employee_id=None):
    """
    ليد متعيّن، لسه `new`، ومحدش لمسه من `days` يوم → يرجع للبول.

    دي أهم حتة في الحارس: بدل ما الليد يموت في إيد موظف مشغول،
    يرجع ويقدر حد تاني يشتغل عليه. وده كمان بيفضّي رصيد الموظف
    تحت السقف فيقدر ياخد جداد.

    `employee_id` بيحصر السحب على مندوب واحد.
    ⚠️ **ده مهم لما السحب بيبقى عقوبة على شخص بعينه.** سلّم الحدود
    بيوصل مندوب لدرجة السحب، وكان بينده الدالة دي من غير اسمه —
    فالسحب كان بيقع على **كل الفريق**: زميل في درجة «وقف» بس كانت
    ليداته بتتسحب بسبب حكم على حد تاني. عقوبة على واحد بتنفّذ على
    الباقي مش عقوبة، دي عشوائية.

    من غير `employee_id` بيفضل بيشتغل على الكل زي ما كان — ده
    الوضع الصح لما الحارس بيلف على النظام كله، مش لما بينفّذ حكم.

    `dry_run=True` بيرجّع اللي **هيرجع** من غير ما يعمل حاجة —
    استخدمه أول مرة قبل ما تشغّله بجد.
    """
    days = RECLAIM_DAYS if days is None else days
    try:
        q = db.table('leads').select(
            'id, name, assigned_to, assigned_at, last_contact_at, '
            'last_status_change, created_at'
        ).eq('is_active', True).eq('status', 'new')
        # الشرط ده بيحدّد السحب بيقع على مين — أهم فرق في الدالة.
        # الصيغة المختصرة بتخبّيه في نص سطر طويل، فسايبينه واضح.
        if employee_id:  # noqa: SIM108
            q = q.eq('assigned_to', employee_id)
        else:
            q = q.not_.is_('assigned_to', 'null')
        rows = q.limit(limit).execute().data or []
    except Exception as e:
        logger.error('watchdog: تعذّر جلب ليدز الاسترجاع: %s', e)
        return []

    # `_reclaim_touch` مش `_last_touch` — الفرق مشروح جوه الدالة.
    # ليد من غير أي لمسة بعد التعيين `touch = None` → مايتسحبش.
    # Missing or malformed timestamps cannot prove a lead is idle.
    victims = [ld for ld in rows
               if (age := _days_since(_reclaim_touch(ld), invalid=None)) is not None and age >= days]

    # ⚠️ **وضع المراقبة بيقف هنا، مش عند اللي بينده.**
    #
    # الدالة دي بتتنده من تلات أماكن (الحارس اليومي، سلّم التارجتات،
    # وصائب). لو الفحص اتحط عند كل واحد فيهم، أي مكان رابع جديد
    # بيفوته — والنتيجة إن «إيقاف السحب» يبقى شغّال في ٣ مسارات من ٤،
    # وده أسوأ من إنه مايشتغلش خالص لأن محدش هيلاحظ.
    #
    # `dry_run` بيعدّي عادي: صائب لازم يفضل يقدر **يشوف** ويقول
    # «فيه ٤٠ ليد خامل» — ده بالظبط معنى «بيتفرّج ويتعلّم».
    if victims and not dry_run:
        try:
            from core import agent_is_observing
            if agent_is_observing():
                logger.info('watchdog: وضع المراقبة — %d ليد كانوا هيتسحبوا واتسابوا',
                            len(victims))
                dry_run = True
        except Exception:
            # ماعرفناش الوضع → **مانسحبش**. نفس منطق `_reclaim_due`:
            # سحب فايت تأخير، وسحب غلط بيشيل ليد من إيد حد شغّال عليه.
            logger.warning('watchdog: تعذّر قراءة وضع الوكيل — وقفنا السحب', exc_info=True)
            dry_run = True

    if dry_run or not victims:
        return [{'lead_id': v['id'], 'employee_id': v.get('assigned_to'),
                 'days_idle': _days_since(_reclaim_touch(v))} for v in victims]

    now = datetime.utcnow().isoformat()
    done = []
    for v in victims:
        idle = _days_since(_last_touch(v))

        # ⚠️ **السحب والتسجيل اتفصلوا عن بعض عن قصد.**
        # كانوا جوّه `contextlib.suppress(Exception)` واحدة. يعني لو
        # السحب نجح والتسجيل فشل، كان بيحصل التلاتة دول مع بعض:
        #   ١. الليد اتشال من الموظف فعلاً
        #   ٢. مفيش أي أثر إنه اتشال
        #   ٣. ماتحسبش في العدد — فالنظام بيقولك «رجّعت ٥٠» وهو ٨٠
        # الفعل بيتم وأثره بيضيع والرقم اللي بيتقالك غلط. ودي بقت
        # بتجري **كل يوم لوحدها** — يعني الفرق بيتراكم.
        try:
            db.table('leads').update({
                'assigned_to': None,
                'released_at': now,
                'released_by': None,      # النظام، مش موظف
            }).eq('id', v['id']).eq('status', 'new').execute()
        except Exception as e:
            # السحب نفسه فشل → الليد لسه مكانه. مفيش حاجة تتسجّل.
            logger.error('watchdog: تعذّر سحب الليد %s: %s', v['id'], e)
            continue

        # وصلنا هنا = الليد **اتشال فعلاً**. بيتحسب في العدد مهما
        # حصل بعد كده — العدد بيوصف الواقع مش نجاح التسجيل.
        done.append({'lead_id': v['id'], 'employee_id': v.get('assigned_to'),
                     'days_idle': idle})

        try:
            db.table('lead_status_history').insert({
                'lead_id': v['id'],
                'employee_id': v.get('assigned_to'),
                'old_status': 'new', 'new_status': 'new',
                'reason': f'رجع للبول تلقائيًا — {idle} يوم بلا حركة',
            }).execute()
        except Exception as e:
            # ليد اتشال من غير أثر. مش وقت النظام يقع، بس **ممنوع
            # يعدّي في صمت** — ده بالظبط اللي كان مخبّي المشكلة.
            logger.error(
                'watchdog: الليد %s اترجّع للبول لكن **الأثر ماتسجّلش**: %s',
                v['id'], e)
    return done


# ═══════════════════════════════════════════════════════════════
#  ٤. موظف واقف
# ═══════════════════════════════════════════════════════════════

def find_inactive_employees(db, days=7, min_open_leads=10):
    """
    موظف معاه ليدز مفتوحة وصفر أكشن في آخر `days`.

    ده تنبيه للمدير مش للموظف — الرقم بيتكلم لوحده.
    """
    try:
        emps = db.table('employees').select('id, full_name').eq(
            'role', 'sales_agent').eq('is_active', True).execute().data or []
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (lead_watchdog.py:266)', exc_info=True)
        return []

    since = _iso(days)
    out = []
    for e in emps:
        try:
            open_cnt = db.table('leads').select('id', count='exact').eq(
                'assigned_to', e['id']).eq('is_active', True).not_.in_(
                'status', list(TERMINAL_STATUSES)).limit(1).execute()
            open_leads = open_cnt.count or 0
            if open_leads < min_open_leads:
                continue
            acts = db.table('actions_log').select('id', count='exact').eq(
                'employee_id', e['id']).gte('created_at', since).limit(1).execute()
            if (acts.count or 0) == 0:
                out.append({'employee_id': e['id'], 'name': e.get('full_name'),
                            'open_leads': open_leads, 'days': days})
        except Exception:
            logger.debug('عطل مكتوم في lead_watchdog.py:284', exc_info=True)
            continue
    return out


# ═══════════════════════════════════════════════════════════════
#  المُشغّل
# ═══════════════════════════════════════════════════════════════

def _msg_idle(item):
    tag = '🔥 ' if item['is_hot'] else ''
    return (f"{tag}تنبيه: العميل «{item['name']}» ({item['status']}) "
            f"بقاله {item['days_idle']} يوم بلا أي تواصل. "
            f"{'ده عميل مهتم — النافذة بتتقفل.' if item['is_hot'] else 'تابع معاه أو رجّعه للبول.'}")


def _msg_unanswered(item):
    return (f"⏰ العميل «{item['name']}» بعتلك رسالة ومحدش ردّ عليه. "
            f"الرد السريع هو الفرق بين صفقة وعميل ضايع.")


def call_outcome_summary(db, days=7):
    """
    نتايج المكالمات آخر `days` — مين ردّ ومين لأ.

    ليه دي موجودة أصلاً: `outcome` كان بيتكتب في `actions_log.details`
    وماحدش بيقراه — لا تقرير ولا موديل. بيانات بتتجمّع من غير ما تتحوّل
    لمعلومة هي مجرد تكلفة تخزين.

    بيرجّع: {'total', 'by_outcome': {..}, 'answer_rate'}
    """
    since = _iso(days)
    try:
        rows = db.table('actions_log').select('details').eq(
            'action', 'call_made').gte(
            'created_at', since).limit(5000).execute().data or []
    except Exception as e:
        logger.warning('call outcomes: %s', e)
        return {'total': 0, 'by_outcome': {}, 'answer_rate': None}

    counts = {}
    for r in rows:
        d = r.get('details') or {}
        key = d.get('outcome') or 'غير مسجّل'
        counts[key] = counts.get(key, 0) + 1

    total = sum(counts.values())
    known = total - counts.get('غير مسجّل', 0)
    # النسبة بتتحسب على المسجّل بس. لو حسبناها على الكل، المكالمات
    # اللي مالهاش نتيجة هتنزّل النسبة وتبان كأن الفريق بيفشل.
    rate = round(counts.get('answered', 0) / known * 100, 1) if known else None
    return {'total': total, 'by_outcome': counts, 'answer_rate': rate}


def owner_alert(inactive):
    """
    نص التنبيه اللي بيروح **للأونر والمديرين** لما يبقى فيه مندوبين
    واقفين — مش للمندوب نفسه.

    ليه ده منفصل عن `alerts`: تنبيهات `alerts` بتروح لصاحب الليد عشان
    يتحرّك. ده تنبيه **إداري** — معناه إن فيه ناس ماسكة شغل ومش
    شغّالة فيه، والقرار ده مش قرار المندوب.

    بيرجّع None لو مفيش حد واقف — عشان الـcaller مايبعتش رسالة فاضية.
    """
    if not inactive:
        return None
    n = len(inactive)
    names = '، '.join(x.get('name') or 'مندوب' for x in inactive[:4])
    if n > 4:
        names += f' و{n - 4} غيرهم'
    leads = sum(x.get('open_leads') or 0 for x in inactive)
    days = inactive[0].get('days', 7)
    return (f'{n} مندوب ماسكين {leads} ليد وصفر حركة من {days} أيام: '
            f'{names}. افتح السيستم وشوفهم.')


def run_watchdog(db, dry_run=False, reclaim=True):
    """
    التشغيل الكامل. بيرجّع تنبيهات الـcaller يبعتها — نفس نمط
    `run_followups` (الدالة مابتبعتش بنفسها عشان تبقى قابلة للاختبار).

    `reclaim=False` بيشغّل القراءة بس (تنبيهات + الواقفين) من غير ما
    يلمس ملكية أي ليد.

    ⚠️ **ليه الفصل ده موجود:** الدالة بتتنده من مسار الكرون اللي
    بيجري كل ساعة. التنبيه كل ساعة معقول — هو قراءة. السحب كل ساعة
    معناه إن ملكية الليدز بتتغيّر ٢٤ مرة في اليوم. الـcaller هو اللي
    بيقرر، وهو اللي شايف القفل اليومي.

    الافتراضي `True` عشان أي نداء قديم (اختبارات، سكريبتات) يفضل
    شغّال بنفس السلوك.

    Returns:
        {
          'alerts':   [{'employee_id', 'message', 'lead_id', 'kind'}],
          'reclaimed': [...],
          'inactive':  [...],
          'counts':    {...},
        }
    """
    alerts = []

    # الأخطر الأول: عميل رد ومحدش ردّ عليه
    unanswered = find_unanswered_customers(db)
    for it in unanswered:
        if not it.get('employee_id'):
            continue
        alerts.append({'employee_id': it['employee_id'], 'lead_id': it['lead_id'],
                       'kind': 'unanswered', 'message': _msg_unanswered(it)})

    # وبعدها الساكت — والمهتم قبل الجديد
    idle = find_idle_leads(db)
    for it in idle:
        if not it.get('employee_id'):
            continue
        alerts.append({'employee_id': it['employee_id'], 'lead_id': it['lead_id'],
                       'kind': 'idle', 'message': _msg_idle(it)})

    # حد أقصى — تنبيه واحد لكل ليد، وسقف عام
    seen, capped = set(), []
    for a in alerts:
        if a['lead_id'] in seen:
            continue
        seen.add(a['lead_id'])
        capped.append(a)
        if len(capped) >= MAX_ALERTS:
            break

    reclaimed = reclaim_untouched_leads(db, dry_run=dry_run) if reclaim else []
    inactive = find_inactive_employees(db)

    logger.info('watchdog: %d تنبيه · %d رجعوا للبول · %d موظف واقف',
                len(capped), len(reclaimed), len(inactive))

    return {
        'alerts': capped,
        'reclaimed': reclaimed,
        'inactive': inactive,
        'owner_alert': owner_alert(inactive),
        'counts': {
            'unanswered': len(unanswered),
            'idle': len(idle),
            'alerts_sent': len(capped),
            'reclaimed': len(reclaimed),
            'inactive_employees': len(inactive),
        },
    }
