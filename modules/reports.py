"""
التقارير: الأقسام، التقرير الشامل، والأداء الأسبوعي

اتنقل من `app.py` ضمن تقسيم الملف (شوف `docs/SPLITTING_APP.md`).
المسارات **زي ما هي بالحرف** — الـBlueprint مسجّل من غير `url_prefix`،
فأي نداء في الواجهة أو تكامل خارجي مابيتأثرش.
"""
import hmac
import os
from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import (
    Blueprint,  # noqa: F401
    has_request_context,
    request,
)

from core import (
    check_role,
    db,
    error_response,
    hidden_lead_owner_ids,
    is_accounts_owner,
    logger,
    quiet,
    send_push_to_employee,
    success_response,
)
from report_dates import dubai_date, dubai_time, dubai_today, report_period
from transaction_finance import contract_day, iter_rows, money, payments, recognized, revenue_rows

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
        n = Decimal(str(v or 0)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        logger.debug('Non-numeric report value displayed without monetary formatting')
        return v or '—'
    return f'{n:,.0f}' if n == int(n) else f'{n:,.2f}'


def _breakdown(rows, key_fn, val_fn=None):
    """توزيع مرتّب تنازليًا — ده اللي بيحوّل كشف صفوف لتقرير."""
    agg = {}
    for r in rows:
        k = key_fn(r) or '—'
        agg[k] = agg.get(k, 0) + (val_fn(r) if val_fn else 1)
    out = sorted(agg.items(), key=lambda x: x[1], reverse=True)
    return [[k, _money(v) if val_fn else v] for k, v in out]


def _period(default):
    days = request.args.get('days', default, type=int)
    return report_period(min(3650, max(1, days)))


def _rows(table, columns='*', *, period=None, date_column='created_at', where=None, order=None):
    """Use an exact count and advance by actual page lengths, including server-capped pages."""
    def query():
        q = db.table(table).select(columns, count='exact')
        if where:
            q = where(q)
        if period:
            if date_column == 'created_at':
                q = q.gte(date_column, period.start_utc).lt(date_column, period.stop_utc)
            else:
                q = q.gte(date_column, period.start.isoformat()).lte(date_column, period.end.isoformat())
        if order:
            q = q.order(order, desc=order != 'name')
        return q.order('id')
    return iter_rows(query)


def _visible_leads(columns, period=None):
    hidden = hidden_lead_owner_ids(request.user_id)
    for lead in _rows('leads', 'assigned_to,' + columns, period=period,
                      where=lambda q: q.eq('is_active', True), order='created_at'):
        if str(lead.get('assigned_to')) not in hidden:
            yield lead


def _transactions():
    return list(_rows('transactions', (
        'id,created_at,contract_date,type,amount,commission_rate,commission_amount,status,'
        'payment_status,collected_amount,collected_date,collection_history,agent_id,lead_id,'
        'payment_method,property_title'
    )))


def _sales(txs, period):
    return [tx for tx in txs if recognized(tx) and period.contains(contract_day(tx))]


def _deal_totals(deals):
    return {
        'deals': len(deals),
        'sales_total': float(sum(money(tx.get('amount')) for tx in deals)),
        'commission_total': float(sum(money(tx.get('commission_amount')) for tx in deals)),
    }


def _receipts(period, txs=None):
    for row in revenue_rows(db, txs):
        for day, amount in payments(row):
            if period.start <= day <= period.end:
                status = 'partial' if row.get('status') == 'pending' else row.get('status')
                yield {**row, 'paid_date': day.isoformat(), 'amount': amount, 'status': status}


def _expenses(period):
    return _rows('expenses', period=period, date_column='expense_date', order='expense_date')


def _performance(period, deals):
    agents = _rows('employees', 'id,full_name', where=lambda q: q.in_(
        'role', ['sales_agent', 'telesales']).eq('is_active', True))
    stats = {a['id']: {'employee_id': a['id'], 'name': a['full_name'], 'xp': 0,
                       'actions': 0, 'deals': 0, 'value': Decimal(0), 'commission': Decimal(0)}
             for a in agents}
    for action in _rows('actions_log', 'employee_id,xp_earned', period=period):
        person = stats.get(action.get('employee_id'))
        if person:
            person['xp'] += action.get('xp_earned') or 0
            person['actions'] += 1
    for deal in deals:
        person = stats.get(deal.get('agent_id'))
        if person:
            person['deals'] += 1
            person['value'] += money(deal.get('amount'))
            person['commission'] += money(deal.get('commission_amount'))
    return [{**r, 'commission': float(r['commission']), 'value': float(r['value'])}
            for r in stats.values()]


def _conversion(won, total):
    return round(won * 100 / total, 1) if total else 0


def monthly_kpi(metrics):
    today = dubai_today()
    period = report_period(today.day, end=today)
    txs = _transactions()
    deals = _sales(txs, period)
    receipts = sum(r['amount'] for r in _receipts(period, txs))
    lead_ids = {t.get('lead_id') for t in deals if t.get('lead_id')}
    started_on = {}
    lead_total = won = 0
    for row in _visible_leads('id,status,created_at'):
        day = dubai_date(row.get('created_at'))
        if row['id'] in lead_ids:
            started_on[row['id']] = day
        if day and period.start <= day <= period.end:
            lead_total += 1
            won += row.get('status') == 'closed_won'
    elapsed = []
    for deal in deals:
        started = started_on.get(deal.get('lead_id'))
        if started and started <= contract_day(deal):
            elapsed.append((contract_day(deal) - started).days)
    targets = _rows('kpi_targets', where=lambda q: q.eq('period', 'monthly'))
    return {
        **period.fields(),
        'kpis': {
            'monthly_deals': len(deals), 'monthly_revenue': float(receipts),
            'conversion_rate': _conversion(won, lead_total),
            'avg_close_days': round(sum(elapsed) / len(elapsed), 1) if elapsed else None,
        },
        'team_performance': sorted(_performance(period, deals), key=lambda r: -r['deals']),
        'targets': [{**r, 'metric': metrics.get(r.get('metric'), r.get('metric'))} for r in targets],
    }


def dashboard_stats():
    """One scoped pass for the active pipeline, assigned funnel and lead cohorts."""
    today = dubai_today()
    current = report_period(30, end=today)
    previous = report_period(30, end=current.start - timedelta(days=1))
    week = report_period(7, end=today)
    daily = {current.start + timedelta(days=i): {'leads': 0, 'deals': 0} for i in range(30)}
    pipeline, assigned, sources, agents = Counter(), Counter(), Counter(), Counter()
    campaigns = {}
    won = previous_count = 0
    for row in _visible_leads('status,source,utm_campaign,created_at'):
        status = row.get('status') or 'new'
        owner = row.get('assigned_to')
        pipeline[status] += 1
        if owner:
            assigned[status] += 1
        campaign = (row.get('utm_campaign') or '').strip()
        if campaign:
            info = campaigns.setdefault(campaign.lower(), {'name': campaign, 'total': 0, 'won': 0})
            info['total'] += 1
            info['won'] += status == 'closed_won'
        day = dubai_date(row.get('created_at'))
        if day in daily:
            daily[day]['leads'] += 1
            won += status == 'closed_won'
            sources[row.get('source') or 'other'] += 1
            if owner:
                agents[owner] += 1
        elif day and previous.start <= day <= previous.end:
            previous_count += 1

    trends = []
    previous_deals = 0
    for deal in _rows('transactions', 'contract_date,created_at,status'):
        if not recognized(deal):
            continue
        day = contract_day(deal)
        if day in daily:
            daily[day]['deals'] += 1
            if day >= week.start:
                trends.append({'created_at': day.isoformat(), 'contract_date': deal.get('contract_date')})
        elif day and previous.start <= day <= previous.end:
            previous_deals += 1

    staff = list(_rows('employees',
                       'id,full_name,role,is_active,level,total_xp,total_deals,total_messages,total_calls'))
    names = {e['id']: e.get('full_name') for e in staff}
    team = [e for e in staff if e.get('is_active') and e.get('role') in ('sales_agent', 'telesales')]
    team.sort(key=lambda e: -(e.get('total_xp') or 0))
    funnel = ['new', 'no_answer', 'contacted', 'interested', 'meeting_set', 'negotiation',
              'hot', 'closed_won', 'closed_lost', 'rejected']
    funnel.extend(sorted(assigned.keys() - set(funnel)))
    leaders = sorted(campaigns.values(), key=lambda c: -c['total'])[:10]
    actions = Counter(r.get('action') or 'other' for r in _rows('actions_log', 'action', period=week))
    total, assigned_n = sum(pipeline.values()), sum(assigned.values())
    return {
        'pipeline': [{'status': k, 'count': n} for k, n in pipeline.items()],
        'assigned_count': assigned_n, 'pool_count': total - assigned_n,
        'team_active': len(team), 'trends': trends, 'leaderboard_mini': team[:5],
        'funnel': [{'status': key, 'count': assigned[key]} for key in funnel],
        'campaigns': [{**c, 'rate': _conversion(c['won'], c['total'])} for c in leaders],
        'action_breakdown': actions,
        'summary': {
            'total_xp_pool': sum(e.get('total_xp') or 0 for e in team),
            'total_leads': total, 'total_won': pipeline['closed_won'],
            'conversion_rate': _conversion(pipeline['closed_won'], total),
        },
        'sales': {
            **current.fields(), 'today': daily[today]['leads'], 'leads': sum(sources.values()),
            'previous_leads': previous_count, 'deals': sum(r['deals'] for r in daily.values()),
            'previous_deals': previous_deals, 'conversion_rate': _conversion(won, sum(sources.values())),
            'daily': [{'day': day.isoformat(), **numbers} for day, numbers in daily.items()],
            'sources': [{'name': k, 'value': v} for k, v in sources.most_common()],
            'agents': [{'name': names.get(k) or '—', 'value': v} for k, v in agents.most_common(7)],
        },
    }


@bp.route('/api/reports/sections', methods=['GET'])
@check_role(['admin', 'manager'])
def report_sections():
    """قايمة التقارير المتاحة — الواجهة بتبني القايمة منها."""
    return success_response({
        'can_export': is_accounts_owner(request.user_id),
        'sections': [{'key': k, 'label': v} for k, v in _REPORT_SECTIONS.items()],
    })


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
        period = _period(90)
        can_export = is_accounts_owner(request.user_id)
        english = request.accept_languages.best_match(['ar', 'en']) == 'en'

        # A manager only needs a count for these sections. Avoid reading contact
        # details, entire catalog entries and customer conversations for it.
        count_sections = {
            'bot': ('bot_messages', 'عدد الرسائل'),
            'owners': ('owners', 'عدد الملّاك'),
            'offplan': ('offplan_projects', 'عدد المشاريع'),
            'developers': ('developers', 'عدد المطورين'),
            'listings': ('listings', 'عدد العقارات'),
        }
        if not can_export and name in count_sections:
            table, label = count_sections[name]
            result = db.table(table).select('id', count='exact').gte(
                'created_at', period.start_utc).lt('created_at', period.stop_utc).limit(1).execute()
            if result.count is None:
                raise RuntimeError('Missing report count')
            return success_response({
                'section': name, 'label': _REPORT_SECTIONS[name], 'can_export': False,
                'headers': [], 'rows': [], 'groups': [], 'totals': {}, 'count': result.count,
                'summary': [f'{label}: {result.count}'], **period.fields(),
            })

        def fmt_d(v):
            stamp = dubai_date(v)
            return stamp.isoformat() if stamp else ''

        def num(v):
            try:
                return float(v) if v not in (None, '') else 0
            except (TypeError, ValueError):
                # صفر هنا **قيمة افتراضية مقصودة** مش عطل مكتوم: العمود
                # جاي من تصدير Excel وممكن يكون فيه نص زي «-» أو «غير
                # محدد»، والتقرير المفروض يكمل مش يقع. بس بنسجّله عشان
                # لو عمود كامل طلع أصفار نعرف إن ده تحويل فاشل مش بيانات.
                logger.debug('قيمة رقمية مش مقروءة في التقرير — اتحسبت صفر')
                return 0

        def emp_map():
            return {e['id']: e.get('full_name') for e in _rows('employees', 'id,full_name')}

        headers, rows, summary, groups, totals = [], [], [], [], {}

        if name == 'leads':
            fields = 'status,source,quality,contact_count,created_at'
            if can_export:
                fields += ',name,phone,email,lead_score,budget,property_type,preferred_location'
            data = list(_visible_leads(fields, period))
            emp = emp_map()
            headers = ['#', 'الاسم', 'الموبايل', 'الإيميل', 'الحالة', 'المصدر', 'الجودة',
                       'التقييم', 'الميزانية', 'نوع العقار', 'المنطقة', 'الموظف',
                       'مرات التواصل', 'التاريخ']
            for i, r in enumerate(data if can_export else (), 1):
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
                 'rows': _breakdown(data, lambda r: fmt_d(r.get('created_at'))[:7])},
            ]

        elif name == 'transactions':
            data = [r for r in _transactions() if period.contains(contract_day(r))]
            data.sort(key=contract_day, reverse=True)
            emp = emp_map()
            earned = [r for r in data if recognized(r)]
            totals = _deal_totals(earned)
            totals['pending'] = sum(t.get('status') == 'pending' for t in data)
            headers = ['#', 'التاريخ', 'تاريخ العقد', 'النوع', 'المبلغ', 'نسبة العمولة%',
                       'العمولة', 'الحالة', 'حالة التحصيل', 'المحصّل', 'الموظف']
            tot = comm = coll = Decimal(0)
            for i, r in enumerate(data, 1):
                received = sum(value for day, value in payments(r) if day <= period.end)
                if recognized(r):
                    tot += money(r.get('amount'))
                    comm += money(r.get('commission_amount'))
                    coll += received
                rows.append([i, fmt_d(r.get('created_at')), fmt_d(r.get('contract_date')),
                             _ar(r.get('type'), _RPT_MISC), _money(r.get('amount')),
                             r.get('commission_rate') or 0,
                             _money(r.get('commission_amount')), _ar(r.get('status'), _RPT_STATUS),
                             _ar(r.get('payment_status'), _RPT_STATUS), _money(received),
                             emp.get(r.get('agent_id')) or '—'])
            totals['collected_total'] = float(coll)
            avg = tot / len(earned) if earned else 0
            summary = [f'عدد الصفقات: {len(earned)}',
                       f'إجمالي المبيعات: {_money(tot)} د.إ',
                       f'إجمالي العمولات: {_money(comm)} د.إ',
                       f'المحصّل: {_money(coll)} د.إ',
                       f'المتبقي: {_money(comm - coll)} د.إ',
                       f'متوسط الصفقة: {_money(avg)} د.إ']
            groups = [
                {'title': 'العمولات حسب الموظف', 'headers': ['الموظف', 'العمولة'],
                 'rows': _breakdown(earned, lambda r: emp.get(r.get('agent_id')) or '—',
                                    lambda r: money(r.get('commission_amount')))},
                {'title': 'المبيعات حسب الشهر', 'headers': ['الشهر', 'المبلغ'],
                 'rows': _breakdown(earned, lambda r: contract_day(r).isoformat()[:7],
                                    lambda r: money(r.get('amount')))},
                {'title': 'حسب حالة التحصيل', 'headers': ['الحالة', 'العمولة'],
                 'rows': _breakdown(earned, lambda r: _ar(r.get('payment_status'), _RPT_STATUS),
                                    lambda r: money(r.get('commission_amount')))},
            ]

        elif name in ('expenses', 'revenues'):
            date_col = 'expense_date' if name == 'expenses' else 'paid_date'
            data = list(_expenses(period) if name == 'expenses' else _receipts(period))
            data.sort(key=lambda r: str(r.get(date_col) or ''), reverse=True)
            active = [r for r in data if r.get('status') != 'cancelled']
            headers = ['#', 'التاريخ', 'البيان', 'الفئة', 'المبلغ', 'العملة',
                       'طريقة الدفع', 'الحالة', 'ملاحظات']
            tot = sum(money(r.get('amount')) for r in active)
            totals = {'amount': float(tot)}
            for i, r in enumerate(data, 1):
                rows.append([i, fmt_d(r.get(date_col)), r.get('label') or '—',
                             _ar(r.get('category'), _RPT_MISC), _money(r.get('amount')),
                             r.get('currency') or 'AED', _ar(r.get('payment_method'), _RPT_MISC),
                             _ar(r.get('status'), _RPT_STATUS), r.get('note') or ''])
            summary = [f'عدد السجلات: {len(data)}',
                       f'الإجمالي: {_money(tot)} د.إ',
                       f'المتوسط: {_money(tot / len(active) if active else 0)} د.إ']
            groups = [
                {'title': 'حسب الفئة', 'headers': ['الفئة', 'المبلغ'],
                 'rows': _breakdown(active, lambda r: _ar(r.get('category'), _RPT_MISC),
                                    lambda r: money(r.get('amount')))},
                {'title': 'حسب الشهر', 'headers': ['الشهر', 'المبلغ'],
                 'rows': _breakdown(active, lambda r: str(r.get(date_col) or '')[:7],
                                    lambda r: money(r.get('amount')))},
            ]

        elif name == 'listings':
            data = list(_rows('listings', period=period, order='created_at'))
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
            data = list(_rows('offplan_projects', period=period, order='created_at'))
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
            data = list(_rows('developers', period=period, order='name'))
            headers = ['#', 'الاسم', 'التليفون', 'الإيميل', 'الموقع', 'نسبة العمولة%']
            for i, r in enumerate(data, 1):
                rate = r.get('default_commission_rate')
                rows.append([i, r.get('name') or '—', r.get('phone') or '—',
                             r.get('email') or '—', r.get('website') or '—',
                             rate if rate is not None else '—'])
            summary = [f'عدد المطورين: {len(data)}']

        elif name == 'owners':
            data = list(_rows('owners', 'name,phone,email,type,nationality,created_at',
                              period=period, order='created_at'))
            headers = ['#', 'الاسم', 'الموبايل', 'الإيميل', 'النوع', 'الجنسية', 'التاريخ']
            for i, r in enumerate(data, 1):
                rows.append([i, r.get('name') or '—', r.get('phone') or '—',
                             r.get('email') or '—', _ar(r.get('type'), _RPT_MISC),
                             r.get('nationality') or '—', fmt_d(r.get('created_at'))])
            summary = [f'عدد الملّاك: {len(data)}']

        elif name == 'employees':
            data = list(_rows('employees', 'id,full_name,email,role,title,level,total_xp',
                              where=lambda q: q.eq('is_active', True)))
            acts = _rows('actions_log', 'employee_id', period=period)
            txs = _sales(_transactions(), period)
            act_n, deal_n, comm_n = {}, {}, {}
            for a in acts:
                k = a.get('employee_id')
                act_n[k] = act_n.get(k, 0) + 1
            for t in txs:
                k = t.get('agent_id')
                deal_n[k] = deal_n.get(k, 0) + 1
                comm_n[k] = comm_n.get(k, 0) + money(t.get('commission_amount'))
            headers = ['#', 'الاسم', 'الإيميل', 'الدور', 'اللقب', 'المستوى', 'XP',
                       'حركات الفترة', 'صفقات الفترة', 'عمولات الفترة']
            for i, e in enumerate(data, 1):
                rows.append([i, e.get('full_name') or '—', e.get('email') or '—',
                             _ar(e.get('role'), _RPT_MISC), e.get('title') or '—',
                             e.get('level') or 1, e.get('total_xp') or 0,
                             act_n.get(e['id'], 0), deal_n.get(e['id'], 0),
                             _money(comm_n.get(e['id'], 0))])
            summary = [f'عدد الموظفين: {len(data)}',
                       f'إجمالي الصفقات: {sum(deal_n.values())}',
                       f'إجمالي العمولات: {_money(sum(comm_n.values()))} د.إ']

        elif name == 'attendance':
            data = list(_rows('attendance', period=period, date_column='date', order='date'))
            emp = emp_map()
            headers = ['#', 'التاريخ', 'الموظف', 'الحضور', 'الانصراف', 'الساعات', 'الحالة']
            for i, r in enumerate(data, 1):
                ci = dubai_time(r.get('check_in'))
                co = dubai_time(r.get('check_out'))
                rows.append([i, fmt_d(r.get('date')), emp.get(r.get('employee_id')) or '—',
                             ci.strftime('%H:%M') if ci else '—',
                             co.strftime('%H:%M') if co else '—',
                             r.get('hours_worked') or '—', _ar(r.get('status'), _RPT_STATUS)])
            late = sum(1 for r in data if r.get('status') == 'late')
            summary = [f'عدد السجلات: {len(data)}', f'متأخر: {late}']
            groups = [{'title': 'حسب الحالة', 'headers': ['الحالة', 'عدد'],
                       'rows': _breakdown(data, lambda r: _ar(r.get('status'), _RPT_STATUS))}]

        elif name == 'bot':
            fields = 'role,bot_name,content,is_fallback,handoff,created_at'
            data = list(_rows('bot_messages', fields, period=period, order='created_at'))
            headers = ['#', 'التاريخ', 'الطرف', 'البوت', 'الرسالة', 'احتياطي؟', 'تحويل؟']
            for i, r in enumerate(data, 1):
                at = dubai_time(r.get('created_at'))
                rows.append([i, at.strftime('%Y-%m-%d %H:%M') if at else '—',
                             (('Customer' if english else 'عميل') if r.get('role') == 'user' else ('Bot' if english else 'بوت')),
                             r.get('bot_name') or '—', (r.get('content') or '')[:300],
                             (('Yes' if english else 'نعم') if r.get('is_fallback') else ('No' if english else 'لا')),
                             (('Yes' if english else 'نعم') if r.get('handoff') else ('No' if english else 'لا'))])
            summary = [f'عدد الرسائل: {len(data)}']

        return success_response({
            'section': name, 'label': _REPORT_SECTIONS[name],
            'headers': headers, 'rows': rows if can_export else [], 'summary': summary,
            'groups': groups, 'count': len(data), 'can_export': can_export,
            'totals': totals, **period.fields(),
        })
    except Exception as exc:
        logger.error('Report section %s failed (%s)', name, type(exc).__name__)
        return error_response('تعذّر تحميل التقرير', 503)


@bp.route('/api/reports/master', methods=['GET'])
@check_role(['admin', 'manager'])
def master_report():
    """All figures use the same Dubai calendar period, including its final day."""
    try:
        period = _period(30)
        txs = _transactions()
        deals = _sales(txs, period)
        revenue = sum(r['amount'] for r in _receipts(period, txs))
        by_category = defaultdict(Decimal)
        for expense in _expenses(period):
            if expense.get('status') != 'cancelled':
                by_category[expense.get('category') or 'other'] += money(expense.get('amount'))
        expenses = sum(by_category.values())
        by_status, by_source = Counter(), Counter()
        for lead in _visible_leads('status,source', period):
            by_status[lead.get('status') or 'new'] += 1
            by_source[lead.get('source') or 'other'] += 1

        return success_response({
            'financial': {
                **_deal_totals(deals), 'revenue_total': float(revenue), 'expense_total': float(expenses),
                'net_profit': float(revenue - expenses),
                'expense_by_category': {k: float(v) for k, v in by_category.items()},
            },
            'leads': {'total': sum(by_status.values()), 'by_status': by_status, 'by_source': by_source},
            'employees': sorted(_performance(period, deals), key=lambda x: -x['commission']),
            **period.fields(),
        })
    except Exception as exc:
        logger.error('Master report failed (%s)', type(exc).__name__)
        return error_response('تعذّر تحميل التقرير', 503)


@bp.route('/api/reports/weekly-performance', methods=['GET'])
@check_role(['admin', 'manager'])
def weekly_performance_report():
    """Compare every active representative with the same seven-day team average."""
    try:
        period = report_period(7)
        rows = _performance(period, _sales(_transactions(), period))
        n = len(rows) or 1
        avg = {key: round(sum(r[key] for r in rows) / n, digits)
               for key, digits in [('xp', 1), ('actions', 1), ('deals', 2)]}
        avg['commission'] = float(money(sum((money(r['commission']) for r in rows), Decimal(0)) / n))
        rows.sort(key=lambda r: r['xp'], reverse=True)
        return success_response({'agents': rows, 'average': avg, **period.fields()})
    except Exception as exc:
        logger.error('Weekly report failed (%s)', type(exc).__name__)
        return error_response('تعذّر تحميل التقرير', 503)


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
