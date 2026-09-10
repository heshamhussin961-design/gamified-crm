"""
🔔 AL SAEB CRM — Employee Handoff Escalation Engine
====================================================
لما البوت يحوّل عميل لموظف:
  1. نسجّل تحويل في lead_handoffs (سجل المدير يشوف فيه كل حاجة).
  2. نبعت للموظف على الواتساب: في عميل + مواصفاته + نصيحة الذكاء (اتصال ولا رسالة).
  3. نفضّل نفكّر الموظف كل 15 دقيقة لحد ما يرد "خلاص بقى معايا".
  4. بالليل (10م–8ص) نأجّل، وأول الصبح نبعت كل المعلّق دفعة واحدة.

كل دوال الإرسال بتتنفّذ عبر send_fn اللي بيجي من الـ caller (wa_gateway).
"""

import contextlib
import logging
import re
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

# إعدادات (قابلة للتعديل عبر env في app.py لو حبّينا)
QUIET_START = 22          # 10 مساءً
QUIET_END = 8             # 8 صباحاً
REMINDER_MINUTES = 15     # تذكير كل 15 دقيقة (ربع ساعة)
MAX_REMINDERS = 12        # سقف أمان للتذكيرات

_ACK_PATTERNS = (
    'خلاص', 'استلمت', 'استلمته', 'معايا', 'انا مسكته', 'انا مسكتها', 'مسكت',
    'تمام انا', 'انا هكلمه', 'انا هكلمها', 'حاضر استلمت', 'ok got it', 'taken', 'got it',
)


def _now(now=None):
    return now or datetime.now(timezone.utc)


def is_quiet_hours(now=None, start=QUIET_START, end=QUIET_END) -> bool:
    """هل دلوقتي وقت هدوء (بالليل)؟ (بتوقيت UTC؛ المواعيد ثابتة)."""
    h = _now(now).hour
    if start <= end:
        return start <= h < end
    return h >= start or h < end   # نافذة بتعدّي منتصف الليل


def recommend_action(score: int, ai_action: str | None) -> str:
    """نصيحة للموظف: اتصال للعميل الجاد، واتساب لو مش متأكد."""
    a = (ai_action or '').lower()
    if a in ('call', 'meeting', 'close_deal'):
        return 'call'
    if a in ('drop',):
        return 'whatsapp'
    return 'call' if (score or 0) >= 65 else 'whatsapp'


def build_employee_message(h: dict) -> str:
    """نص رسالة الواتساب اللي تتبعت للموظف."""
    name = h.get('customer_name') or 'عميل'
    phone = h.get('customer_phone') or ''
    summary = h.get('summary') or 'بيستفسر عن عقار'
    score = h.get('ai_score') or 0
    hot = '🔥 ساخن' if score >= 65 else ('🌤️ مهتم' if score >= 40 else '❄️ بارد')
    if h.get('recommended_action') == 'call':
        advice = '📞 النصيحة: العميل ده جاد — اتصل بيه دلوقتي مكالمة.'
    else:
        advice = '💬 النصيحة: ابعتله رسالة واتساب الأول وشوف رده.'
    reminders = h.get('reminders_sent') or 0
    head = '🔔 عميل جديد محوّل لحضرتك' if reminders == 0 else '⏰ تذكير: لسه في عميل مستني'
    return (
        f"{head}\n\n"
        f"👤 الاسم: {name}\n"
        f"📱 الموبايل: {phone}\n"
        f"🏷️ الحالة: {hot}\n"
        f"📝 المطلوب: {summary}\n\n"
        f"{advice}\n\n"
        f"✅ أول ما تستلمه ردّ هنا بكلمة: «خلاص بقى معايا» عشان نوقف التذكير."
    )


# ═══════════════════════════════════════════════════════════════
# إنشاء تحويل
# ═══════════════════════════════════════════════════════════════

def create_handoff(supabase, *, lead_id, employee_id, customer_phone, customer_name,
                   summary, recommended_action, ai_score, account_id, chat_jid) -> dict | None:
    """يسجّل تحويل جديد في lead_handoffs **ويسند الليد للموظف فعلاً**.

    ⚠️⚠️ **التحويل كان بيتقال ومابيحصلش.**

    اتكشف بقياس على الإنتاج يوم ١٠ سبتمبر ٢٠٢٦. الدالة كانت بتعمل
    صف في `lead_handoffs` وتبعت إشعار للموظف — و**مابتلمسش**
    `leads.assigned_to` خالص.

    يعني البوت يقول للعميل «هوصّلك بمازن»، ومازن يجيله واتساب
    «ليد جديد»، ويفتح النظام… ومايلاقيش الليد. لأن الليد لسه
    متسند لبشير.

    الأرقام وقت الاكتشاف (٤٤ تحويل من ٢٩ أغسطس لـ٩ سبتمبر):

        الليد متسند للموظف الصح : 13
        الليد متسند لحد تاني    : 21   ← التحويل مااتنفّذش
        من غير موظف محدد        :  3
        الحالة `pending`        : 44   ← ولا واحد اتقفل

    ٢١ من ٣٤ يعني **٦٢٪ من التحويلات كانت كلام**. والإشعار بيوصل،
    فالموظف بيفتكر إن فيه عطل في شاشته — مش إن التحويل نفسه
    مااتعملش.

    ⚠️ الإسناد بيحصل **حتى لو الليد متسند لحد تاني** — ده معنى
    التحويل نفسه. المالك القديم بيتسجّل في اللوج عشان يفضل
    متتبَّع، لأن ليد بيغيّر صاحبه في صمت مشكلة تانية.
    """
    try:
        row = {
            'lead_id': lead_id, 'employee_id': employee_id,
            'customer_phone': customer_phone, 'customer_name': customer_name,
            'summary': summary, 'recommended_action': recommended_action,
            'ai_score': ai_score, 'account_id': account_id, 'chat_jid': chat_jid,
            'status': 'pending', 'reminders_sent': 0,
        }
        res = supabase.table('lead_handoffs').insert(row).execute()
        handoff = (res.data or [row])[0]
    except Exception as e:
        logger.error('create_handoff error: %s', e)
        return None

    # ── الإسناد الفعلي — ده اللي كان ناقص ──
    if lead_id and employee_id:
        assign_lead_to(supabase, lead_id, employee_id)
    elif lead_id or employee_id:
        # ⚠️ تحويل ناقص طرف. بيفضل يتعمل عشان الإشعار يوصل، بس
        # لازم يتقال — مش وضع طبيعي.
        logger.warning(
            'تحويل ناقص: lead_id=%s employee_id=%s — الإسناد مش هيحصل',
            lead_id, employee_id)

    return handoff


def assign_lead_to(supabase, lead_id, employee_id) -> bool:
    """يسند الليد لموظف فعلاً. بيرجّع True لو الإسناد اتأكد.

    ⚠️ **بيتأكد من النتيجة، مابيفترضهاش.** الكتابة ممكن تعدّي من
    غير ما تغيّر صف واحد (معرّف غلط، صف اتمسح، صلاحية) — والفرق
    بين «بعتنا الأمر» و«الليد بقى فعلاً عنده» هو كل الحكاية هنا.
    """
    if not lead_id or not employee_id:
        return False
    try:
        # المالك القديم للّوج بس. لو القراءة فشلت، ده مايوقفش
        # التحويل — بس **بيتقال**، عشان أثر «الليد راح من مين»
        # مايضيعش في صمت.
        prev = None
        try:
            r = supabase.table('leads').select('assigned_to').eq(
                'id', lead_id).limit(1).execute()
            if r.data:
                prev = r.data[0].get('assigned_to')
        except Exception as e:
            logger.warning('مقدرناش نقرا مالك الليد %s قبل التحويل: %s', lead_id, e)

        # ⚠️ مفيش اختصار «هو عنده خلاص، بلاش نكتب».
        #
        # الاختصار ده بيوفّر كتابة رخيصة وبيكلّف مسار **مش متفحوص**:
        # الحالة الأشهر (الليد عند نفس الموظف) بتعدّي من غير ما حد
        # يتأكد إن الإسناد فعلاً صح. والكتابة idempotent أصلاً.
        supabase.table('leads').update({
            'assigned_to': employee_id,
            'assigned_at': _now().isoformat(),
        }).eq('id', lead_id).execute()

        # التأكيد: نقرا تاني بدل ما نصدّق إن التحديث نجح
        check = supabase.table('leads').select('assigned_to').eq(
            'id', lead_id).limit(1).execute()
        ok = bool(check.data) and check.data[0].get('assigned_to') == employee_id

        if ok:
            logger.info('التحويل اتنفّذ: الليد %s بقى عند %s (كان عند %s)',
                        lead_id, employee_id, prev or 'محدش')
        else:
            logger.error(
                'التحويل فشل: الليد %s لسه مش عند %s — الموظف هياخد إشعار '
                'بليد مش هيلاقيه', lead_id, employee_id)
        return ok
    except Exception as e:
        logger.error('فشل إسناد الليد %s للموظف %s: %s', lead_id, employee_id, e)
        return False


def _employee_whatsapp(supabase, employee_id: str) -> str | None:
    if not employee_id:
        return None
    with contextlib.suppress(Exception):
        r = supabase.table('employees').select('whatsapp').eq(
            'id', employee_id).limit(1).execute()
        if r.data:
            return (r.data[0].get('whatsapp') or '').lstrip('+').replace(' ', '') or None
    return None


def send_first_notification(supabase, handoff: dict, send_fn, now=None) -> bool:
    """يبعت أول إشعار للموظف فوراً (لو مش وقت هدوء). send_fn(account_id, to, text)."""
    if is_quiet_hours(now):
        return False   # هيتبعت الصبح عبر run_escalations
    return _send_one(supabase, handoff, send_fn, now)


def _send_one(supabase, h: dict, send_fn, now=None) -> bool:
    to = _employee_whatsapp(supabase, h.get('employee_id'))
    if not to or not h.get('account_id'):
        return False
    text = build_employee_message(h)
    try:
        send_fn(h['account_id'], to, text)
    except Exception as e:
        logger.error('send handoff notification failed: %s', e)
        return False
    with contextlib.suppress(Exception):
        supabase.table('lead_handoffs').update({
            'reminders_sent': (h.get('reminders_sent') or 0) + 1,
            'last_reminder_at': _now(now).isoformat(),
        }).eq('id', h['id']).execute()
    return True


# ═══════════════════════════════════════════════════════════════
# التذكير المجدوَل + دفعة الصبح
# ═══════════════════════════════════════════════════════════════

def run_escalations(supabase, send_fn, now=None) -> dict:
    """
    يتنده كل ~15 دقيقة. يبعت/يفكّر الموظفين بالتحويلات المعلّقة.
    بالليل بيسكت؛ أول الصبح بيبعت كل المعلّق (دفعة الصبح).
    """
    now = _now(now)
    if is_quiet_hours(now):
        return {'skipped': 'quiet_hours', 'sent': 0}

    sent = 0
    try:
        rows = supabase.table('lead_handoffs').select('*').eq(
            'status', 'pending').limit(500).execute().data or []
    except Exception as e:
        logger.error('run_escalations fetch error: %s', e)
        rows = []

    cutoff = now - timedelta(minutes=REMINDER_MINUTES)
    for h in rows:
        if (h.get('reminders_sent') or 0) >= MAX_REMINDERS:
            with contextlib.suppress(Exception):
                supabase.table('lead_handoffs').update(
                    {'status': 'expired'}).eq('id', h['id']).execute()
            continue
        last = h.get('last_reminder_at')
        due = True
        if last:
            with contextlib.suppress(Exception):
                due = datetime.fromisoformat(str(last).replace('Z', '+00:00')) <= cutoff
        if due and _send_one(supabase, h, send_fn, now):
            sent += 1
    return {'sent': sent}


# ═══════════════════════════════════════════════════════════════
# استلام الموظف ("خلاص بقى معايا")
# ═══════════════════════════════════════════════════════════════

def is_employee_ack(text: str) -> bool:
    t = re.sub(r'[^\w\s]', ' ', (text or '')).lower()
    return any(p in t for p in _ACK_PATTERNS)


def _employee_by_whatsapp(supabase, employee_phone: str) -> str | None:
    phone = (employee_phone or '').lstrip('+').replace(' ', '')
    if not phone:
        return None
    with contextlib.suppress(Exception):
        r = supabase.table('employees').select('id').eq('whatsapp', phone).limit(1).execute()
        if not r.data:
            r = supabase.table('employees').select('id').eq('whatsapp', '+' + phone).limit(1).execute()
        if r.data:
            return r.data[0]['id']
    return None


def acknowledge(supabase, employee_phone: str, text: str) -> dict:
    """
    لو الرسالة جاية من رقم موظف وفيها كلمة استلام (مثل "خلاص بقى معايا" أو
    "انا كلمته دلوقتي")، نقفل أقدم تحويل معلّق ليه ونوقف تذكيره.

    بيرجّع: {'acked': عدد اللي اتقفل, 'employee_id': id أو None}
    """
    if not employee_phone or not is_employee_ack(text):
        return {'acked': 0, 'employee_id': None}
    emp_id = _employee_by_whatsapp(supabase, employee_phone)
    if not emp_id:
        return {'acked': 0, 'employee_id': None}
    count = 0
    with contextlib.suppress(Exception):
        # نقفل أقدم تحويل معلّق (اللي هو بيشتغل عليه دلوقتي) — واحد بس
        pend = supabase.table('lead_handoffs').select('id').eq(
            'employee_id', emp_id).eq('status', 'pending').order(
            'created_at', desc=False).limit(1).execute().data or []
        for h in pend:
            supabase.table('lead_handoffs').update({
                'status': 'acknowledged',
                'acknowledged_at': _now().isoformat(),
            }).eq('id', h['id']).execute()
            count += 1
    return {'acked': count, 'employee_id': emp_id}


def send_next_pending(supabase, employee_id: str, send_fn, now=None) -> bool:
    """بعد ما الموظف يستلم عميل، نبعتله العميل اللي بعده فوراً (لو فيه)."""
    if not employee_id or is_quiet_hours(now):
        return False
    with contextlib.suppress(Exception):
        nxt = supabase.table('lead_handoffs').select('*').eq(
            'employee_id', employee_id).eq('status', 'pending').order(
            'created_at', desc=False).limit(1).execute().data or []
        if nxt:
            return _send_one(supabase, nxt[0], send_fn, now)
    return False


# ═══════════════════════════════════════════════════════════════
# إحصائيات الموظفين (المدير يشوف مين معاه إيه)
# ═══════════════════════════════════════════════════════════════

def employee_stats(supabase) -> list:
    """
    لكل موظف: كام عميل محوّل له (نشط/مستلم)، وكام اتصال ورسالة ومتابعة.
    calls/messages بييجوا من عدّادات الموظف؛ المتابعات من actions_log.
    """
    employees = []
    with contextlib.suppress(Exception):
        employees = supabase.table('employees').select(
            'id, full_name, whatsapp, total_calls, total_messages'
        ).eq('role', 'sales_agent').execute().data or []

    handoffs = []
    with contextlib.suppress(Exception):
        handoffs = supabase.table('lead_handoffs').select(
            'employee_id, status, customer_name, customer_phone').limit(5000).execute().data or []

    # متابعات من actions_log (call_made / whatsapp_sent / follow_up)
    follow = {}
    with contextlib.suppress(Exception):
        rows = supabase.table('actions_log').select('employee_id, action').limit(20000).execute().data or []
        for r in rows:
            eid = r.get('employee_id')
            act = (r.get('action') or '')
            if not eid:
                continue
            d = follow.setdefault(eid, {'calls': 0, 'whatsapp': 0, 'followups': 0})
            if 'call' in act:
                d['calls'] += 1
            if 'whatsapp' in act or 'message' in act:
                d['whatsapp'] += 1
            if 'follow' in act:
                d['followups'] += 1

    out = []
    for e in employees:
        eid = e['id']
        my = [h for h in handoffs if h.get('employee_id') == eid]
        active = [h for h in my if h.get('status') == 'pending']
        acked = [h for h in my if h.get('status') == 'acknowledged']
        f = follow.get(eid, {})
        out.append({
            'employee_id': eid,
            'name': e.get('full_name'),
            'whatsapp': e.get('whatsapp'),
            'customers_total': len(my),
            'customers_waiting': len(active),
            'customers_handled': len(acked),
            'current_customers': [
                {'name': h.get('customer_name'), 'phone': h.get('customer_phone')}
                for h in (active + acked)[:20]
            ],
            'calls': e.get('total_calls') or f.get('calls', 0),
            'whatsapp_messages': e.get('total_messages') or f.get('whatsapp', 0),
            'followups': f.get('followups', 0),
        })
    return out


# ═══════════════════════════════════════════════════════════════
# تصعيد المشاكل/الشكاوى الخطيرة للإدارة
# ═══════════════════════════════════════════════════════════════

MANAGEMENT_ROLES = ('admin', 'manager')


def _management_contacts(supabase) -> list:
    """يرجّع المديرين/الأدمن اللي عندهم رقم واتساب لاستقبال التصعيد."""
    out = []
    with contextlib.suppress(Exception):
        r = supabase.table('employees').select('id, full_name, whatsapp, role').in_(
            'role', list(MANAGEMENT_ROLES)).execute()
        for e in (r.data or []):
            wa = (e.get('whatsapp') or '').lstrip('+').replace(' ', '')
            if wa:
                out.append({'id': e['id'], 'name': e.get('full_name') or 'مدير', 'whatsapp': wa})
    return out


def notify_management(supabase, send_fn, *, account_id, customer_phone,
                      customer_name=None, complaint_text='') -> dict:
    """يصعّد مشكلة/شكوى خطيرة لكل المديرين وصاحب الشركة على الواتساب فوراً.
    send_fn(account_id, to, text)."""
    contacts = _management_contacts(supabase)
    name = customer_name or 'عميل'
    msg = (
        '🚨 *تصعيد عاجل للإدارة* 🚨\n'
        f'العميل {name} ({customer_phone}) عنده مشكلة/شكوى محتاجة تدخّل فوري.\n'
        f'💬 كلامه: {(complaint_text or "")[:300]}\n'
        'برجاء التواصل معاه في أقرب وقت.'
    )
    sent = 0
    for c in contacts:
        with contextlib.suppress(Exception):
            send_fn(account_id, c['whatsapp'], msg)
            sent += 1
    with contextlib.suppress(Exception):
        supabase.table('lead_handoffs').insert({
            'customer_phone': customer_phone,
            'customer_name': name,
            'summary': 'تصعيد إدارة: ' + (complaint_text or '')[:200],
            'status': 'escalated_management',
            'account_id': account_id,
        }).execute()
    return {'notified': sent, 'contacts': len(contacts)}
