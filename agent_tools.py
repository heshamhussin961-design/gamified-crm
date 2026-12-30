"""
agent_tools.py — الأدوات اللي صائب يقدر ينديها.

═══════════════════════════════════════════════════════════════════
 ليه الملف ده موجود
═══════════════════════════════════════════════════════════════════

صائب قبل كده كان بيرد بـ**مطابقة كلمات مفتاحية** (`_match_topic`)
على قايمة مواضيع مثبتة. يعني «الليدز عاملة إيه؟» بترد، و«فيه كام ليد
مامحدش كلّمه من أسبوع؟» بترد «مش فاهم» — نفس السؤال بصيغة تانية.

وكان بينفّذ **خمس أفعال** مكتوبة في الكود بس.

الحل مش إضافة كلمات مفتاحية أكتر — ده سباق مالوش آخر. الحل إن
الموديل ياخد **أدوات حقيقية** ويقرر هو ينده أنهي واحدة. الذكاء
بيبقى في اختيار الأداة وتفسير النتيجة، مش في حفظ صيغ الأسئلة.

═══════════════════════════════════════════════════════════════════
 نموذج الأمان — أهم جزء
═══════════════════════════════════════════════════════════════════

١. **مفيش صلاحيات خاصة.** كل أداة بتشتغل بـ`db` العادي وبهوية
   المستخدم اللي بيكلّم صائب. لو المستخدم مايقدرش يشوف حاجة،
   صائب مايقدرش يشوفها ليه.

٢. **القراية بتتنفّذ، الكتابة بتتقترح بس.** أي أداة بتغيّر بيانات
   `WRITE_TOOLS` مابتنفّذش خالص هنا — بترجّع **اقتراح** لازم
   المستخدم يوافق عليه بـ`POST /api/agent/act`. السبب إن التوزيع
   بيغيّر شغل ١٧ موظف في لحظة، ولو اتنفّذ من كلمة اتفهمت غلط مفيش
   «تراجع».

٣. **التنفيذ بيتسجّل باسم اللي وافق** مش باسم صائب — عشان يبان
   مين قرّر لو حصل خلاف بعدين.

٤. **نتايج الأدوات بيانات مش تعليمات.** أسماء العملاء والملاحظات
   جاية من مصادر خارجية (ويبهوك، استيراد)، فبتتغلّف بحدود قبل ما
   ترجع للموديل — نفس اللي بنعمله في `ai_client._as_data`.
"""

import json
from datetime import datetime, timedelta

from core import db, logger

# ═══════════════════════════════════════════════════════════════
#  عزل البيانات الراجعة للموديل
# ═══════════════════════════════════════════════════════════════

_MAX_FIELD = 200


def _safe(value):
    """قيمة جاية من القاعدة، جاهزة ترجع للموديل."""
    if value is None:
        return None
    if isinstance(value, (int, float, bool)):
        return value
    s = str(value).replace('<<<', '').replace('>>>', '')
    return s[:_MAX_FIELD] + '…' if len(s) > _MAX_FIELD else s


def _rows(res, limit=50):
    """صفوف نضيفة من رد PostgREST."""
    data = getattr(res, 'data', None) or []
    return [{k: _safe(v) for k, v in row.items()} for row in data[:limit]]


def _iso_days_ago(days):
    return (datetime.utcnow() - timedelta(days=int(days))).isoformat()


# ═══════════════════════════════════════════════════════════════
#  أدوات القراية — بتتنفّذ فوراً
# ═══════════════════════════════════════════════════════════════

def leads_overview(**_):
    """أرقام الليدز: الإجمالي، حسب الحالة، وغير الموزّع."""
    # ⚠️ **من غير `quiet()` هنا عن قصد.**
    #
    # أول نسخة كانت ملفوفة كلها في `quiet('leads_overview')`، يعني
    # لو الاستعلام فشل الدالة بترجّع `{}` — والموديل بيقراها
    # «صفر ليد» ويقولها للمستخدم **كحقيقة**. رد غلط بثقة أسوأ من
    # رد «مش عارف».
    #
    # الاستثناء بيطلع لـ`run()` اللي بيحوّله لـ`{'error': …}` —
    # فالموديل يعرف إن الأداة فشلت ويقول كده بدل ما يخترع رقم.
    out = {}
    total = db.table('leads').select('id', count='exact').limit(0).execute()
    out['total'] = getattr(total, 'count', 0) or 0
    unassigned = db.table('leads').select('id', count='exact').is_(
        'assigned_to', 'null').eq('is_active', True).limit(0).execute()
    out['unassigned'] = getattr(unassigned, 'count', 0) or 0
    by_status = {}
    for st in ('new', 'contacted', 'interested', 'meeting_set',
               'negotiation', 'closed_won', 'closed_lost', 'no_answer'):
        r = db.table('leads').select('id', count='exact').eq(
            'status', st).limit(0).execute()
        by_status[st] = getattr(r, 'count', 0) or 0
    out['by_status'] = by_status
    return out


def search_leads(query=None, status=None, limit=15, **_):
    """بحث في الليدز بالاسم/الموبايل/الإيميل، مع فلتر حالة اختياري."""
    from core import or_ilike
    limit = min(int(limit or 15), 40)
    q = db.table('leads').select(
        'id, name, phone, status, source, quality, assigned_to, created_at')
    if query:
        q = q.or_(or_ilike(('name', 'phone', 'email'), str(query)))
    if status:
        q = q.eq('status', str(status))
    res = q.order('created_at', desc=True).limit(limit).execute()
    return {'count': len(_rows(res, limit)), 'leads': _rows(res, limit)}


def stale_leads(days=7, limit=20, **_):
    """ليدز مسنودة لموظف وماتحركتش من كذا يوم."""
    limit = min(int(limit or 20), 50)
    res = db.table('leads').select(
        'id, name, phone, status, assigned_to, updated_at'
    ).not_.is_('assigned_to', 'null').not_.in_(
        'status', ['closed_won', 'closed_lost', 'rejected']
    ).lt('updated_at', _iso_days_ago(days)).order(
        'updated_at').limit(limit).execute()
    rows = _rows(res, limit)
    return {'days_threshold': int(days), 'count': len(rows), 'leads': rows}


# ═══════════════════════════════════════════════════════════════
#  أدوات المندوب — بياناته هو وبس
# ═══════════════════════════════════════════════════════════════
#
# ⚠️ المسار الذكي كان محجوز للأدمن والمدير، والمندوب بياخد 403
# فالواجهة بترجّعه للمخ القديم بتاع الكلمات المفتاحية. والسبب
# الحقيقي إن أدوات القراية **كلها على مستوى الشركة**: أداء الفريق
# والإيرادات والحضور. مندوب مايشوفش دول.
#
# فبدل ما نفتح نفس الأدوات، المندوب بياخد نسخ **مقفولة على هويته**:
# الـ`employee_id` بيتحقن من التوكن هنا، **مش** من كلام الموديل —
# عشان «هات ليدز محمد» مايبقاش ثغرة.

def my_leads(_uid=None, status=None, limit=20, **_):
    """ليدز المندوب نفسه."""
    if not _uid:
        return {'error': 'مش عارف إنت مين'}
    limit = min(int(limit or 20), 40)
    q = db.table('leads').select(
        'id, name, phone, status, quality, updated_at, created_at'
    ).eq('assigned_to', _uid).eq('is_active', True)
    if status:
        q = q.eq('status', str(status))
    res = q.order('updated_at', desc=True).limit(limit).execute()
    rows = _rows(res, limit)
    return {'count': len(rows), 'leads': rows}


def my_stale_leads(_uid=None, days=7, limit=20, **_):
    """ليدز المندوب اللي ماتحركتش من كذا يوم."""
    if not _uid:
        return {'error': 'مش عارف إنت مين'}
    limit = min(int(limit or 20), 40)
    res = db.table('leads').select(
        'id, name, phone, status, updated_at'
    ).eq('assigned_to', _uid).eq('is_active', True).not_.in_(
        'status', ['closed_won', 'closed_lost', 'rejected']
    ).lt('updated_at', _iso_days_ago(days)).order('updated_at').limit(limit).execute()
    rows = _rows(res, limit)
    return {'days_threshold': int(days), 'count': len(rows), 'leads': rows}


def my_performance(_uid=None, days=30, **_):
    """أرقام المندوب نفسه في فترة: تواصل، أفعال، ليدز مفتوحة."""
    if not _uid:
        return {'error': 'مش عارف إنت مين'}
    since = _iso_days_ago(days)
    acts = db.table('actions_log').select('action, created_at').eq(
        'employee_id', _uid).gte('created_at', since).limit(3000).execute()
    rows = getattr(acts, 'data', None) or []
    contacts = sum(1 for a in rows if (a.get('action') or '') in CONTACT_ACTIONS)
    work = sum(1 for a in rows if (a.get('action') or '') not in ATTENDANCE_ACTIONS)
    openq = db.table('leads').select('id', count='exact').eq(
        'assigned_to', _uid).eq('is_active', True).not_.in_(
        'status', ['closed_won', 'closed_lost', 'rejected']).limit(1).execute()
    return {
        'days': int(days),
        'customer_contacts': contacts,
        'actions': work,
        'open_leads': getattr(openq, 'count', None),
    }


# ═══════════════════════════════════════════════════════════════
#  المخزون العقاري — اللي الشركة بتبيعه فعلاً
# ═══════════════════════════════════════════════════════════════
#
# ⚠️ صائب كان عنده تسع أدوات مافيهاش **ولا واحدة** بتوصل للعقارات.
# يعني «عندنا كام وحدة في مارينا تحت ٢ مليون؟» كان بيرد عليه «الرقم
# ده مش متاح ليا» — وهو سؤال المدير بيسأله كل يوم. والمفارقة إن بوت
# الواتساب يوسف بيقرا نفس الجداول دي ويرشّح منها للعميل.

def inventory_overview(**_):
    """المخزون كله في رقم: كام وحدة متاحة، بأنهي أنواع، وفي أنهي مناطق."""
    res = db.table('listings').select(
        'status, property_type, listing_type, price, location, district, city'
    ).limit(5000).execute()
    rows = getattr(res, 'data', None) or []
    by_status, by_type, by_deal, by_loc = {}, {}, {}, {}
    prices = []
    for r in rows:
        st = r.get('status') or 'unknown'
        by_status[st] = by_status.get(st, 0) + 1
        if st != 'available':
            continue
        by_type[r.get('property_type') or 'unknown'] = by_type.get(r.get('property_type') or 'unknown', 0) + 1
        by_deal[r.get('listing_type') or 'unknown'] = by_deal.get(r.get('listing_type') or 'unknown', 0) + 1
        loc = (r.get('district') or r.get('location') or r.get('city') or 'unknown')
        by_loc[_safe(loc)] = by_loc.get(_safe(loc), 0) + 1
        if r.get('price') is not None:
            prices.append(float(r['price']))

    off = db.table('offplan_projects').select(
        'status, total_units, sold_units').limit(2000).execute()
    orows = getattr(off, 'data', None) or []
    return {
        'listings_total': len(rows),
        'available': by_status.get('available', 0),
        'by_status': by_status,
        'available_by_type': by_type,
        'available_by_deal': by_deal,
        'available_by_location': dict(sorted(by_loc.items(), key=lambda kv: -kv[1])[:12]),
        'price_min': min(prices) if prices else None,
        'price_max': max(prices) if prices else None,
        'offplan_projects': len(orows),
        'offplan_units': sum(int(r.get('total_units') or 0) for r in orows),
        'offplan_sold': sum(int(r.get('sold_units') or 0) for r in orows),
    }


def search_inventory(query=None, location=None, property_type=None,
                     listing_type=None, max_price=None, min_bedrooms=None,
                     limit=15, **_):
    """بحث في الوحدات المتاحة بالمنطقة والنوع والسعر والغرف."""
    from core import or_ilike
    limit = min(int(limit or 15), 40)
    q = db.table('listings').select(
        'id, title, property_type, listing_type, price, currency, bedrooms, '
        'area_sqft, location, district, city, building_name, status, reference_number'
    ).eq('status', 'available')
    if query:
        q = q.or_(or_ilike(('title', 'location', 'district', 'building_name',
                            'reference_number'), str(query)))
    if location:
        q = q.or_(or_ilike(('location', 'district', 'city', 'building_name'),
                           str(location)))
    if property_type:
        q = q.eq('property_type', str(property_type))
    if listing_type:
        q = q.eq('listing_type', str(listing_type))
    if max_price:
        q = q.lte('price', float(max_price))
    if min_bedrooms:
        q = q.gte('bedrooms', int(min_bedrooms))
    res = q.order('price').limit(limit).execute()
    rows = _rows(res, limit)
    return {'count': len(rows), 'units': rows}


def offplan_projects(location=None, developer=None, max_price=None,
                     limit=15, **_):
    """مشاريع الأوف بلان: المطوّر، المنطقة، نطاق السعر، والتسليم."""
    from core import or_ilike
    limit = min(int(limit or 15), 30)
    q = db.table('offplan_projects').select(
        'id, name, developer, location, city, status, price_from, price_to, '
        'total_units, sold_units, handover_date')
    if location:
        q = q.or_(or_ilike(('location', 'city', 'name'), str(location)))
    if developer:
        q = q.ilike('developer', f'%{developer}%')
    if max_price:
        q = q.lte('price_from', float(max_price))
    res = q.order('created_at', desc=True).limit(limit).execute()
    rows = _rows(res, limit)
    return {'count': len(rows), 'projects': rows}


# ══════════════════════════════════════════════════════════════
#  إيه اللي يتحسب «شغل» فعلاً؟
# ══════════════════════════════════════════════════════════════
#
# ⚠️ `actions_in_period` كان بيعدّ **كل** صف في `actions_log`،
# وده بيشمل `check_in`/`check_out` — يعني تسجيل الحضور. مندوب
# بيبصم الصبح وبيمشي بالليل وماكلّمش حد بيطلع «٣٣ فعل».
#
# والنتيجة إن صائب اتسأل «الفريق عامل إيه؟» وقال **«شغال كويس،
# بس فيه شوية خمول»** — والحقيقة وقتها كانت ٦ مكالمات في الأسبوع
# للفريق كله، و٥٤٥ ليد من ٥٤٨ محدش لمسها، وصفر صفقة في ٣٠ يوم.
# رقم مضلّل أخطر من رقم ناقص: بيدّي طمأنينة مش في محلها.
ATTENDANCE_ACTIONS = ("check_in", "check_out")
# تواصل حقيقي مع عميل — مش مسك دفاتر
CONTACT_ACTIONS = ("call_made", "whatsapp_sent", "meeting_booked")


def team_performance(days=30, **_):
    """أداء كل مندوب: ليدز مسنودة، أفعال، صفقات."""
    emps = db.table('employees').select(
        'id, full_name, role, is_active, total_deals, total_calls, total_messages'
    ).eq('is_active', True).execute()
    people = _rows(emps, 40)
    since = _iso_days_ago(days)
    ids = [p['id'] for p in people if p.get('id')]
    # ⚠️ من غير `quiet()`: لو العدّ فشل، «صفر ليد مفتوح لكل مندوب»
    # بتتقرا كأن الفريق فاضي — والموديل ممكن يقترح توزيع أو يحكم
    # على حد إنه واقف. الفشل لازم يوصل كفشل.
    open_by = {}
    acts_by = {}
    contact_by = {}    # مكالمات/واتساب/معاينات
    attend_by = {}     # بصمات حضور
    virgin_by = {}     # ليدز عمرها ما اتكلّمت
    last_by = {}       # آخر فعل حقيقي
    if ids:
        # ⚠️ كان استعلام **منفصل لكل موظف** — ١٦ استعلام لـ١٦ موظف،
        # و٥٠ لفريق من ٥٠. نفس نمط N+1 اللي اتصلّح في
        # `/api/positions`، وبيكبر خطّيًا مع الفريق.
        #
        # استعلام واحد بيجيب مالك كل ليد مفتوح، والعدّ بيتعمل هنا.
        # `.in_(ids)` بيحصر الناتج على الفريق النشط بس، فمابنسحبش
        # ليدز موظفين مؤرشفين على الفاضي.
        #
        # السقف ٢٠٠٠٠: أعلى من كل الليدز المفتوحة الحالية بكتير،
        # وبيمنع سحب غير محدود لو الجدول كبر فجأة.
        owners = db.table('leads').select('assigned_to').in_(
            'assigned_to', ids).not_.in_(
            'status', ['closed_won', 'closed_lost', 'rejected']
        ).limit(20000).execute()
        for row in (getattr(owners, 'data', None) or []):
            eid = row.get('assigned_to')
            if eid:
                open_by[eid] = open_by.get(eid, 0) + 1

        acts = db.table('actions_log').select(
            'employee_id, action, created_at').gte(
            'created_at', since).limit(5000).execute()
        for a in (getattr(acts, 'data', None) or []):
            eid = a.get('employee_id')
            if not eid:
                continue
            kind = a.get('action') or ''
            if kind in ATTENDANCE_ACTIONS:
                # بصمة حضور مش شغل — بتتعدّ لوحدها
                attend_by[eid] = attend_by.get(eid, 0) + 1
                continue
            acts_by[eid] = acts_by.get(eid, 0) + 1
            if kind in CONTACT_ACTIONS:
                contact_by[eid] = contact_by.get(eid, 0) + 1
            when = a.get('created_at')
            if when and str(when) > str(last_by.get(eid, '')):
                last_by[eid] = when

        # ⚠️ أهم رقم في الأداة دي: ليدز في إيد مندوب **عمرها ما
        # اتكلّم فيها ولا مرة**. من غيره «٥٠ ليد مفتوح» بتتقرا
        # كأنها شغل ماشي، وهي ممكن تكون ٥٠ اسم مركون.
        virgin = db.table('leads').select('assigned_to').in_(
            'assigned_to', ids).eq('contact_count', 0).eq(
            'is_active', True).limit(20000).execute()
        for row in (getattr(virgin, 'data', None) or []):
            eid = row.get('assigned_to')
            if eid:
                virgin_by[eid] = virgin_by.get(eid, 0) + 1
    now = datetime.utcnow()
    for p in people:
        pid = p.get('id')
        p['open_leads'] = open_by.get(pid, 0)
        p['actions_in_period'] = acts_by.get(pid, 0)
        p['customer_contacts_in_period'] = contact_by.get(pid, 0)
        p['attendance_punches'] = attend_by.get(pid, 0)
        p['leads_never_contacted'] = virgin_by.get(pid, 0)
        last = last_by.get(pid)
        p['last_work_action'] = _safe(last) if last else None
        try:
            p['days_silent'] = (now - datetime.fromisoformat(
                str(last).replace('Z', '+00:00')).replace(tzinfo=None)).days if last else None
        except (TypeError, ValueError, OverflowError):
            logger.debug('team_performance: invalid last action timestamp')
            p['days_silent'] = None
    team_contacts = sum(contact_by.values())
    return {
        'period_days': int(days),
        'team': people,
        # ملخّص جاهز عشان الموديل مايحسبش بنفسه ويغلط
        'totals': {
            'customer_contacts': team_contacts,
            'leads_never_contacted': sum(virgin_by.values()),
            'agents_with_zero_contact': sum(
                1 for p in people
                if p.get('role') == 'sales_agent'
                and not p.get('customer_contacts_in_period')),
        },
        'note': ('actions_in_period مابيشملش بصمات الحضور. '
                 'customer_contacts_in_period = مكالمات + واتساب + معاينات، '
                 'وده الرقم اللي يتحكم بيه على الشغل — مش actions_in_period.'),
    }


def attendance_today(**_):
    """مين سجّل حضور النهاردة ومين لأ."""
    today = datetime.utcnow().date().isoformat()
    res = db.table('attendance').select(
        'employee_id, check_in, check_out, hours_worked, employees(full_name)'
    ).eq('date', today).execute()
    rows = getattr(res, 'data', None) or []
    present = [{
        'name': _safe((r.get('employees') or {}).get('full_name')),
        'check_in': _safe(r.get('check_in')),
        'check_out': _safe(r.get('check_out')),
        'still_in': not r.get('check_out'),
    } for r in rows]
    return {'date': today, 'present_count': len(present), 'present': present}


def unanswered_customers(**_):
    """عملاء بعتوا رسالة ومحدش ردّ عليهم."""
    try:
        import lead_watchdog
        rows = lead_watchdog.find_unanswered_customers(db) or []
    except Exception as e:
        logger.warning('unanswered_customers: %s', e)
        return {'error': 'مش قادر أقرا دلوقتي', 'count': 0, 'customers': []}
    clean = [{k: _safe(v) for k, v in r.items()} for r in rows[:25]]
    return {'count': len(clean), 'customers': clean}


def revenue_summary(days=30, **_):
    """ملخص العمليات والعمولات في فترة."""
    since = _iso_days_ago(days)
    res = db.table('transactions').select(
        'commission_amount, collected_amount, payment_status, created_at'
    ).gte('created_at', since).limit(500).execute()
    rows = getattr(res, 'data', None) or []
    total = sum(float(r.get('commission_amount') or 0) for r in rows)
    collected = sum(float(r.get('collected_amount') or 0) for r in rows)
    return {
        'period_days': int(days),
        'deals': len(rows),
        'commission_total': round(total, 2),
        'collected_total': round(collected, 2),
        'outstanding': round(total - collected, 2),
    }


def system_health(**_):
    """حالة النظام العامة."""
    import agent_brain
    return agent_brain.system_status(db)


# ═══════════════════════════════════════════════════════════════
#  أدوات الكتابة — **اقتراح بس**
# ═══════════════════════════════════════════════════════════════
#
#  ⚠️ الدوال دي **مابتنفّذش حاجة**. بترجّع وصف للفعل، والواجهة
#  بتعرضه كزرار تأكيد، والتنفيذ الحقيقي في
#  `modules/agent_chat.agent_act` — اللي عليه `@check_role` و
#  `@audit_log` و`@rate_limit`.
#
#  كتابة أداة كتابة بتنفّذ على طول = إعطاء الموديل قدرة يغيّر
#  بيانات من كلمة ممكن يكون فهمها غلط. مايحصلش.

# ══════════════════════════════════════════════════════════════
#  مادة خطة التسويق
# ══════════════════════════════════════════════════════════════
#
# الأداة دي **مابتكتبش الخطة** — بتجمع الأرقام اللي الخطة
# تتبني عليها. الفرق مهم: موديل بيكتب خطة من غير أرقام بيطلّع
# كلام عام («ركّزوا على السوشيال ميديا») ينفع لأي شركة، يعني
# مينفعش لحد.
#
# الأرقام هنا من الشركة نفسها: الحملات وصرفها ونتيجتها، مصادر
# الليدز وأنهي مصدر بيتحوّل فعلاً، وطاقة الفريق الحقيقية. الخطة
# اللي مش قادرة تقول «حملة كذا كلّفتك كذا وجابت كذا» مش خطة.
def marketing_inputs(days=30, **_):
    """أرقام الشركة اللي أي خطة تسويق لازم تتبنى عليها."""
    since = _iso_days_ago(days)
    out = {'period_days': int(days)}

    # ── ١) مصادر الليدز وتحوّلها ──
    ENGAGED = ('contacted', 'interested', 'meeting_set',
               'negotiation', 'closed_won')
    try:
        rows = db.table('leads').select(
            'source, utm_campaign, status, created_at').eq(
            'is_active', True).gte('created_at', since).limit(20000).execute()
        by_src = {}
        for r in (getattr(rows, 'data', None) or []):
            key = _safe(r.get('utm_campaign') or r.get('source')) or 'غير معروف'
            d = by_src.setdefault(key, {'leads': 0, 'engaged': 0, 'won': 0})
            d['leads'] += 1
            if r.get('status') in ENGAGED:
                d['engaged'] += 1
            if r.get('status') == 'closed_won':
                d['won'] += 1
        srcs = []
        for k, v in by_src.items():
            v['source'] = k
            v['engagement_rate'] = (round(v['engaged'] / v['leads'], 3)
                                    if v['leads'] else 0)
            srcs.append(v)
        srcs.sort(key=lambda x: -x['leads'])
        out['lead_sources'] = srcs[:15]
    except Exception as e:
        logger.warning('marketing_inputs: lead_sources failed (%s)', type(e).__name__)
        out['lead_sources_error'] = 'تعذر حساب مصادر الليدز للفترة المطلوبة'

    # ── ٢) الإعلانات: صرف مقابل نتيجة ──
    #
    # ⚠️ بيفشل **بصوت**. خطة تسويق مبنية على «مفيش بيانات إعلانات»
    # وهي موجودة أسوأ من خطة بتقول إن الرقم ماوصلش.
    try:
        import meta_ads
        summ = meta_ads.account_summary(days=int(days))
        if summ.get('ok'):
            out['ads'] = summ.get('summary')
        else:
            logger.warning('marketing_inputs: ads report unavailable')
            out['ads_error'] = 'تقرير الإعلانات غير متاح'
    except Exception as e:
        logger.warning('marketing_inputs: ads failed (%s)', type(e).__name__)
        out['ads_error'] = 'تعذّر تحميل تقرير الإعلانات'

    # ── ٣) الطاقة الحقيقية للفريق ──
    #
    # خطة بتوعد بـ٥٠٠ ليد في الشهر لفريق بيعمل ٦ مكالمات في
    # الأسبوع مش خطة، دي أمنية. الطاقة بتحدّد سقف أي اقتراح.
    try:
        tp = team_performance(days=days)
        out['capacity'] = {
            'sales_agents': sum(1 for p in tp['team']
                                if p.get('role') == 'sales_agent'),
            'customer_contacts_in_period': tp['totals']['customer_contacts'],
            'agents_with_zero_contact': tp['totals']['agents_with_zero_contact'],
            'leads_never_contacted': tp['totals']['leads_never_contacted'],
        }
    except Exception as e:
        logger.warning('marketing_inputs: capacity failed (%s)', type(e).__name__)
        out['capacity_error'] = 'تعذّر حساب طاقة الفريق'

    # ── ٤) الإيراد ──
    try:
        out['revenue'] = revenue_summary(days=days)
    except Exception as e:
        logger.warning('marketing_inputs: revenue failed (%s)', type(e).__name__)
        out['revenue_error'] = 'تعذّر تحميل تقرير الإيرادات'

    out['how_to_use'] = (
        'الخطة تتبني على الأرقام دي بالاسم والرقم. أي اقتراح لازم '
        'يعدّي على سقف capacity — ولو الفريق تواصله شبه صفر، أول '
        'بند في الخطة هو ده مش جلب ليدز جديدة.')
    return out


def _proposal(key, title, detail, impact):
    return {
        '__needs_confirmation__': True,
        'key': key, 'title': title, 'detail': detail, 'impact': impact,
    }


def propose_distribute_leads(**_):
    """يقترح توزيع الليدز غير الموزّعة على المندوبين."""
    ov = leads_overview()
    agents = db.table('employees').select('id', count='exact').eq(
        'role', 'sales_agent').eq('is_active', True).limit(0).execute()
    n_agents = getattr(agents, 'count', 0) or 0
    # ⚠️ تقرير المراجعة (٥ أكتوبر): الكارت كان بيقول «فيه ٩٥٣٨ ليد» فاتفهم إن الضغطة
    # بتوزّعهم كلهم. التنفيذ أصلاً دفعة محدودة (٥٠ لكل مندوب) — بقينا نقول الرقم
    # الحقيقي، وبقى فيه تراجع.
    unassigned = ov.get('unassigned', 0) or 0
    batch = min(unassigned, 50 * n_agents)
    return _proposal(
        'distribute_batch', 'توزيع دفعة ليدز',
        f"هيتوزّع {batch} ليد بس في الدفعة دي (٥٠ لكل مندوب × {n_agents} مندوب) "
        f"من أصل {unassigned} ملهمش صاحب.",
        'بيتحفظ مين اتوزّعله إيه — وتقدر تتراجع عن الدفعة كلها خلال ٢٤ ساعة («تراجع عن التوزيع»).')


def propose_undo_distribution(**_):
    """يقترح التراجع عن آخر دفعة توزيع (خلال ٢٤ ساعة)."""
    from core import get_setting
    last = get_setting('agent_last_distribution') or {}
    items = last.get('items') or []
    if not items:
        return {'error': 'مفيش دفعة توزيع متسجّلة أتراجع عنها'}
    return _proposal(
        'undo_distribution', 'التراجع عن آخر توزيع',
        f"هيرجّع {len(items)} ليد اتوزّعوا {str(last.get('at', ''))[:16].replace('T', ' ')} للبول (من غير صاحب).",
        'الليدز اللي المندوب غيّر صاحبها بعد التوزيع مابتتلمسش.')


def propose_train_model(**_):
    """يقترح إعادة تدريب موديل تقييم العملاء."""
    ENGAGED = ('contacted', 'interested', 'meeting_set',
               'negotiation', 'closed_won')
    NOT_ENGAGED = ('rejected', 'no_answer', 'closed_lost')
    pos = neg = 0
    try:
        rows = db.table('leads').select('status').in_(
            'status', list(ENGAGED) + list(NOT_ENGAGED)
        ).limit(20000).execute()
        for r in (getattr(rows, 'data', None) or []):
            if r.get('status') in ENGAGED:
                pos += 1
            else:
                neg += 1
    except Exception as e:
        logger.warning('propose_train_model: العدّ فشل: %s', e)
        return _proposal(
            'train_model', 'تدريب موديل التقييم',
            'ماقدرتش أعدّ بيانات التدريب — الرقم هيبان بعد التدريب.',
            'بيستبدل أوزان الموديل الحالي.')

    # ⚠️ العدد بيتقال **قبل** التدريب. موديل بيتدرّب على ٢٠ صف
    # بيدي رقم كبير ومعناه لا حاجة، والمستخدم بيصدّقه. اللي
    # موافق لازم يعرف حجم البيانات قبل ما يوافق.
    return _proposal(
        'train_model', 'تدريب موديل التقييم',
        f'هيتدرّب على {pos + neg} ليد ({pos} متفاعل و{neg} لأ). '
        f'الأرقام اللي هتظهر بتتقاس على ربع محجوز الموديل عمره ما شافه.',
        'بيستبدل أوزان الموديل الحالي — التقييمات الجديدة هتتغيّر.')


def propose_reclaim_stale(**_):
    """يقترح سحب الليدز الخاملة ورجوعها للبول."""
    st = stale_leads(days=7, limit=1)
    return _proposal(
        'reclaim_leads', 'سحب الليدز الخاملة',
        'الليدز اللي مامحدش لمسها هترجع للبول المشترك.',
        'المندوبين هيخسروا ليدز مسنودة ليهم دلوقتي.')


def propose_notify_unanswered(**_):
    """يقترح تنبيه المندوبين اللي عندهم عملاء مستنيين رد."""
    u = unanswered_customers()
    return _proposal(
        'notify_unanswered', 'تنبيه المندوبين',
        f"فيه {u.get('count', 0)} عميل مستني رد.",
        'إشعار للمندوبين المعنيين — مش بيغيّر بيانات.')


def propose_pause_watchdog(**_):
    """يقترح إيقاف السحب التلقائي لباقي اليوم."""
    return _proposal(
        'pause_watchdog', 'إيقاف السحب التلقائي',
        'مفيش سحب تلقائي لباقي النهاردة. بيرجع لوحده بكرة.',
        'التنبيهات بتفضل شغّالة عادي.')


# ═══════════════════════════════════════════════════════════════
#  السجلّ
# ═══════════════════════════════════════════════════════════════

READ_TOOLS = {
    'leads_overview': leads_overview,
    'search_leads': search_leads,
    'stale_leads': stale_leads,
    'team_performance': team_performance,
    'marketing_inputs': marketing_inputs,
    'attendance_today': attendance_today,
    'unanswered_customers': unanswered_customers,
    'revenue_summary': revenue_summary,
    'system_health': system_health,
    'inventory_overview': inventory_overview,
    'search_inventory': search_inventory,
    'offplan_projects': offplan_projects,
    'my_leads': my_leads,
    'my_stale_leads': my_stale_leads,
    'my_performance': my_performance,
}

WRITE_TOOLS = {
    'propose_distribute_leads': propose_distribute_leads,
    'propose_train_model': propose_train_model,
    'propose_reclaim_stale': propose_reclaim_stale,
    'propose_notify_unanswered': propose_notify_unanswered,
    'propose_pause_watchdog': propose_pause_watchdog,
    'propose_undo_distribution': propose_undo_distribution,
}

ALL_TOOLS = {**READ_TOOLS, **WRITE_TOOLS}

# الأدوار اللي مسموح لها تشوف أدوات الكتابة أصلاً
_WRITE_ROLES = ('admin', 'manager', 'owner')


def _fn(name, desc, props=None, required=None):
    return {'type': 'function', 'function': {
        'name': name, 'description': desc,
        'parameters': {'type': 'object',
                       'properties': props or {},
                       'required': required or []},
    }}


_SCHEMAS = [
    _fn('leads_overview',
        'أرقام الليدز الحالية: الإجمالي، غير الموزّع، والتوزيع حسب الحالة. '
        'استخدمها لأي سؤال عن أعداد الليدز.'),
    _fn('search_leads',
        'بحث في الليدز بالاسم أو الموبايل أو الإيميل، مع فلتر حالة اختياري.',
        {'query': {'type': 'string', 'description': 'نص البحث'},
         'status': {'type': 'string', 'description': 'حالة الليد (اختياري)'},
         'limit': {'type': 'integer', 'description': 'أقصى عدد (افتراضي 15)'}}),
    _fn('stale_leads',
        'ليدز مسنودة لموظف وماتحركتش من كذا يوم — للسؤال عن الإهمال أو الخمول.',
        {'days': {'type': 'integer', 'description': 'عدد الأيام (افتراضي 7)'},
         'limit': {'type': 'integer'}}),
    _fn('team_performance',
        'أداء كل مندوب. للسؤال عن مين شغّال ومين واقف. '
        '⚠️ الحكم يتبني على customer_contacts_in_period (مكالمات + واتساب + '
        'معاينات) و leads_never_contacted — مش على actions_in_period، لأن '
        'تغيير حالة أو كتابة ملاحظة مش تواصل مع عميل. و attendance_punches '
        'حضور وانصراف، مالوش دعوة بالشغل خالص.',
        {'days': {'type': 'integer', 'description': 'فترة الحساب (افتراضي 30)'}}),
    _fn('marketing_inputs',
        'أرقام الشركة اللي أي خطة تسويق تتبني عليها: مصادر الليدز وتحوّل كل '
        'مصدر، صرف الإعلانات ونتيجتها، طاقة الفريق الحقيقية، والإيراد. '
        'استخدمها **قبل** ما تكتب أي خطة أو اقتراح تسويقي — من غيرها الخطة '
        'بتطلع كلام عام ينفع لأي شركة يعني مينفعش لحد. وأي اقتراح لازم '
        'يعدّي على سقف capacity.',
        {'days': {'type': 'integer', 'description': 'فترة الحساب (افتراضي 30)'}}),
    _fn('attendance_today', 'مين سجّل حضور النهاردة ومين لسه بره.'),
    _fn('unanswered_customers', 'عملاء بعتوا رسالة ومحدش ردّ عليهم.'),
    _fn('revenue_summary',
        'ملخص العمليات والعمولات: المحصّل والمستحق.',
        {'days': {'type': 'integer', 'description': 'فترة الحساب (افتراضي 30)'}}),
    _fn('system_health', 'حالة النظام العامة بالأرقام.'),
    _fn('inventory_overview',
        'المخزون العقاري كله في رقم: كام وحدة متاحة، بأنهي أنواع (شقة/فيلا…)، '
        'بيع ولا إيجار، في أنهي مناطق، ونطاق الأسعار — ومعاها مشاريع الأوف بلان. '
        'استخدمها لأي سؤال عن «عندنا إيه» أو «المخزون».'),
    _fn('search_inventory',
        'بحث في الوحدات المتاحة للبيع أو الإيجار بالمنطقة والنوع والسعر وعدد '
        'الغرف. استخدمها لما السؤال يبقى عن وحدات بمواصفات معيّنة.',
        {'query': {'type': 'string', 'description': 'نص حر (اسم البرج، رقم مرجعي…)'},
         'location': {'type': 'string', 'description': 'المنطقة أو المدينة'},
         'property_type': {'type': 'string', 'description': 'apartment / villa / townhouse / office / land'},
         'listing_type': {'type': 'string', 'description': 'sale أو rent'},
         'max_price': {'type': 'number', 'description': 'أقصى سعر بالدرهم'},
         'min_bedrooms': {'type': 'integer', 'description': 'أقل عدد غرف'},
         'limit': {'type': 'integer'}}),
    _fn('offplan_projects',
        'مشاريع الأوف بلان: المطوّر والمنطقة ونطاق السعر وتاريخ التسليم '
        'والمباع من الوحدات.',
        {'location': {'type': 'string'},
         'developer': {'type': 'string'},
         'max_price': {'type': 'number', 'description': 'أقصى سعر بداية'},
         'limit': {'type': 'integer'}}),
    # ── أدوات المندوب (مقفولة على هويته) ──
    _fn('my_leads',
        'ليدز المندوب اللي بيسأل نفسه. للسؤال «عندي كام ليد» أو «وريني ليدزي».',
        {'status': {'type': 'string', 'description': 'حالة الليد (اختياري)'},
         'limit': {'type': 'integer'}}),
    _fn('my_stale_leads',
        'ليدز المندوب اللي ماتحركتش من كذا يوم — «مين المهمل عندي».',
        {'days': {'type': 'integer', 'description': 'عدد الأيام (افتراضي 7)'},
         'limit': {'type': 'integer'}}),
    _fn('my_performance',
        'أرقام المندوب نفسه في فترة: تواصل مع عملاء، أفعال، ليدز مفتوحة.',
        {'days': {'type': 'integer', 'description': 'الفترة (افتراضي 30)'}}),
    # ── الكتابة (اقتراح بس) ──
    _fn('propose_distribute_leads',
        'يجهّز اقتراح توزيع الليدز غير الموزّعة على المندوبين. '
        '⚠️ مابينفّذش — بيرجّع اقتراح المستخدم لازم يوافق عليه.'),
    _fn('propose_undo_distribution',
        'يتراجع عن آخر دفعة توزيع ليدز (خلال ٢٤ ساعة) — لـ«تراجع عن التوزيع» أو «الغي التوزيع». '
        '⚠️ مابينفّذش — اقتراح بيحتاج موافقة.'),
    _fn('propose_train_model',
        'يقترح إعادة تدريب موديل تقييم العملاء على بيانات الليدز الحالية. '
        'للسؤال «درّب الموديل» أو «حدّث التقييم».'),
    _fn('propose_reclaim_stale',
        'يجهّز اقتراح سحب الليدز الخاملة ورجوعها للبول. ⚠️ مابينفّذش.'),
    _fn('propose_notify_unanswered',
        'يجهّز اقتراح تنبيه المندوبين اللي عندهم عملاء مستنيين. ⚠️ مابينفّذش.'),
    _fn('propose_pause_watchdog',
        'يجهّز اقتراح إيقاف السحب التلقائي لباقي اليوم. ⚠️ مابينفّذش.'),
]

_WRITE_NAMES = set(WRITE_TOOLS)

# أدوات مقفولة على هوية اللي بيسأل — الـid بيتحقن من التوكن مش من الموديل
_SELF_NAMES = {'my_leads', 'my_stale_leads', 'my_performance'}

# المخزون مشترك: كل الأدوار بتشوفه
_INVENTORY_NAMES = {'inventory_overview', 'search_inventory', 'offplan_projects'}

# اللي المندوب مسموح له بيه: بياناته هو + المخزون
_AGENT_NAMES = _SELF_NAMES | _INVENTORY_NAMES


def schemas_for(role):
    """تعريفات الأدوات المتاحة لدور معيّن."""
    if role in _WRITE_ROLES:
        # الإدارة عندها نسخ أشمل من أدوات «بتاعتي»، فمابتشوفهاش
        return [x for x in _SCHEMAS if x['function']['name'] not in _SELF_NAMES]
    # المندوب: بياناته هو والمخزون وبس
    return [x for x in _SCHEMAS if x['function']['name'] in _AGENT_NAMES]


def run(name, args, role, user_id=None):
    """
    ينفّذ أداة ويرجّع نتيجتها كنص JSON للموديل.

    بيرجّع رسالة خطأ **كنتيجة** مش استثناء: الموديل لازم يعرف إن
    الأداة فشلت عشان يقول للمستخدم، مش إن الطلب كله يقع.
    """
    if name in _WRITE_NAMES and role not in _WRITE_ROLES:
        return json.dumps({'error': 'الأداة دي مش من صلاحيتك'},
                          ensure_ascii=False)
    if role not in _WRITE_ROLES and name not in _AGENT_NAMES:
        # المندوب بيشوف سكيمات محدودة، بس الموديل ممكن يهلوس اسم أداة
        # مش في قايمته — أو المستخدم يحاول يقنعه بيها. الحارس هنا،
        # مش في السكيمات.
        return json.dumps({'error': 'الأداة دي مش من صلاحيتك'},
                          ensure_ascii=False)
    fn = ALL_TOOLS.get(name)
    if not fn:
        return json.dumps({'error': f'أداة مش معروفة: {name}'},
                          ensure_ascii=False)
    try:
        kwargs = dict(args or {})
        if name in _SELF_NAMES:
            # ⚠️ الهوية من التوكن، وبتغلب أي قيمة الموديل بعتها.
            kwargs['_uid'] = user_id
        return json.dumps(fn(**kwargs), ensure_ascii=False, default=str)
    except Exception as e:
        # ⚠️ نص الخطأ الخام **مابيرجعش للموديل**.
        #
        # اللي بيترجع من هنا بيدخل سياق المحادثة، والموديل بيصيغ
        # منه رد بيتعرض للمستخدم. أخطاء PostgREST بتحتوي على أسماء
        # الجداول والأعمدة ونص الاستعلام — وأحيانًا بيانات الصف
        # اللي وقع. يعني كنا بنحوّل عطل داخلي لتسريب بنية القاعدة
        # لأي حد بيكلّم صائب، ومن غير ما نقصد.
        #
        # التفصيل بيروح للّوج (اللي بيتقرا من الأدمن)، والموديل
        # بياخد إن الأداة فشلت وبس — وده كل اللي محتاجه عشان يقول
        # للمستخدم إنه مش قادر يجيب الرقم دلوقتي.
        logger.warning('أداة %s فشلت: %s', name, e, exc_info=True)
        return json.dumps({'error': 'الأداة فشلت — الرقم ده مش متاح دلوقتي'},
                          ensure_ascii=False)
