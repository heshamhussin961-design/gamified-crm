"""
التقارير: الأقسام، التقرير الشامل، والأداء الأسبوعي

اتنقل من `app.py` ضمن تقسيم الملف (شوف `docs/SPLITTING_APP.md`).
المسارات **زي ما هي بالحرف** — الـBlueprint مسجّل من غير `url_prefix`،
فأي نداء في الواجهة أو تكامل خارجي مابيتأثرش.
"""
import hmac
import os
from datetime import datetime, timedelta

from flask import (
    Blueprint,  # noqa: F401
    has_request_context,
    request,
)

from core import (
    check_role,
    db,
    error_response,
    logger,
    quiet,
    send_push_to_employee,
    success_response,
)

bp = Blueprint('reports', __name__)

# ⚠️ القيم في القاعدة إنجليزية (`closed_won`, `facebook_lead_ad`,
# `due`) — وده صح للتخزين، غلط في تقرير بيتبعت لمحاسب أو مدير.
# التقرير كان بيطلعها زي ما هي فاللي بيقراه بيترجم في دماغه أو
# بيتجاهل العمود. الترجمة هنا مكانها الصح: وقت بناء التقرير.
_RPT_STATUS = {
    'new': 'جديد', 'contacted': 'تم التواصل', 'interested': 'مهتم',
    'meeting_set': 'ميتنج محدد', 'negotiation': 'تفاوض', 'closed_won': 'فاز',
    'closed_lost': 'خسارة', 'no_answer': 'لم يرد', 'not_interested': 'غير مهتم',
    'rejected': 'مرفوض', 'junk': 'غير صالح', 'qualified': 'مؤهل',
    'callback': 'معاودة اتصال', 'follow_up': 'متابعة',
    'pending': 'معلّق', 'approved': 'معتمد', 'completed': 'مكتمل',
    'cancelled': 'ملغي', 'paid': 'مدفوع', 'due': 'مستحق',
    'collected': 'محصّل', 'partial': 'جزئي', 'overdue': 'متأخر',
    'present': 'حاضر', 'late': 'متأخر', 'absent': 'غائب',
    'available': 'متاح', 'reserved': 'محجوز', 'sold': 'مباع',
    'rented': 'مؤجّر', 'off_market': 'خارج السوق',
    'upcoming': 'قادم', 'active': 'نشط',
}


_RPT_SOURCE = {
    'facebook_lead_ad': 'إعلان فيسبوك', 'whatsapp_bot': 'بوت واتساب',
    'whatsapp': 'واتساب', 'website': 'الموقع', 'manual': 'يدوي',
    'import': 'استيراد', 'referral': 'ترشيح', 'walk_in': 'زيارة مباشرة',
    'instagram': 'إنستجرام', 'google': 'جوجل', 'propertyfinder': 'بروبرتي فايندر',
}


_RPT_QUALITY = {'hot': 'ساخن', 'warm': 'دافئ', 'cold': 'بارد', 'unknown': 'غير محدد'}


_RPT_MISC = {
    'sale': 'بيع', 'rent': 'إيجار', 'cash': 'كاش', 'bank': 'تحويل بنكي',
    'cheque': 'شيك', 'card': 'بطاقة', 'transport': 'مواصلات',
    'company': 'شركة', 'individual': 'فرد', 'other': 'أخرى',
    'rent_exp': 'إيجار', 'ads': 'إعلانات', 'salary': 'رواتب',
    'utilities': 'مرافق', 'marketing': 'تسويق', 'office': 'مكتب',
    'admin': 'أدمن', 'owner': 'مالك', 'manager': 'مدير',
    'sales_agent': 'مندوب مبيعات', 'telesales': 'تيلي سيلز', 'accountant': 'محاسب',
}


_REPORT_SECTIONS = {
    'leads':        'الليدز',
    'transactions': 'العمليات والعمولات',
    'expenses':     'المصروفات',
    'revenues':     'الإيرادات',
    'listings':     'العقارات',
    'offplan':      'مشاريع على الخريطة',
    'developers':   'المطورين',
    'owners':       'الملّاك',
    'employees':    'الموظفين والأداء',
    'attendance':   'الحضور',
    'bot':          'محادثات البوت',
}

def _ar(v, table=None):
    """يترجم قيمة للعربي لو ليها ترجمة، وإلا يرجّعها زي ما هي."""
    if v in (None, ''):
        return '—'
    k = str(v)
    for t in ([table] if table else [_RPT_STATUS, _RPT_SOURCE, _RPT_QUALITY, _RPT_MISC]):
        if t and k in t:
            if has_request_context() and request.accept_languages.best_match(['ar', 'en']) == 'en':
                return {'rent_exp': 'Rent', 'bank': 'Bank transfer', 'facebook_lead_ad': 'Facebook lead ad',
                        'sales_agent': 'Sales agent', 'propertyfinder': 'Property Finder'}.get(k, k.replace('_', ' ').capitalize())
            return t[k]
    return k


def _money(v):
    """رقم بفواصل — تقرير مالي فيه 503250 بدل 503,250 صعب يتقرا."""
    try:
        n = float(v or 0)
    except (TypeError, ValueError):
        return v or '—'
    return f'{n:,.0f}' if n == int(n) else f'{n:,.2f}'


def _breakdown(rows, key_fn, val_fn=None, top=12):
    """توزيع مرتّب تنازليًا — ده اللي بيحوّل كشف صفوف لتقرير."""
    agg = {}
    for r in rows:
        k = key_fn(r) or '—'
        agg[k] = agg.get(k, 0) + (val_fn(r) if val_fn else 1)
    out = sorted(agg.items(), key=lambda x: x[1], reverse=True)[:top]
    return [[k, _money(v) if val_fn else v] for k, v in out]


@bp.route('/api/reports/sections', methods=['GET'])
@check_role(['admin', 'manager'])
def report_sections():
    """قايمة التقارير المتاحة — الواجهة بتبني القايمة منها."""
    return success_response({'sections': [
        {'key': k, 'label': v} for k, v in _REPORT_SECTIONS.items()
    ]})


@bp.route('/api/reports/section/<name>', methods=['GET'])
@check_role(['admin', 'manager'])
def report_section(name):
    """بيانات تقرير قسم واحد — رؤوس أعمدة + صفوف جاهزة للتصدير.

    الرد موحّد لكل الأقسام (headers + rows + summary)، عشان الواجهة
    تصدّر أي قسم بنفس الكود من غير حالة خاصة لكل واحد — وأي قسم
    جديد يبقى إضافة هنا بس.
    """
    if name not in _REPORT_SECTIONS:
        return error_response('تقرير مش معروف', 404)
    try:
        days = min(max(int(request.args.get('days', 90)), 1), 3650)
        english = request.accept_languages.best_match(['ar', 'en']) == 'en'
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        LIM = 5000

        # ⚠️ **PostgREST بيقصّ عند حد أقصى ومابيقولش.** الليدز ٢٠ ألف صف
        # والتقرير كان بيطلع ٥٠٠٠ — يعني نص البيانات ناقصة والملف
        # شكله سليم، وده أسوأ من تقرير بيفشل: المحاسب بيبني قرار على
        # أرقام ناقصة وهو فاكرها كاملة. الدالة دي بتجيب على دفعات
        # لحد ما الدفعة ترجع أقل من المطلوب (يعني خلصت).
        def fetch_all(build_query, page=1000, cap=60000):
            out = []
            start = 0
            while start < cap:
                chunk = build_query().range(start, start + page - 1).execute().data or []
                out.extend(chunk)
                if len(chunk) < page:
                    break
                start += page
            return out

        def fmt_d(v):
            return (str(v) if v else '')[:10]

        def num(v):
            try:
                return float(v) if v not in (None, '') else 0
            except (TypeError, ValueError):
                # صفر هنا **قيمة افتراضية مقصودة** مش عطل مكتوم: العمود
                # جاي من تصدير Excel وممكن يكون فيه نص زي «-» أو «غير
                # محدد»، والتقرير المفروض يكمل مش يقع. بس بنسجّله عشان
                # لو عمود كامل طلع أصفار نعرف إن ده تحويل فاشل مش بيانات.
                logger.debug('قيمة رقمية مش مقروءة في التقرير: %r — اتحسبت صفر', v)
                return 0

        def emp_map():
            return {e['id']: e.get('full_name') for e in
                    (db.table('employees').select('id, full_name').execute().data or [])}

        headers, rows, summary = [], [], []
        groups = []   # تجميعات التقرير (توزيعات) — بتتعرض تحت الجدول

        if name == 'leads':
            data = fetch_all(lambda: db.table('leads').select(
                'name, phone, email, status, source, quality, lead_score, budget, '
                'property_type, preferred_location, assigned_to, contact_count, created_at'
            ).eq('is_active', True).gte('created_at', cutoff).order('created_at', desc=True))
            emp = emp_map()
            headers = ['#', 'الاسم', 'الموبايل', 'الإيميل', 'الحالة', 'المصدر', 'الجودة',
                       'التقييم', 'الميزانية', 'نوع العقار', 'المنطقة', 'الموظف',
                       'مرات التواصل', 'التاريخ']
            for i, r in enumerate(data, 1):
                rows.append([i, r.get('name') or '—', r.get('phone') or '—', r.get('email') or '—',
                             _ar(r.get('status'), _RPT_STATUS), _ar(r.get('source'), _RPT_SOURCE),
                             _ar(r.get('quality'), _RPT_QUALITY),
                             r.get('lead_score') or 0, r.get('budget') or '—',
                             r.get('property_type') or '—', r.get('preferred_location') or '—',
                             emp.get(r.get('assigned_to')) or ('Unassigned' if english else 'غير مسند'),
                             r.get('contact_count') or 0, fmt_d(r.get('created_at'))])
            won = sum(1 for r in data if r.get('status') == 'closed_won')
            untouched = sum(1 for r in data if not (r.get('contact_count') or 0))
            unassigned = sum(1 for r in data if not r.get('assigned_to'))
            summary = [f'الإجمالي: {len(data)}',
                       f'فاز: {won}',
                       f'معدل التحويل: {round(won / len(data) * 100, 1) if data else 0}%',
                       f'لم يتواصل معهم أحد: {untouched}',
                       f'غير مسندة: {unassigned}']
            groups = [
                {'title': 'حسب الحالة', 'headers': ['الحالة', 'عدد'],
                 'rows': _breakdown(data, lambda r: _ar(r.get('status'), _RPT_STATUS))},
                {'title': 'حسب المصدر', 'headers': ['المصدر', 'عدد'],
                 'rows': _breakdown(data, lambda r: _ar(r.get('source'), _RPT_SOURCE))},
                {'title': 'حسب الجودة', 'headers': ['الجودة', 'عدد'],
                 'rows': _breakdown(data, lambda r: _ar(r.get('quality'), _RPT_QUALITY))},
                {'title': 'حسب الموظف', 'headers': ['الموظف', 'عدد'],
                 'rows': _breakdown(data, lambda r: emp.get(r.get('assigned_to')) or ('Unassigned' if english else 'غير مسند'))},
                {'title': 'حسب الشهر', 'headers': ['الشهر', 'عدد'],
                 'rows': _breakdown(data, lambda r: str(r.get('created_at') or '')[:7])},
            ]

        elif name == 'transactions':
            data = fetch_all(lambda: db.table('transactions').select(
                'created_at, contract_date, type, amount, commission_rate, commission_amount, '
                'status, payment_status, collected_amount, agent_id'
            ).gte('created_at', cutoff).order('created_at', desc=True))
            emp = emp_map()
            headers = ['#', 'التاريخ', 'تاريخ العقد', 'النوع', 'المبلغ', 'نسبة العمولة%',
                       'العمولة', 'الحالة', 'حالة التحصيل', 'المحصّل', 'الموظف']
            tot = comm = coll = 0
            for i, r in enumerate(data, 1):
                tot += num(r.get('amount'))
                comm += num(r.get('commission_amount'))
                coll += num(r.get('collected_amount'))
                rows.append([i, fmt_d(r.get('created_at')), fmt_d(r.get('contract_date')),
                             _ar(r.get('type'), _RPT_MISC), _money(r.get('amount')),
                             r.get('commission_rate') or 0,
                             _money(r.get('commission_amount')), _ar(r.get('status'), _RPT_STATUS),
                             _ar(r.get('payment_status'), _RPT_STATUS),
                             _money(r.get('collected_amount')),
                             emp.get(r.get('agent_id')) or '—'])
            avg = tot / len(data) if data else 0
            summary = [f'عدد الصفقات: {len(data)}',
                       f'إجمالي المبيعات: {_money(tot)} د.إ',
                       f'إجمالي العمولات: {_money(comm)} د.إ',
                       f'المحصّل: {_money(coll)} د.إ',
                       f'المتبقي: {_money(comm - coll)} د.إ',
                       f'متوسط الصفقة: {_money(avg)} د.إ']
            groups = [
                {'title': 'العمولات حسب الموظف', 'headers': ['الموظف', 'العمولة'],
                 'rows': _breakdown(data, lambda r: emp.get(r.get('agent_id')) or '—',
                                    lambda r: num(r.get('commission_amount')))},
                {'title': 'المبيعات حسب الشهر', 'headers': ['الشهر', 'المبلغ'],
                 'rows': _breakdown(data, lambda r: str(r.get('created_at') or '')[:7],
                                    lambda r: num(r.get('amount')))},
                {'title': 'حسب حالة التحصيل', 'headers': ['الحالة', 'العمولة'],
                 'rows': _breakdown(data, lambda r: _ar(r.get('payment_status'), _RPT_STATUS),
                                    lambda r: num(r.get('commission_amount')))},
            ]

        elif name in ('expenses', 'revenues'):
            date_col = 'expense_date' if name == 'expenses' else 'entry_date'
            data = fetch_all(lambda: db.table(name).select('*').gte(
                date_col, fmt_d(cutoff)).order(date_col, desc=True))
            headers = ['#', 'التاريخ', 'البيان', 'الفئة', 'المبلغ', 'العملة',
                       'طريقة الدفع', 'الحالة', 'ملاحظات']
            tot = 0
            for i, r in enumerate(data, 1):
                if r.get('status') != 'cancelled':
                    tot += num(r.get('amount'))
                rows.append([i, fmt_d(r.get(date_col)), r.get('label') or '—',
                             _ar(r.get('category'), _RPT_MISC), _money(r.get('amount')),
                             r.get('currency') or 'AED', _ar(r.get('payment_method'), _RPT_MISC),
                             _ar(r.get('status'), _RPT_STATUS), r.get('note') or ''])
            summary = [f'عدد السجلات: {len(data)}',
                       f'الإجمالي: {_money(tot)} د.إ',
                       f'المتوسط: {_money(tot / len(data) if data else 0)} د.إ']
            groups = [
                {'title': 'حسب الفئة', 'headers': ['الفئة', 'المبلغ'],
                 'rows': _breakdown(data, lambda r: _ar(r.get('category'), _RPT_MISC),
                                    lambda r: num(r.get('amount')))},
                {'title': 'حسب الشهر', 'headers': ['الشهر', 'المبلغ'],
                 'rows': _breakdown(data, lambda r: str(r.get(date_col) or '')[:7],
                                    lambda r: num(r.get('amount')))},
            ]

        elif name == 'listings':
            data = fetch_all(lambda: db.table('listings').select('*').order(
                'created_at', desc=True))
            headers = ['#', 'العنوان', 'النوع', 'الحالة', 'السعر', 'العملة', 'المنطقة',
                       'غرف', 'حمامات', 'المساحة', 'التاريخ']
            for i, r in enumerate(data, 1):
                rows.append([i, r.get('title') or '—', _ar(r.get('listing_type'), _RPT_MISC),
                             _ar(r.get('status'), _RPT_STATUS), _money(r.get('price')),
                             r.get('currency') or 'AED',
                             r.get('location') or r.get('area') or '—',
                             r.get('bedrooms') or '—', r.get('bathrooms') or '—',
                             r.get('area_sqft') or r.get('size') or '—',
                             fmt_d(r.get('created_at'))])
            summary = [f'عدد العقارات: {len(data)}']

        elif name == 'offplan':
            data = fetch_all(lambda: db.table('offplan_projects').select('*').order(
                'created_at', desc=True).order('id'))
            headers = ['#', 'المشروع', 'المطور', 'المنطقة', 'المدينة', 'الحالة',
                       'وحدات', 'مباع', 'من سعر', 'لسعر', 'التسليم']
            for i, r in enumerate(data, 1):
                rows.append([i, r.get('name') or '—', r.get('developer') or '—',
                             r.get('location') or '—', r.get('city') or '—',
                             r.get('status') or '—', r.get('total_units') or '—',
                             r.get('sold_units') or 0, num(r.get('price_from')),
                             num(r.get('price_to')), fmt_d(r.get('handover_date'))])
            summary = [f'عدد المشاريع: {len(data)}']

        elif name == 'developers':
            data = fetch_all(lambda: db.table('developers').select('*').order('name'))
            headers = ['#', 'الاسم', 'التليفون', 'الإيميل', 'الموقع', 'نسبة العمولة%']
            for i, r in enumerate(data, 1):
                rate = r.get('default_commission_rate')
                rows.append([i, r.get('name') or '—', r.get('phone') or '—',
                             r.get('email') or '—', r.get('website') or '—',
                             rate if rate is not None else '—'])
            summary = [f'عدد المطورين: {len(data)}']

        elif name == 'owners':
            data = db.table('owners').select('*').order(
                'created_at', desc=True).limit(LIM).execute().data or []
            headers = ['#', 'الاسم', 'الموبايل', 'الإيميل', 'النوع', 'الجنسية', 'التاريخ']
            for i, r in enumerate(data, 1):
                rows.append([i, r.get('name') or '—', r.get('phone') or '—',
                             r.get('email') or '—', _ar(r.get('type'), _RPT_MISC),
                             r.get('nationality') or '—', fmt_d(r.get('created_at'))])
            summary = [f'عدد الملّاك: {len(data)}']

        elif name == 'employees':
            emps = db.table('employees').select(
                'id, full_name, email, role, title, level, total_xp'
            ).eq('is_active', True).execute().data or []
            acts = db.table('actions_log').select('employee_id').gte(
                'created_at', cutoff).limit(LIM).execute().data or []
            txs = db.table('transactions').select('agent_id, commission_amount').gte(
                'created_at', cutoff).eq('status', 'completed').limit(LIM).execute().data or []
            act_n, deal_n, comm_n = {}, {}, {}
            for a in acts:
                k = a.get('employee_id')
                act_n[k] = act_n.get(k, 0) + 1
            for t in txs:
                k = t.get('agent_id')
                deal_n[k] = deal_n.get(k, 0) + 1
                comm_n[k] = comm_n.get(k, 0) + num(t.get('commission_amount'))
            headers = ['#', 'الاسم', 'الإيميل', 'الدور', 'اللقب', 'المستوى', 'XP',
                       'حركات الفترة', 'صفقات الفترة', 'عمولات الفترة']
            for i, e in enumerate(emps, 1):
                rows.append([i, e.get('full_name') or '—', e.get('email') or '—',
                             _ar(e.get('role'), _RPT_MISC), e.get('title') or '—',
                             e.get('level') or 1, e.get('total_xp') or 0,
                             act_n.get(e['id'], 0), deal_n.get(e['id'], 0),
                             _money(comm_n.get(e['id'], 0))])
            summary = [f'عدد الموظفين: {len(emps)}',
                       f'إجمالي الصفقات: {sum(deal_n.values())}',
                       f'إجمالي العمولات: {_money(sum(comm_n.values()))} د.إ']

        elif name == 'attendance':
            data = fetch_all(lambda: db.table('attendance').select('*').gte(
                'date', fmt_d(cutoff)).order('date', desc=True))
            emp = emp_map()
            headers = ['#', 'التاريخ', 'الموظف', 'الحضور', 'الانصراف', 'الساعات', 'الحالة']
            for i, r in enumerate(data, 1):
                ci = str(r.get('check_in') or '')
                co = str(r.get('check_out') or '')
                rows.append([i, fmt_d(r.get('date')), emp.get(r.get('employee_id')) or '—',
                             ci[11:16] if len(ci) > 15 else '—',
                             co[11:16] if len(co) > 15 else '—',
                             r.get('hours_worked') or '—', _ar(r.get('status'), _RPT_STATUS)])
            late = sum(1 for r in data if r.get('status') == 'late')
            summary = [f'عدد السجلات: {len(data)}', f'متأخر: {late}']
            groups = [{'title': 'حسب الحالة', 'headers': ['الحالة', 'عدد'],
                       'rows': _breakdown(data, lambda r: _ar(r.get('status'), _RPT_STATUS))}]

        elif name == 'bot':
            data = fetch_all(lambda: db.table('bot_messages').select(
                'role, bot_name, content, is_fallback, handoff, created_at'
            ).gte('created_at', cutoff).order('created_at', desc=True))
            headers = ['#', 'التاريخ', 'الطرف', 'البوت', 'الرسالة', 'احتياطي؟', 'تحويل؟']
            for i, r in enumerate(data, 1):
                rows.append([i, str(r.get('created_at') or '')[:16],
                             (('Customer' if english else 'عميل') if r.get('role') == 'user' else ('Bot' if english else 'بوت')),
                             r.get('bot_name') or '—', (r.get('content') or '')[:300],
                             (('Yes' if english else 'نعم') if r.get('is_fallback') else ('No' if english else 'لا')),
                             (('Yes' if english else 'نعم') if r.get('handoff') else ('No' if english else 'لا'))])
            summary = [f'عدد الرسائل: {len(data)}']

        return success_response({
            'section': name, 'label': _REPORT_SECTIONS[name],
            'headers': headers, 'rows': rows, 'summary': summary,
            'groups': groups, 'count': len(rows), 'period_days': days,
        })
    except Exception as e:
        return error_response('خطأ: ' + str(e), 500)


@bp.route('/api/reports/master', methods=['GET'])
@check_role(['admin', 'manager'])
def master_report():
    """التقرير الشامل: مالي (إيراد/مصروف/صافي ربح) + ليدز (حسب الحالة
    والمصدر) + أداء كل موظف (٣٠ يوم) — الأونر والأدمن والمدير بس.
    غرضه الربط بين الأقسام في مكان واحد قابل للتصدير، مش تكرار
    لشاشات الحسابات/الليدز المنفصلة.
    """
    try:
        from collections import defaultdict

        # ── المالية (نفس منطق ledger-overview) ──
        rev = db.table('revenues').select('amount, status, category').limit(5000).execute().data or []
        exp = db.table('expenses').select('amount, status, category').limit(5000).execute().data or []
        rev_total = sum(float(r.get('amount') or 0) for r in rev if r.get('status') != 'cancelled')
        exp_total = sum(float(e.get('amount') or 0) for e in exp if e.get('status') != 'cancelled')
        exp_by_cat = defaultdict(float)
        for e in exp:
            if e.get('status') != 'cancelled':
                exp_by_cat[e.get('category') or 'other'] += float(e.get('amount') or 0)

        # ── الليدز حسب الحالة والمصدر ──
        leads = db.table('leads').select('status, source').eq('is_active', True).limit(10000).execute().data or []
        by_status = defaultdict(int); by_source = defaultdict(int)
        for ld in leads:
            by_status[ld.get('status') or 'new'] += 1
            by_source[ld.get('source') or 'غير محدد'] += 1

        # ── أداء الموظفين آخر ٣٠ يوم ──
        cutoff = (datetime.utcnow() - timedelta(days=30)).isoformat()
        agents = db.table('employees').select('id, full_name, role').in_(
            'role', ['sales_agent', 'telesales']).eq('is_active', True).execute().data or []
        actions = db.table('actions_log').select('employee_id, xp_earned').gte(
            'created_at', cutoff).execute().data or []
        deals = db.table('transactions').select('agent_id, commission_amount').gte(
            'created_at', cutoff).eq('status', 'completed').execute().data or []
        stats = {a['id']: {'name': a['full_name'], 'xp': 0, 'actions': 0, 'deals': 0, 'commission': 0.0} for a in agents}
        for row in actions:
            s = stats.get(row.get('employee_id'))
            if s:
                s['xp'] += row.get('xp_earned') or 0
                s['actions'] += 1
        for row in deals:
            s = stats.get(row.get('agent_id'))
            if s:
                s['deals'] += 1
                s['commission'] += float(row.get('commission_amount') or 0)

        return success_response({
            'financial': {
                'revenue_total': round(rev_total, 2), 'expense_total': round(exp_total, 2),
                'net_profit': round(rev_total - exp_total, 2),
                'expense_by_category': dict(exp_by_cat),
            },
            'leads': {
                'total': len(leads), 'by_status': dict(by_status), 'by_source': dict(by_source),
            },
            'employees': sorted(stats.values(), key=lambda x: x['commission'], reverse=True),
            'period_days': 30,
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/reports/weekly-performance', methods=['GET'])
@check_role(['admin', 'manager'])
def weekly_performance_report():
    """أداء كل مندوب في آخر ٧ أيام مقابل متوسط الفريق — شاشة يفتحها
    المدير/الأدمن وقت ما يحب، مش بس لما ييجي الإشعار."""
    try:
        cutoff = (datetime.utcnow() - timedelta(days=7)).isoformat()
        agents = db.table('employees').select('id, full_name').in_(
            'role', ['sales_agent', 'telesales']).eq('is_active', True).execute().data or []
        actions = db.table('actions_log').select('employee_id, xp_earned').gte(
            'created_at', cutoff).execute().data or []
        deals = db.table('transactions').select('agent_id, commission_amount').gte(
            'created_at', cutoff).eq('status', 'completed').execute().data or []

        stats = {a['id']: {'employee_id': a['id'], 'name': a['full_name'],
                            'xp': 0, 'actions': 0, 'deals': 0, 'commission': 0.0} for a in agents}
        for row in actions:
            s = stats.get(row.get('employee_id'))
            if s:
                s['xp'] += row.get('xp_earned') or 0
                s['actions'] += 1
        for row in deals:
            s = stats.get(row.get('agent_id'))
            if s:
                s['deals'] += 1
                s['commission'] += float(row.get('commission_amount') or 0)

        rows = list(stats.values())
        n = len(rows) or 1
        avg = {
            'xp': round(sum(r['xp'] for r in rows) / n, 1),
            'actions': round(sum(r['actions'] for r in rows) / n, 1),
            'deals': round(sum(r['deals'] for r in rows) / n, 2),
            'commission': round(sum(r['commission'] for r in rows) / n, 2),
        }
        rows.sort(key=lambda r: r['xp'], reverse=True)
        return success_response({'agents': rows, 'average': avg, 'period_days': 7})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/reports/weekly-performance/notify', methods=['POST'])
def weekly_performance_notify():
    """بيبعت تنبيه أسبوعي لكل أدمن/مدير إن تقرير الأداء جاهز — التقرير
    نفسه بيتفتح من الشاشة وقت ما حد يحب، ده بس تذكير. محمي بـCRON_SECRET."""
    secret = os.getenv('CRON_SECRET', '')
    if not secret or not hmac.compare_digest(request.headers.get('X-Cron-Secret', ''), secret):
        return error_response('forbidden', 403)
    try:
        managers = db.table('employees').select('id').in_(
            'role', ['admin', 'manager']).eq('is_active', True).execute().data or []
        title = '📊 التقرير الأسبوعي لأداء الفريق جاهز — افتحه من التقارير'
        for m in managers:
            with quiet():
                db.table('activity_feed').insert({
                    'employee_id': m['id'], 'event_type': 'weekly_performance_ready',
                    'title': title, 'message': '', 'icon': '📊', 'is_public': False,
                }).execute()
                send_push_to_employee(m['id'], '📊 التقرير الأسبوعي جاهز', title)
        return success_response({'notified': len(managers)})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)
