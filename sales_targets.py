"""
🎯 حدود المندوبين — هدف يومي محسوب من بيانات الشركة نفسها.

**ليه الهدف محسوب مش مكتوب:**
الكويستات الحالية بتطلب ٢٠ رسالة + ١٠ مكالمات + صفقة **كل يوم**. مفيش
حد بيوصلها، وهدف محدش بيوصله بيتجاهل بعد أسبوع — وساعتها النظام كله
يبقى ديكور. الرقم هنا بيتحسب من متوسط اللي الفريق بيعمله فعلاً، فبيفضل
واقعي لوحده لما الشركة تكبر أو تصغر.

**تلات قرارات في الحساب تستاهل الشرح:**

١. **الوسيط مش المتوسط.** أشطر مندوبة عندك بتعمل ~٢٠٪ من نشاط
   الفريق ومعاها ٧٢٪ من الليدز الموزّعة. المتوسط كان هيخلّيها هي
   المعيار والباقي كلهم تحته.

٢. **الواقفين مايدخلوش الحساب.** لو حسبنا الصفر بتوعهم، الوسيط ينزل
   لصفر والهدف يبقى صفر — ونظام هدفه صفر مابيكشفش حد.

٣. **نص الوسيط مش الوسيط.** الحد الأدنى معناه «أقل حاجة مقبولة»، مش
   «المتوسط». اللي بيشتغل عادي لازم يعدّي من غير ما يحس، والحد يكشف
   الواقف تماماً بس.

٤. **اللي معاه ليدز أقل من الحد الأدنى مايتقيّمش أصلاً.** ٧ مندوبين
   معاهمش ولا ليد، واتنين معاهم ليدين. دول مشكلتهم في **التوزيع**
   مش في الاجتهاد — ووقف الليدز عن حد معاه ٢ بيخلّيه معاه ٢ للأبد.

**والمكالمة مابتتحسبش من غير نتيجة مسجّلة** — من غير ده أي حد يدوس ١٠
مرات على زرار الاتصال ويعدّي.
"""

import logging
import os
import threading
import time
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

# أقل وأكبر قيمة ممكنة للهدف — حراسة على الحساب نفسه.
# لو البيانات طلعت غريبة (يوم أجازة، عطل في التسجيل)، الهدف مايطلعش
# صفر ولا رقم خيالي.
# ⚠️ الأرضية كانت ٣، وده كان **أعلى من أداء كل الفريق** — حتى ريم
# (١.٨ حركة/يوم) كانت هتتوقّع. رقم من الدماغ بيتخطّى الحساب المبني
# على البيانات بيبوّظ الغرض من الحساب أصلاً.
# ١ معناها: المس ليد واحد على الأقل في اليوم. ده أقل حاجة يمكن
# الدفاع عنها، واللي مايعملهاش مش شغّال فعلاً.
MIN_FLOOR = int(os.getenv('TARGET_MIN_FLOOR', 1))
MIN_CEILING = int(os.getenv('TARGET_MIN_CEILING', 25))

# سلّم التصعيد — بالأيام المتتالية تحت الحد.
# ⚠️ كان ١/٢/٣ وده وقّع أشطر مندوبة عندك. الفريق بيعمل ١٢٤ حركة في
# أسبوعين — يعني يوم فاضي حاجة عادية مش إشارة تقصير. سلّم ضيّق على
# إيقاع متقطّع بيوقّع الشغّالين، وساعتها بيتقفل ويبقى بلا معنى.
STAGE_WARN = int(os.getenv('TARGET_STAGE_WARN', 3))     # تنبيه للمندوب
STAGE_HOLD = int(os.getenv('TARGET_STAGE_HOLD', 5))     # وقف ليدز جديدة
STAGE_RECLAIM = int(os.getenv('TARGET_STAGE_RECLAIM', 7))  # سحب + تبليغك

# ⚠️ الأجازة كانت متحطّة **الجمعة** — وده كان تخمين مني وطلع غلط.
# الجمعة يوم شغل عند الفريق، والأحد هو الأجازة. يعني الحساب كان
# بيسامح على يوم شغل وبيحاسب على يوم أجازة — غلط مضاعف.
# أرقام بايثون: الاتنين=0 … الجمعة=4، السبت=5، الأحد=6
OFF_DAYS = {6}        # الأحد — مايتحسبش خالص
HALF_DAYS = {5}       # السبت — نص يوم، الهدف عليه نصّه

WORK_DAYS = 14  # نافذة حساب الأساس

# ⚠️ أقل عدد ليدز يخلّي التقييم له معنى.
# شعيب وبشير معاهم **ليدين** بس. تقييمهم على إنهم مقصّرين ومنعهم من
# ليدز جديدة = منع اللي معهوش شغل من إنه ياخد شغل. ده بيزوّد المشكلة
# مش بيحلها. اللي تحت الرقم ده مشكلته في **التوزيع** مش في الاجتهاد،
# وبتتحل بإنك توزّع عليه مش بإنك تعاقبه.
MIN_LEADS_TO_EVALUATE = int(os.getenv('TARGET_MIN_LEADS', 5))

# ⚠️ التنفيذ **مقفول افتراضياً**.
# النظام ده بيبعت رسايل لموظفين حقيقيين وبيسحب منهم ليدز. لو اشتغل
# أول ما يتنشر، الفريق هيصحى على رسايل عتاب من غير ما حد كلّمهم —
# ودي طريقة مضمونة إن الحد يتقابل بعناد بدل ما يتقبل.
#
# الوضع الافتراضي: بيحسب وبيبلّغ **الأونر بس**، مايلمسش حد تاني.
# لما تبص على /api/targets/preview وتوافق على الأرقام، حط
# TARGETS_ENFORCE=1 في .env.
ENFORCE = os.getenv('TARGETS_ENFORCE', '0') == '1'


def _day_start(days_ago=0):
    d = datetime.utcnow() - timedelta(days=days_ago)
    return d.replace(hour=0, minute=0, second=0, microsecond=0)


def _median(nums):
    s = sorted(nums)
    n = len(s)
    if not n:
        return 0
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2


# ═══════════════════════════════════════════════════════════════
#  الأكشنات اللي بتتحسب
# ═══════════════════════════════════════════════════════════════

# `status_changed` كانت مستبعدة، وهي **أكتر حاجة بيعملها الفريق**
# (٤٧ من ١٢٤ حركة في أسبوعين). تحريك ليد من مرحلة لمرحلة ده شغل
# حقيقي، واستبعاده كان بيخلّي المقياس أعمى عن معظم الشغل الفعلي.
COUNTED_ACTIONS = {'call_made', 'whatsapp_sent', 'meeting_booked',
                   'deal_closed', 'status_changed'}


def _counts(row):
    """
    هل السطر ده يتحسب؟

    المكالمة **لازم** يكون معاها نتيجة مسجّلة. قرار مقصود: من غير كده
    الحد بيتحوّل لعداد ضغطات زرار — أي حد يدوس ١٠ مرات ويعدّي، والرقم
    اللي بتبني عليه قرار يبقى كدب.
    """
    action = row.get('action')
    if action not in COUNTED_ACTIONS:
        return False
    if action == 'call_made':
        return bool((row.get('details') or {}).get('outcome'))
    return True


# ═══════════════════════════════════════════════════════════════
#  حساب الأساس
# ═══════════════════════════════════════════════════════════════

# ─── كاش الأساس ───
# ⚠️ الدالة دي بتتنده **مرة لكل مندوب** جوّه لوبات (`is_on_hold` في
# `_auto_assign_lead` و`_run_auto_distribute`)، وكل ندهة بتسحب
# `actions_log` كامل من الداتابيز. تعيين ليد واحد كان بيكرّر نفس
# الاستعلام ١٠ مرات بنفس النتيجة بالظبط.
#
# الأساس رقم **للفريق كله** ومحسوب على نافذة ١٤ يوم — مايتغيّرش من
# دقيقة للتانية. كاش ساعة بيخلّي اللوب استعلام واحد بدل عشرة.
#
# الفشل مايتكاششش: لو الاستعلام وقع، الندهة اللي بعدها تحاول تاني.
_baseline_cache = {}          # days -> (result, expires_at)
_baseline_lock = threading.Lock()
BASELINE_TTL = int(os.getenv('TARGET_BASELINE_TTL', 3600))


def invalidate_baseline_cache():
    """تنضيف الكاش — للاختبارات وللتحديث الفوري بعد تغيير الإعدادات."""
    with _baseline_lock:
        _baseline_cache.clear()


def compute_daily_baseline(db, days=WORK_DAYS):
    """
    الهدف اليومي محسوب من أداء الفريق الفعلي.

    بيرجّع:
      {'target', 'median_active', 'active_agents', 'sample_days', 'source'}
    """
    now_ts = time.time()
    with _baseline_lock:
        hit = _baseline_cache.get(days)
        if hit and hit[1] > now_ts:
            return hit[0]

    since = _day_start(days).isoformat()
    try:
        rows = db.table('actions_log').select(
            'employee_id, action, created_at, details'
        ).gte('created_at', since).limit(20000).execute().data or []
    except Exception as e:
        # نفس الفكرة: `source='fallback'` كان بيبان زي أي هدف عادي.
        # `error` بيقول إن الرقم ده مش محسوب من بيانات.
        logger.error('baseline فشل — الهدف مش محسوب: %s', e)
        return {'target': MIN_FLOOR, 'median_active': 0, 'active_agents': 0,
                'sample_days': days, 'source': 'fallback', 'error': str(e)}

    # عدد الأكشنات المحسوبة لكل موظف
    per_agent = {}
    for r in rows:
        if not _counts(r):
            continue
        eid = r.get('employee_id')
        if eid:
            per_agent[eid] = per_agent.get(eid, 0) + 1

    # المعدّل اليومي لكل موظف **شغّال** (اللي عمل حاجة أصلاً)
    daily = [c / days for c in per_agent.values() if c > 0]
    if not daily:
        out = {'target': MIN_FLOOR, 'median_active': 0, 'active_agents': 0,
               'sample_days': days, 'source': 'no_activity'}
    else:
        med = _median(daily)
        target = int(round(med * 0.5))
        target = max(MIN_FLOOR, min(target, MIN_CEILING))
        out = {
            'target': target,
            'median_active': round(med, 1),
            'active_agents': len(daily),
            'sample_days': days,
            'source': 'computed',
        }

    # `no_activity` بيتكاشش هو كمان — ده نتيجة صحيحة محسوبة من بيانات،
    # مش عطل. الوحيد اللي مايتكاششش هو `fallback` فوق (الاستعلام وقع).
    with _baseline_lock:
        _baseline_cache[days] = (out, now_ts + BASELINE_TTL)
    return out


# ═══════════════════════════════════════════════════════════════
#  التقييم
# ═══════════════════════════════════════════════════════════════

def agent_days_below(db, employee_id, target, look_back=None):
    """
    كام يوم **متتالي** المندوب تحت الهدف، من امبارح ورا.

    ⚠️ النهاردة مابيتحسبش — اليوم لسه مامشيش، ومحاسبة حد الساعة ١٠
    الصبح على إنه ماوصلش هدف اليوم كله ظلم واضح.

    والأحد بيتشال (أجازة)، والسبت نص يوم فالهدف عليه نصّه. الجمعة
    يوم شغل عادي وبتتحسب كاملة.

    ⚠️ نافذة البحث لازم تكون **أوسع** من أعلى درجة في السلّم + عدد
    أيام الأجازة اللي جوّاها. لما كانت ٧ ثابتة والأحد بيتشال، أقصى
    streak ممكن كان ٦ — يعني درجة السحب (٧) ماكانتش هتشتغل أبداً.
    """
    if look_back is None:
        look_back = STAGE_RECLAIM + len(OFF_DAYS) * 2 + 1

    # ⚠️ **الأيام اللي مكانش معاه فيها شغل ماتتحسبش.**
    #
    # العدّاد بيقرا `actions_log`، و«صفر حركة» عند مندوب معندوش ليدز
    # شكلها زي «صفر حركة» عند مندوب مهمل بالظبط. من غير الحد ده، أول
    # ما ١٢ مندوب فاضي ياخدوا ليدز، أول تقييم بيطلّعهم ٧ أيام تحت
    # الحد على طول — يعني درجة السحب من أول يوم، على أيام مكانش في
    # إيدهم شغل فيها.
    #
    # موظف بيصحى على اتهام بأسبوع تقصير في أول يوم شغل بيقرا النظام
    # على إنه بيلفّق — ومش بيرجع يصدّقه تاني.
    started = _work_started_days_ago(db, employee_id)
    if started is not None:
        look_back = min(look_back, started)
        if look_back <= 0:
            return 0

    try:
        rows = db.table('actions_log').select(
            'action, created_at, details'
        ).eq('employee_id', employee_id).gte(
            'created_at', _day_start(look_back + 1).isoformat()
        ).limit(5000).execute().data or []
    except Exception as e:
        logger.warning('days_below %s: %s', employee_id, e)
        return 0

    by_day = {}
    for r in rows:
        if not _counts(r):
            continue
        ts = (r.get('created_at') or '')[:10]
        by_day[ts] = by_day.get(ts, 0) + 1

    streak = 0
    for i in range(1, look_back + 1):
        d = _day_start(i)
        if d.weekday() in OFF_DAYS:
            continue
        # السبت نص يوم — الهدف عليه نصّه (بحد أدنى ١، عشان نص
        # الهدف مايبقاش صفر ويخلّي اليوم يعدّي على الفاضي)
        day_target = max(1, round(target / 2)) if d.weekday() in HALF_DAYS \
            else target
        if by_day.get(d.strftime('%Y-%m-%d'), 0) >= day_target:
            break
        streak += 1
    return streak


def _work_started_days_ago(db, employee_id):
    """
    من كام يوم أقدم ليد في إيد المندوب دلوقتي؟

    بيرجّع None لو مانعرفش (فالعدّاد يشتغل عادي) — عشان عطل في
    الاستعلام مايلغيش المحاسبة عن الفريق كله.
    """
    try:
        r = db.table('leads').select('assigned_at').eq(
            'assigned_to', employee_id).eq('is_active', True).not_.is_(
            'assigned_at', 'null').order('assigned_at').limit(1).execute()
    except Exception as e:
        logger.warning('work_started %s: %s', employee_id, e)
        return None
    rows = r.data or []
    if not rows:
        return None
    ts = rows[0].get('assigned_at')
    if not ts:
        return None
    try:
        clean = str(ts).replace('Z', '').split('+')[0]
        return (datetime.utcnow() - datetime.fromisoformat(clean)).days
    except Exception as e:
        # تاريخ بصيغة مش متوقّعة. بنرجّع None (= العدّاد يشتغل عادي)
        # بس **بصوت** — الرجوع الصامت هنا معناه إن المحاسبة اتغيّرت
        # ومحدش يعرف ليه.
        logger.warning('work_started: تاريخ مش مقروء %r: %s', ts, e)
        return None


def stage_for(days_below):
    """المرحلة من عدد الأيام. None يعني كله تمام."""
    if days_below >= STAGE_RECLAIM:
        return 'reclaim'
    if days_below >= STAGE_HOLD:
        return 'hold'
    if days_below >= STAGE_WARN:
        return 'warn'
    return None


def _open_leads(db, employee_id):
    """عدد الليدز المفتوحة المتعيّنة للموظف. بيرجّع 0 لو فشل."""
    try:
        r = db.table('leads').select('id', count='exact').eq(
            'assigned_to', employee_id).eq(
            'is_active', True).limit(1).execute()
        return r.count if r.count is not None else len(r.data or [])
    except Exception as e:
        logger.warning('open_leads %s: %s', employee_id, e)
        return 0


def evaluate(db):
    """
    تقييم كل المندوبين النشطين.

    بيرجّع: {'target': {...}, 'agents': [{employee_id, name, days_below,
             stage, open_leads}]}
    """
    base = compute_daily_baseline(db)
    target = base['target']
    try:
        agents = db.table('employees').select('id, full_name').eq(
            'role', 'sales_agent').eq('is_active', True).execute().data or []
    except Exception as e:
        # ⚠️ **قايمة فاضية معناها «مفيش حد تحت الحد» — وده كذب.**
        # لو الاستعلام فشل، إحنا مانعرفش مين تحت الحد؛ مش عارفين
        # إن مفيش حد. الفرق بينهم هو الفرق بين «كله تمام» و«ماقدرناش
        # نشوف». `error` بيخلّي اللي بيقرا يعرف إن دي التانية.
        logger.error('evaluate agents فشل — النتيجة مش موثوقة: %s', e)
        return {'target': base, 'agents': [], 'error': str(e)}

    out = []
    for a in agents:
        # ⚠️ اللي معهوش ليدز **مايتقيّمش**.
        # ٧ من ١٣ مندوب عندك معاهمش ولا ليد واحد. دول مش واقفين —
        # دول محدش داهم شغل. محاسبة حد على إنه ماشتغلش على ليدز
        # مش موجودة عنده ظلم صريح، وكانت هتخلّي الحد يتقال عليه
        # إنه غير عادل من أول يوم — وساعتها مايتاخدش بجد أبداً.
        if _open_leads(db, a['id']) < MIN_LEADS_TO_EVALUATE:
            continue
        below = agent_days_below(db, a['id'], target)
        st = stage_for(below)
        if not st:
            continue
        out.append({
            'employee_id': a['id'],
            'name': a.get('full_name') or 'مندوب',
            'days_below': below,
            'stage': st,
        })
    out.sort(key=lambda x: -x['days_below'])
    return {'target': base, 'agents': out}


# ═══════════════════════════════════════════════════════════════
#  التنفيذ
# ═══════════════════════════════════════════════════════════════

def is_on_hold(db, employee_id):
    """
    هل المندوب موقوف عن استلام ليدز جديدة؟

    بيفشل **مفتوح** عن قصد: لو الحساب وقع، المندوب بياخد ليدز عادي.
    العكس (نفشل مقفول) معناه إن عطل في الاستعلام بيوقف توزيع الليدز
    على الشركة كلها — والضرر ده أكبر بكتير من إن واقف ياخد ليد زيادة.
    """
    if not ENFORCE:
        return False
    try:
        # نفس قاعدة evaluate: تحت الحد الأدنى للليدز = مايتحاسبش.
        # ووقف الليدز عن حد معاه ٢ ليد بيخلّيه يفضل معاه ٢ للأبد.
        if _open_leads(db, employee_id) < MIN_LEADS_TO_EVALUATE:
            return False
        base = compute_daily_baseline(db)
        below = agent_days_below(db, employee_id, base['target'])
        return stage_for(below) in ('hold', 'reclaim')
    except Exception as e:
        logger.warning('is_on_hold %s: %s', employee_id, e)
        return False


def messages_for(item, target):
    """رسالتين: واحدة للمندوب وواحدة للإدارة."""
    n, name = item['days_below'], item['name']
    if item['stage'] == 'warn':
        return (
            f'⚠️ إمبارح ماوصلتش الحد ({target} حركة). '
            f'النهاردة لسه قدامك — ابدأ بالليدز اللي مستنية رد.',
            None)
    if item['stage'] == 'hold':
        return (
            f'⏸️ {n} يوم تحت الحد. مش هتاخد ليدز جديدة لحد ما تشتغل '
            f'على اللي معاك.',
            f'{name}: {n} يوم تحت الحد — اتوقف عن استلام ليدز جديدة.')
    return (
        f'🔄 {n} يوم تحت الحد. الليدز الساكتة اللي معاك رجعت للبول '
        f'عشان حد تاني يشتغل عليها.',
        f'{name}: {n} يوم تحت الحد — الليدز الساكتة اترجعت للبول.')
