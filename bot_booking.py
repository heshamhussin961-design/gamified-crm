"""
حجز مواعيد من البوت — مكالمة أو معاينة مع المندوب المسؤول.

⚠️ ليه: آخر محطة في المحادثة كانت «زميلي هيكلمك». العميل الساخن بيخرج
بوعد مش بميعاد، والوعد ده ملوش صاحب ولا وقت — والمندوب بيكلّمه بعد
ساعات وهو بقى مع شركة تانية. الميعاد المحدد بيحوّل «هيكلمك» لالتزام
بيبان في جدول المندوب وبيتفكّر بيه العميل.

التصميم **من غير موديل لغوي** عن قصد:
  • الأوقات بتتحسب من إعداد الأدمن (`bot_booking` في app_settings) ومن
    مواعيد المندوب المحجوزة — الموديل مايعرفش جدول حد ومايصحّش يخترعه.
  • اختيار العميل («١» / «التاني» / «الأولى») بيتفهم بقاعدة بسيطة.
    لو الرد مش اختيار واضح، المحادثة بتكمل عادي مع البوت.

الوقت كله UTC في القاعدة، وبيتعرض بتوقيت دبي (UTC+4، مفيش توقيت صيفي).
"""
import contextlib
import re
from datetime import datetime, timedelta, timezone

from core import get_setting, logger

DXB = timezone(timedelta(hours=4))

DEFAULT_SETTINGS = {
    'enabled': True,
    'weekdays': [0, 1, 2, 3, 4, 5],   # الاتنين → السبت (Python: الاتنين = 0)
    'start_hour': 10,
    'end_hour': 19,                   # آخر ميعاد يبدأ قبل الساعة دي
    'slot_minutes': 60,
    'min_lead_hours': 3,              # أقرب ميعاد بعد ٣ ساعات على الأقل
    'days_ahead': 4,
}

# ⚠️ عرض الميعاد كان عربي دايماً — حتى لما العميل بيكتب إنجليزي.
# العميل بيشوف رد إنجليزي ورا سطر فاضي كلام عربي مايفهمهوش،
# فمابيختارش ميعاد أصلاً. اتقاس في bot_eval (synth-05).
_EN_DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
_AR_DAYS = ['الاتنين', 'التلات', 'الأربع', 'الخميس', 'الجمعة', 'السبت', 'الحد']
_BOOKING_KW = ('ميعاد', 'موعد', 'معاينة', 'معاينه', 'اشوف الشقة', 'أشوف الشقة', 'اشوف الوحدة',
               'مكالمة', 'مكالمه', 'كلمني', 'اتصل', 'اتصال', 'زيارة', 'viewing', 'call me',
               'appointment', 'meeting', 'visit')
_OFFER_TTL_HOURS = 24


def settings():
    cfg = dict(DEFAULT_SETTINGS)
    got = get_setting('bot_booking', None)
    if isinstance(got, dict):
        cfg.update({k: v for k, v in got.items() if k in DEFAULT_SETTINGS})
    return cfg


def wants_booking(text: str) -> bool:
    t = (text or '').lower()
    return any(k in t for k in _BOOKING_KW)


def fmt_slot(iso: str, lang: str = 'ar') -> str:
    """«السبت 20/9 الساعة 11:00» بتوقيت دبي."""
    d = datetime.fromisoformat(iso).astimezone(DXB)
    if lang == 'en':
        return f'{_EN_DAYS[d.weekday()]} {d.day}/{d.month} at {d:%H:%M}'
    return f'{_AR_DAYS[d.weekday()]} {d.day}/{d.month} الساعة {d:%H:%M}'


def _busy(supabase, employee_id, start, end):
    if not employee_id:
        return set()
    try:
        rows = supabase.table('appointments').select('starts_at').eq(
            'employee_id', employee_id).eq('status', 'booked').gte(
            'starts_at', start.isoformat()).lte('starts_at', end.isoformat()).execute().data or []
    except Exception:
        logger.warning('حجز: تعذّر قراءة مواعيد المندوب', exc_info=True)
        return set()
    out = set()
    for r in rows:
        with contextlib.suppress(TypeError, ValueError):
            out.add(datetime.fromisoformat(str(r['starts_at']).replace('Z', '+00:00'))
                    .astimezone(timezone.utc).replace(second=0, microsecond=0))
    return out


def free_slots(supabase, employee_id, now=None, count=2):
    """أول `count` مواعيد فاضية عند المندوب — أيام مختلفة لو أمكن، عشان الاختيار يبقى حقيقي."""
    cfg = settings()
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    earliest = now + timedelta(hours=float(cfg['min_lead_hours']))
    horizon = now + timedelta(days=int(cfg['days_ahead']) + 1)
    busy = _busy(supabase, employee_id, now, horizon)
    step = timedelta(minutes=int(cfg['slot_minutes']))
    picked, days_used = [], set()
    day = earliest.astimezone(DXB).replace(hour=0, minute=0, second=0, microsecond=0)
    while day <= horizon.astimezone(DXB) and len(picked) < count:
        if day.weekday() in cfg['weekdays']:
            t = day.replace(hour=int(cfg['start_hour']))
            last = day.replace(hour=int(cfg['end_hour']))
            while t < last:
                tu = t.astimezone(timezone.utc)
                if tu >= earliest and tu not in busy and day.date() not in days_used:
                    picked.append(tu.isoformat())
                    days_used.add(day.date())
                    break
                t += step
        day += timedelta(days=1)
    return picked


def offer_text(slots, lang: str = 'ar'):
    if lang == 'en':
        return '\n'.join(
            ['Would you like to set a call with your consultant? '
             'Reply with the number that suits you:']
            + [f'{i}) {fmt_slot(s, lang)}' for i, s in enumerate(slots, 1)])
    lines = ['تحب نحدد ميعاد مكالمة مع زميلك؟ ابعت رقم الميعاد اللي يناسبك:']
    lines += [f'{i}) {fmt_slot(s)}' for i, s in enumerate(slots, 1)]
    return '\n'.join(lines)


_CHOICE = [
    (re.compile(r'^\s*(1|١|الاول|الأول|الاولى|الأولى|اول|أول|الأوله)\b'), 0),
    (re.compile(r'^\s*(2|٢|التاني|الثاني|التانية|الثانية|تاني|ثاني)\b'), 1),
]


def parse_choice(text: str, slots):
    """رقم الميعاد اللي العميل اختاره — أو None لو الرد مش اختيار واضح."""
    t = (text or '').strip().lower().replace('ميعاد', '').replace('رقم', '').strip()
    # «1 مليون ونص» مش اختيار ميعاد — الاختيار رد قصير.
    if len(t.split()) > 3:
        return None
    for rx, idx in _CHOICE:
        if rx.search(t) and idx < len(slots):
            return idx
    return None


def offer_is_fresh(cd: dict, now=None) -> bool:
    at = cd.get('_offer_at')
    if not cd.get('_offered_slots') or not at:
        return False
    now = now or datetime.now(timezone.utc)
    with contextlib.suppress(TypeError, ValueError):
        return now - datetime.fromisoformat(at) <= timedelta(hours=_OFFER_TTL_HOURS)
    return False


def book(supabase, *, phone, conv_id, employee_id, starts_at, lead_id=None):
    """يسجّل الميعاد. بيرجّع الصف أو None (لو الوقت اتحجز في الثانية دي)."""
    if employee_id and datetime.fromisoformat(starts_at).astimezone(timezone.utc).replace(
            second=0, microsecond=0) in _busy(
            supabase, employee_id,
            datetime.fromisoformat(starts_at) - timedelta(minutes=1),
            datetime.fromisoformat(starts_at) + timedelta(minutes=1)):
        return None
    row = {
        'lead_id': lead_id, 'conversation_id': conv_id, 'employee_id': employee_id,
        'customer_phone': phone, 'starts_at': starts_at, 'kind': 'call',
        'status': 'booked', 'source': 'whatsapp_bot',
    }
    try:
        r = supabase.table('appointments').insert(row).execute()
        return (r.data or [row])[0]
    except Exception:
        logger.error('حجز: تعذّر تسجيل الميعاد لـ%s', phone, exc_info=True)
        return None


def due_reminders(supabase, now=None, hours_before=3):
    """المواعيد اللي فاضل عليها أقل من `hours_before` ولسه ماتفكّرتش."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    try:
        return supabase.table('appointments').select('*').eq('status', 'booked').is_(
            'reminded_at', 'null').gt('starts_at', now.isoformat()).lte(
            'starts_at', (now + timedelta(hours=hours_before)).isoformat()).limit(50).execute().data or []
    except Exception:
        logger.warning('حجز: تعذّر قراءة التذكيرات', exc_info=True)
        return []


def reminder_text(appt, agent_name=''):
    who = f' مع {agent_name}' if agent_name else ''
    return f'تذكير 🙏 ميعاد مكالمتك{who} {fmt_slot(appt["starts_at"])}. لو محتاج تغيّره ابعتلنا هنا.'
