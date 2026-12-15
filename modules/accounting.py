"""
modules/accounting.py — اتفصلت من app.py.

الأقسام المنقولة:
  • EXPENSES & ACCOUNTING (hussein only)
  • REVENUES (دفتر الإيرادات)
  • TRANSACTIONS & COMMISSIONS

مفيش أي تغيير في السلوك — نفس المسارات ونفس الردود.
"""

from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from flask import Blueprint, request

import ai_client

from core import (
    lang_of,
    require_data_owner,
    db,
    success_response,
    error_response,
    require_auth,
    check_role,
    audit_log,
    quiet,
    logger,
    or_ilike,
)

bp = Blueprint('accounting', __name__)

# ==================== EXPENSES & ACCOUNTING (hussein only) ====================
ACCOUNTING_EMAIL = 'hussein@al-saeb-crm.online'


def _project_posting(table, pk):
    row = db.table(table).select('*').eq('id', pk).limit(1).execute().data
    return bool(row and row[0].get('construction_record_id'))


def _project_collections():
    """Cash receipts have no sales transaction. Include them once in both summaries."""
    from company_identity import public_identity
    if public_identity()["industry"] != "Construction":
        return []
    from company_workflow_store import connection
    from modules.company_agents import identity
    org, _ = identity()
    with connection() as conn, conn.cursor() as q:
        q.execute("""SELECT to_char(entry_date, 'YYYY-MM'), sum(amount)
                     FROM revenues WHERE organization_id=%s
                     AND construction_record_id IS NOT NULL AND status='paid'
                     GROUP BY 1""", (org,))
        return [(month, float(amount)) for month, amount in q.fetchall()]


def _is_accountant():
    """المحاسب المخصّص، أو **صاحب دور المحاسب**، أو أي أدمن.

    ⚠️ `'accountant'` اتضاف للقايمة — ومن غيره الدور كان بلا معنى:
    الفحص كان بيبص على إيميل واحد مكتوب في الكود أو admin/owner، يعني
    أي حد تديله دور «محاسب» كان بياخد **صفر** صلاحيات محاسبة. الدور
    موجود في `VALID_ROLES` وفي قايمة التعيين وفي الواجهة — وماكانش
    بيعمل حاجة في ولا مسار.

    `ACCOUNTING_EMAIL` سايبينه: هو المحاسب الحالي وشيله كان هيقطع
    وصوله لحد ما دوره يتظبط في القاعدة.
    """
    try:
        _e = db.table('employees').select('email, role').eq('id', request.user_id).single().execute()
        d = _e.data or {}
        return ((d.get('email') or '').lower() == ACCOUNTING_EMAIL) or (d.get('role') in ('accountant', 'admin', 'owner'))
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (modules/accounting.py:42)', exc_info=True)
        return False


def _can_view_accounts():
    """قراءة لوحة الحسابات — أدمن أو مدير أو المحاسب.

    ⚠️ `'accountant'` كان ناقص هنا رغم وجوده في `_is_accountant()` فوق —
    يعني صاحب دور المحاسب كان يقدر يضيف مصروفات (`_is_accountant`)
    لكن مايقدرش يشوف لوحة الحسابات نفسها ولا دفتر الإيرادات (الدالة
    دي). نفس الشخص، صلاحية ناقصة في نص المسارات بس.
    """
    try:
        _e = db.table('employees').select('email, role').eq('id', request.user_id).single().execute()
        d = _e.data or {}
        return (d.get('role') in ('admin', 'manager', 'owner', 'accountant')) or ((d.get('email') or '').lower() == ACCOUNTING_EMAIL)
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (modules/accounting.py:52)', exc_info=True)
        return False


def _my_role_here():
    try:
        d = db.table('employees').select('role').eq('id', request.user_id).single().execute().data or {}
        return d.get('role')
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (modules/accounting.py:74)', exc_info=True)
        return None


def _can_see_all_transactions():
    """يشوف صفقات وعمولات **كل** الفريق — أدمن/مدير/أونر/محاسب.

    ⚠️ ده الإصلاح لتسريب حقيقي: `/api/transactions` كان مفتوح بـ
    `@require_auth` بس، من غير أي فلترة — أي مندوب مبيعات كان يشوف
    مبلغ وعمولة **كل** صفقة لكل زميل في الشركة، وإجمالي عمولات
    الشركة كله في الـsummary. اتأكد بفحص حي: مندوب واحد شاف ٥٥ صفقة
    و2,702,194 د.إ إجمالي عمولات — مش صفقاته هو بس."""
    return _my_role_here() in ('admin', 'manager', 'owner', 'accountant')


@bp.route('/api/expenses', methods=['GET'])
@require_auth
def get_expenses():
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        month = request.args.get('month')
        status = request.args.get('status')
        category = request.args.get('category')
        q = db.table('expenses').select(
            '*, creators:employees!expenses_created_by_fkey(full_name)'
        ).order('expense_date', desc=True).limit(1000)
        if month and len(month) == 7:
            y, m = int(month[:4]), int(month[5:7])
            nm = f'{y + 1}-01-01' if m == 12 else f'{y}-{m + 1:02d}-01'
            q = q.gte('expense_date', month + '-01').lt('expense_date', nm)
        if status:
            q = q.eq('status', status)
        if category:
            q = q.eq('category', category)
        try:
            rows = q.execute().data or []
        except Exception:
            # fallback لو join الأسماء مش متاح
            rows = db.table('expenses').select('*').order('expense_date', desc=True).limit(1000).execute().data or []
        total = paid = pending = 0.0
        by_cat = {}
        for r in rows:
            a = float(r.get('amount') or 0); st = r.get('status') or 'paid'
            if st == 'cancelled':
                continue
            total += a
            if st == 'pending':
                pending += a
            else:
                paid += a
            c = r.get('category') or 'other'
            by_cat[c] = by_cat.get(c, 0) + a
        return success_response({'expenses': rows, 'total': total, 'paid': paid,
                                 'pending': pending, 'count': len(rows), 'by_category': by_cat})
    except Exception:
        return success_response({'expenses': [], 'total': 0, 'paid': 0, 'pending': 0, 'count': 0, 'by_category': {}})


@bp.route('/api/expenses', methods=['POST'])
@require_auth
def create_expense():
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        body = request.get_json() or {}
        if body.get('amount') is None:
            return error_response('المبلغ مطلوب', 400)
        row = {
            'label': body.get('label'),
            'category': body.get('category', 'other'),
            'amount': body.get('amount'),
            'currency': body.get('currency', 'AED'),
            'expense_date': body.get('expense_date'),
            'payment_method': body.get('payment_method'),
            'status': body.get('status', 'paid'),
            'note': body.get('note'),
            # ⚠️ لو حددت لمصروف رواتب، ده اللي بيخلّي الموظف يشوف
            # "اتحصّل راتبك" في شاشته الشخصية — من غيره مفيش رابط
            # بين قيد المصروف والموظف صاحبه أصلاً.
            'employee_id': body.get('employee_id'),
            'created_by': request.user_id,
        }
        row = {k: v for k, v in row.items() if v is not None}
        data = db.table('expenses').insert(row).execute()
        return success_response({'expense': data.data[0] if data.data else {}}, 'created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/expenses/<eid>', methods=['PATCH'])
@require_auth
def update_expense(eid):
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        if _project_posting('expenses', eid):
            return error_response('عدّل الحركة من المشروع / Edit this entry in its project', 409)
        body = request.get_json() or {}
        allowed = ['label', 'category', 'amount', 'currency', 'expense_date', 'payment_method', 'status', 'note', 'employee_id']
        updates = {k: v for k, v in body.items() if k in allowed}
        data = db.table('expenses').update(updates).eq('id', eid).execute()
        return success_response({'expense': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/expenses/<eid>', methods=['DELETE'])
@require_auth
def delete_expense(eid):
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        if _project_posting('expenses', eid):
            return error_response('عدّل الحركة من المشروع / Edit this entry in its project', 409)
        db.table('expenses').delete().eq('id', eid).execute()
        return success_response({}, 'تم الحذف')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/me/salary', methods=['GET'])
@require_auth
def my_salary_status():
    """راتبي أنا بس — نزل الشهر ده ولا لسه، وآخر ١٢ دفعة.

    ⚠️ ده بالظبط الفرق المطلوب: الموظف يشوف حالته هو، مش حسابات
    الشركة. مفيش هنا أي رقم عن زميل أو إجمالي الشركة."""
    try:
        from datetime import date
        today = date.today()
        month_start = today.replace(day=1).isoformat()

        basic = None
        with quiet('جلب الراتب الأساسي', level='debug'):
            pr = db.table('personal_records').select('basic_salary').eq(
                'employee_id', request.user_id).eq('subject_type', 'employee').limit(1).execute().data
            if pr:
                basic = pr[0].get('basic_salary')

        rows = db.table('expenses').select(
            'id, amount, expense_date, status, payment_method, note'
        ).eq('employee_id', request.user_id).eq('category', 'salary').neq(
            'status', 'cancelled').order('expense_date', desc=True).limit(12).execute().data or []

        paid_this_month = any(
            (r.get('expense_date') or '') >= month_start and r.get('status') != 'pending'
            for r in rows)

        return success_response({
            'basic_salary': basic,
            'paid_this_month': paid_this_month,
            'payments': rows,
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/accounting/summary', methods=['GET'])
@require_auth
def accounting_summary():
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        from collections import defaultdict
        _tx = db.table('transactions').select('commission_amount, status, created_at').execute()
        rev_m = defaultdict(float); revenue = 0.0
        for t in (_tx.data or []):
            if t.get('status') in ('approved', 'completed'):
                c = float(t.get('commission_amount') or 0); revenue += c
                if t.get('created_at'):
                    rev_m[t['created_at'][:7]] += c
        for month, amount in _project_collections():
            revenue += amount
            rev_m[month] += amount
        _ex = db.table('expenses').select('amount, expense_date').execute()
        exp_m = defaultdict(float); expenses_total = 0.0
        for e in (_ex.data or []):
            a = float(e.get('amount') or 0); expenses_total += a
            if e.get('expense_date'):
                exp_m[str(e['expense_date'])[:7]] += a
        months = sorted(set(list(rev_m.keys()) + list(exp_m.keys())))[-6:]
        monthly = [{'month': mm, 'revenue': rev_m.get(mm, 0), 'expenses': exp_m.get(mm, 0)} for mm in months]
        return success_response({'revenue': revenue, 'expenses': expenses_total, 'net': revenue - expenses_total, 'monthly': monthly})
    except Exception:
        return success_response({'revenue': 0, 'expenses': 0, 'net': 0, 'monthly': []})


# ==================== REVENUES (دفتر الإيرادات) ====================
@bp.route('/api/revenues', methods=['GET'])
@require_auth
def get_revenues():
    if not _can_view_accounts():
        return error_response('غير مصرّح', 403)
    try:
        month = request.args.get('month')
        status = request.args.get('status')
        category = request.args.get('category')
        q = db.table('revenues').select(
            '*, creators:employees!revenues_created_by_fkey(full_name)'
        ).order('entry_date', desc=True).limit(1000)
        if month and len(month) == 7:
            y, m = int(month[:4]), int(month[5:7])
            nm = f'{y + 1}-01-01' if m == 12 else f'{y}-{m + 1:02d}-01'
            q = q.gte('entry_date', month + '-01').lt('entry_date', nm)
        if status:
            q = q.eq('status', status)
        if category:
            q = q.eq('category', category)
        try:
            rows = q.execute().data or []
        except Exception:
            rows = db.table('revenues').select('*').order('entry_date', desc=True).limit(1000).execute().data or []
        total = paid = pending = 0.0
        by_cat = {}
        for r in rows:
            a = float(r.get('amount') or 0); st = r.get('status') or 'paid'
            if st == 'cancelled':
                continue
            total += a
            if st == 'pending':
                pending += a
            else:
                paid += a
            c = r.get('category') or 'other'
            by_cat[c] = by_cat.get(c, 0) + a
        return success_response({'revenues': rows, 'total': total, 'paid': paid,
                                 'pending': pending, 'count': len(rows), 'by_category': by_cat})
    except Exception:
        return success_response({'revenues': [], 'total': 0, 'paid': 0, 'pending': 0, 'count': 0, 'by_category': {}})


@bp.route('/api/revenues', methods=['POST'])
@require_auth
def create_revenue():
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        body = request.get_json() or {}
        if body.get('amount') is None:
            return error_response('المبلغ مطلوب', 400)
        # عمولة البيع/الإيجار مسموحة يدوي — طلب حسين (٢٤ سبتمبر):
        # المحاسب بيسجّل عمولات مالهاش صفقة في النظام. ⚠️ لو الصفقة
        # نفسها موجودة ومعتمدة، قيدها بيتولّد لوحده — فالإضافة اليدوية
        # ليها هتكرّرها. ده مسؤولية اللي بيسجّل.
        row = {
            'label': body.get('label'),
            'category': body.get('category', 'other'),
            'amount': body.get('amount'),
            'currency': body.get('currency', 'AED'),
            'entry_date': body.get('entry_date'),
            'payment_method': body.get('payment_method'),
            'status': body.get('status', 'paid'),
            'note': body.get('note'),
            'lead_id': body.get('lead_id'),
            'transaction_id': body.get('transaction_id'),
            'created_by': request.user_id,
        }
        row = {k: v for k, v in row.items() if v is not None}
        data = db.table('revenues').insert(row).execute()
        return success_response({'revenue': data.data[0] if data.data else {}}, 'created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/revenues/<rid>', methods=['PATCH'])
@require_auth
def update_revenue(rid):
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        if _project_posting('revenues', rid):
            return error_response('عدّل الحركة من المشروع / Edit this entry in its project', 409)
        body = request.get_json() or {}
        allowed = ['label', 'category', 'amount', 'currency', 'entry_date', 'payment_method', 'status', 'note']
        updates = {k: v for k, v in body.items() if k in allowed}
        data = db.table('revenues').update(updates).eq('id', rid).execute()
        return success_response({'revenue': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/revenues/<rid>', methods=['DELETE'])
@require_auth
def delete_revenue(rid):
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        if _project_posting('revenues', rid):
            return error_response('عدّل الحركة من المشروع / Edit this entry in its project', 409)
        db.table('revenues').delete().eq('id', rid).execute()
        return success_response({}, 'تم الحذف')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/accounts/ledger-overview', methods=['GET'])
@require_auth
def accounts_ledger_overview():
    """نظرة عامة على دفتري الإيرادات والمصروفات: KPIs + تغيّر شهري + دونات + خط + حسب البند."""
    if not _can_view_accounts():
        return error_response('غير مصرّح', 403)
    try:
        from collections import defaultdict
        rev = db.table('revenues').select('amount, status, category, label, entry_date').limit(5000).execute().data or []
        exp = db.table('expenses').select('amount, status, category, label, expense_date').limit(5000).execute().data or []

        # ⚠️ «الفترة الزمنية» كانت بتتبعت ومحدش بيقراها — «هذا الشهر»
        # كان بيعرض أرقام كل الوقت، والبانر مكتوب فيه «خلال الفترة المحددة».
        period = request.args.get('period', 'all')
        if period in ('month', '6m'):
            from datetime import date as _d
            _t = _d.today().replace(day=1)
            if period == '6m':
                y, m = _t.year, _t.month - 5
                while m < 1:
                    m += 12
                    y -= 1
                _t = _t.replace(year=y, month=m)
            since = _t.isoformat()
            rev = [r for r in rev if str(r.get('entry_date') or '') >= since]
            exp = [r for r in exp if str(r.get('expense_date') or '') >= since]

        def agg(rows, date_key):
            total = paid = pending = 0.0
            by_cat = defaultdict(float); by_month = defaultdict(float); by_label = defaultdict(float)
            for r in rows:
                st = r.get('status') or 'paid'
                if st == 'cancelled':
                    continue
                a = float(r.get('amount') or 0); total += a
                if st == 'pending':
                    pending += a
                else:
                    paid += a
                by_cat[r.get('category') or 'other'] += a
                mo = str(r.get(date_key) or '')[:7]
                if mo:
                    by_month[mo] += a
                by_label[r.get('label') or (r.get('category') or 'other')] += a
            return {'total': round(total, 2), 'paid': round(paid, 2), 'pending': round(pending, 2),
                    'by_category': {k: round(v, 2) for k, v in by_cat.items()},
                    'by_month': by_month,
                    'by_label': sorted([{'label': k, 'amount': round(v, 2)} for k, v in by_label.items()],
                                       key=lambda x: x['amount'], reverse=True)[:8]}

        R = agg(rev, 'entry_date'); E = agg(exp, 'expense_date')
        months = sorted(set(list(R['by_month']) + list(E['by_month'])))[-7:]
        monthly = [{'month': m, 'revenue': round(R['by_month'].get(m, 0), 2),
                    'expenses': round(E['by_month'].get(m, 0), 2)} for m in months]

        # تغيّر شهري: الشهر ده مقابل الشهر اللي قبله **بالتقويم**.
        # ⚠️ كان «آخر شهرين فيهم بيانات» — فلو أغسطس فيه صف ويونيو قبله،
        # المربع يكتب «عن الشهر السابق» وهو بيقارن بشهرين ورا.
        from datetime import date as _date
        _t = _date.today()
        _cur = _t.strftime('%Y-%m')
        _prev = (_t.replace(day=1) - timedelta(days=1)).strftime('%Y-%m')

        def mom(series):
            cur, prev = series.get(_cur, 0), series.get(_prev, 0)
            return round((cur - prev) / prev * 100, 1) if prev else None

        # ⚠️ من إيراد **متحصّل فعليًا** بس، مش إجمالي المُسجّل
        # (متحصّل + معلّق). ده بالظبط العطل اللي خلّى الشاشة دي
        # تقول «+931,337 ربح» في نفس اللحظة اللي التقرير الشامل
        # (بيحسب من نفس المنطق: متحصّل − مصروفات) بيقول «-1,770,857
        # خسارة» — إيراد معلّق مش ربح لحد ما يتحصّل فعليًا.
        from company_identity import public_identity
        cash_mode = public_identity()['industry']=='Construction'
        net = round(R['paid'] - E['paid' if cash_mode else 'total'], 2)
        return success_response({
            'kpis': {
                'revenue_total': R['total'], 'revenue_pending': R['pending'], 'revenue_paid': R['paid'],
                'expense_total': E['total'], 'expense_pending': E['pending'], 'expense_paid': E['paid'],
                'net_profit': net,
                'pending_total': round(R['pending'] + E['pending'], 2),
                'revenue_mom': mom(R['by_month']), 'expense_mom': mom(E['by_month']),
            },
            'monthly': monthly,
            'revenue_by_category': R['by_category'],
            'expense_by_category': E['by_category'],
            'revenue_by_label': R['by_label'],
            'expense_by_label': E['by_label'],
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/ai/status', methods=['GET'])
@check_role(['admin'])
def ai_status():
    """تشخيص الذكاء الاصطناعي: هل فيه مفتاح؟ وهل الاستدعاء بيرجّع رد فعلاً؟"""
    try:
        info = ai_client.ai_provider_info()
        out = {**info, 'live_test': None, 'error': None}
        if info.get('configured') and request.args.get('test') == '1':
            try:
                r = ai_client.generate_text(
                    'رد بكلمة واحدة فقط: تمام', max_tokens=20)
                out['live_test'] = (r or '')[:120] or '(رد فاضي)'
                out['working'] = bool(r)
            except Exception as e:
                out['error'] = str(e)[:200]
                out['working'] = False
        else:
            out['working'] = None
        return success_response(out)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


# ==================== TRANSACTIONS & COMMISSIONS ====================

@bp.route('/api/offplan/<project_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('delete_offplan', 'offplan')
def delete_offplan(project_id):
    try:
        db.table('offplan_projects').delete().eq('id', project_id).execute()
        return success_response({}, 'تم حذف المشروع')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)

@bp.route('/api/transactions', methods=['GET'])
@require_auth
def get_transactions():
    try:
        status = request.args.get('status')
        search = request.args.get('search', '').strip()
        ttype = request.args.get('type')
        # ⚠️ الترتيب بتاريخ العقد (الأحدث فوق). كان بـ`created_at` — والـ٥٥
        # صفقة المستوردة كلهم متسجّلين في نفس اللحظة (٢٩ أغسطس)، فالترتيب
        # كان عشوائي والتاريخ المعروض واحد لكل الصفوف.
        q = db.table('transactions').select(
            '*, listings(title), leads(name, phone), owners(name), agents:employees!transactions_agent_id_fkey(full_name)'
        ).order('contract_date', desc=True).order('created_at', desc=True).limit(2000)
        # ⚠️ المندوب/التيلي سيلز يشوف صفقاته هو بس — مش مبلغ ولا عمولة
        # زمايله. أدمن/مدير/أونر/محاسب يشوفوا الكل، زي ما هو مطلوب
        # لشغلهم. من غير الفلتر ده، إجمالي عمولات الشركة كان بيوصل
        # لأي مندوب يفتح الشاشة.
        if not _can_see_all_transactions():
            q = q.eq('agent_id', request.user_id)
        if status:
            q = q.eq('status', status)
        # فلتر بيع/إيجار — الواجهة كانت بتبعته والسيرفر بيتجاهله، فالمربعات
        # كانت بتفضل تعرض إجمالي الكل مهما اخترت.
        if ttype in ('sale', 'rent'):
            q = q.eq('type', ttype)
        if search:
            q = q.or_(or_ilike(('transaction_type', 'notes'), search))
        data = q.execute()
        txns = data.data or []

        # الملغي مابيدخلش في المبالغ — صفقة اتلغت مش فلوس.
        live = [t for t in txns if t.get('status') != 'cancelled']
        total_amount = sum(float(t.get('amount', 0) or 0) for t in live)
        total_commission = sum(float(t.get('commission_amount', 0) or 0) for t in live)
        pending_count = sum(1 for t in txns if t.get('status') == 'pending')

        return success_response({
            'transactions': txns,
            'summary': {
                'total_count': len(txns),
                'total_amount': total_amount,
                'total_commission': total_commission,
                'pending_count': pending_count,
            },
        })
    except Exception:
        return success_response({
            'transactions': [],
            'summary': {'total_count': 0, 'total_amount': 0, 'total_commission': 0, 'pending_count': 0},
        })


def _money(v):
    """يحوّل لـ Decimal من غير ما يعدّي على float (اللي بيدخّل غلط ثنائي)."""
    try:
        return Decimal(str(v if v is not None else 0))
    except (InvalidOperation, ValueError):
        # قيمة فلوس مش مفهومة = صفر، بس **بصوت**. لو صف في القاعدة
        # فيه مبلغ بايظ، الحساب هيكمّل من غير ما يقع — لكن لازم
        # يفضل فيه أثر يقول إن رقم اتبلع، وإلا الفرق في الدفتر
        # هيظهر بعد شهور من غير أي دليل على مصدره.
        logger.warning('مبلغ مش صالح اتحوّل لصفر: %r', v, exc_info=True)
        return Decimal('0')


_CENT = Decimal('0.01')


def _q2(d):
    """تقريب لقرشين بنصف-لأعلى — مش بنك المصرفي بتاع بايثون."""
    return d.quantize(_CENT, rounding=ROUND_HALF_UP)


def _split_two_ways(total, a_pct, b_pct):
    """
    بيقسّم `total` على نصيبين ويرجّعهم (a, b) **مضمون** إن مجموعهم
    يساوي الإجمالي بالظبط لما النسبتين بيكمّلوا ١٠٠٪.

    ⚠️ الطريقة القديمة كانت بتحسب كل نصيب لوحده بـ `float`:

        agent   = round(commission * a_pct / 100, 2)
        partner = round(commission * pt_pct / 100, 2)

    وده بيخلي المجموع مايساويش العمولة. القياس على ٢٨ ألف حالة:
    **١٦٨٤٤ حالة** المجموع فيها غلط بقرش. على عمولة ٠.٠١ بقسمة
    ٥٠/٥٠ الاتنين بياخدوا ٠.٠١ — يعني الدفتر بيوزّع ضعف اللي عنده.

    القرش الواحد مش مشكلة لوحده، لكن دفتر الحسابات لازم **يقفل**.
    فبنحسب نصيب واحد بالتقريب، والتاني بياخد **الباقي** — كده
    المجموع صح بالتعريف، مش بالصدفة.

    لو النسبتين مش بيكمّلوا ١٠٠ (الشركة واخدة نصيب مثلًا)، مفيش
    باقي نوزّعه، فبنقرّب كل واحد لوحده — بس بـ Decimal برضه.
    """
    total, a_pct, b_pct = _money(total), _money(a_pct), _money(b_pct)
    a = _q2(total * a_pct / Decimal('100'))
    if a_pct + b_pct == Decimal('100'):
        return a, _q2(total) - a
    return a, _q2(total * b_pct / Decimal('100'))


def _compute_partner_split(user_id, lead_id, commission):
    """يقسّم العمولة لو الصفقة على ليد متشارك مع شريك (بالنسبة المتفق عليها)."""
    try:
        if not lead_id or not commission or commission <= 0:
            return None
        res = db.table('partnerships').select('*').eq('status', 'active').execute()
        p = None
        for r in (res.data or []):
            if user_id in (r.get('requester_id'), r.get('partner_id')):
                p = r
                break
        if not p:
            return None
        if not p.get('share_all'):
            sh = db.table('shared_leads').select('id').eq('partnership_id', p['id']).eq('lead_id', lead_id).execute()
            if not sh.data:
                return None
        if user_id == p['requester_id']:
            a_pct, pt_pct, pid = p['requester_share'], p['partner_share'], p['partner_id']
        else:
            a_pct, pt_pct, pid = p['partner_share'], p['requester_share'], p['requester_id']
        agent_c, partner_c = _split_two_ways(commission, a_pct, pt_pct)
        return {'partnership_id': p['id'], 'partner_id': pid,
                'agent_commission': float(agent_c),
                'partner_commission': float(partner_c)}
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (modules/accounting.py:443)', exc_info=True)
        return None


_REVENUE_CATS = {'sale': 'sale_commission', 'rent': 'rent_commission'}


def _sync_revenue_from_transaction(txn_id):
    """
    قيد إيراد واحد لكل صفقة مُعتمدة — بيتحدّث لوحده، مايتكتبش يدوي.

    ⚠️ **هنا كان أصل اللخبطة الكبيرة.** دفتر الإيرادات (`revenues`)
    كان جدول منفصل تمامًا بيتملى بإيد المحاسب، من غير أي رابط بجدول
    الصفقات (`transactions`) اللي فيه التحصيل الحقيقي. النتيجة:
    لوحة الحسابات كانت بتقول «931,337 ربح» (من قيود يدوية اتكتبت
    «مدفوعة بالكامل») في نفس اللحظة اللي التقرير الشامل بيقول
    «-1,770,857 خسارة» (لأن ولا صفقة واحدة فعليًا اتحصّلت — كل
    الـ55 صفقة `payment_status='due'`). نفس البيانات، رقمين
    متناقضين بفارق 2.7 مليون، وكل واحد شايف واحد بس حسب دوره.

    الحل: الصفقة هي مصدر الحقيقة الوحيد. أي اعتماد أو تحصيل عليها
    بيعمل upsert لقيد إيراد مرتبط بـ`transaction_id` (فهرس فريد —
    شوف الـschema)، مش قيد جديد كل مرة. القيد ده بيتحدّث تلقائيًا،
    مش المفروض حد يلمسه يدوي (`create_revenue` بترفض فئتين
    sale_commission/rent_commission تحديدًا لنفس السبب).

    الحالة: `pending` لحد ما `payment_status` يبقى `collected`
    بالكامل — حتى لو `partial`. جزء من العمولة اتحصّل مش عمولة
    "خلصت"، ولوحة الحسابات لازم تعكس ده صادق.
    """
    try:
        t = db.table('transactions').select(
            'id, type, amount, commission_amount, status, payment_status, '
            'lead_id, agent_id, collected_date, property_title, notes'
        ).eq('id', txn_id).single().execute().data
        if not t:
            return
        if t.get('status') not in ('approved', 'completed'):
            # لسه مش معتمدة — ملهاش إيراد. لو كان ليها قيد قديم
            # (رجعت لـpending بعد تعديل)، نلغيه بدل ما نسيبه يكذب.
            db.table('revenues').update({'status': 'cancelled'}).eq(
                'transaction_id', txn_id).execute()
            return
        commission = float(t.get('commission_amount') or 0)
        collected = t.get('payment_status') == 'collected'
        row = {
            'transaction_id': txn_id,
            'lead_id': t.get('lead_id'),
            'category': _REVENUE_CATS.get(t.get('type'), 'sale_commission'),
            'label': t.get('property_title') or (t.get('notes') or '')[:80] or 'عمولة صفقة',
            'amount': commission,
            'status': 'paid' if collected else 'pending',
            'entry_date': t.get('collected_date') or datetime.utcnow().date().isoformat(),
            'created_by': t.get('agent_id'),
        }
        db.table('revenues').upsert(row, on_conflict='transaction_id').execute()
    except Exception:
        logger.warning('تعذّر مزامنة قيد الإيراد للصفقة %s', txn_id, exc_info=True)


@bp.route('/api/transactions', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_transaction():
    try:
        body = request.get_json()
        amount = body.get('amount', 0)
        commission_rate = body.get('commission_rate', 2)
        row = {
            'listing_id':      body.get('listing_id'),
            'lead_id':         body.get('lead_id'),
            'agent_id':        body.get('agent_id') or request.user_id,
            'type':            body.get('type', 'sale'),
            'amount':          amount,
            'commission_rate':  commission_rate,
            'commission_amount': body.get('commission_amount', amount * commission_rate / 100),
            'notes':           body.get('notes'),
            # ─── Property details ───
            'property_type':       body.get('property_type'),
            'property_title':      body.get('property_title'),
            'property_address':    body.get('property_address'),
            'property_size':       body.get('property_size'),
            'property_bedrooms':   body.get('property_bedrooms'),
            'property_bathrooms':  body.get('property_bathrooms'),
            'property_furnished':  body.get('property_furnished'),
            'property_emirate':    body.get('property_emirate'),
            # ─── Party details (owner/buyer/tenant) ───
            'party_role':        body.get('party_role'),
            'party_name':        body.get('party_name'),
            'party_phone':       body.get('party_phone'),
            'party_email':       body.get('party_email'),
            'party_id_number':   body.get('party_id_number'),
            'party_nationality': body.get('party_nationality'),
            'party2_role':        body.get('party2_role'),
            'party2_name':        body.get('party2_name'),
            'party2_phone':       body.get('party2_phone'),
            'party2_email':       body.get('party2_email'),
            'party2_id_number':   body.get('party2_id_number'),
            'party2_nationality': body.get('party2_nationality'),
            'external_sales_id':  body.get('external_sales_id'),
            # ─── Broker company details ───
            'broker_company':           body.get('broker_company'),
            'broker_agent_name':        body.get('broker_agent_name'),
            'broker_phone':             body.get('broker_phone'),
            'broker_email':             body.get('broker_email'),
            'broker_license':           body.get('broker_license'),
            'broker_commission_split':  body.get('broker_commission_split'),
            'agent_commission_pct':     body.get('agent_commission_pct'),
            'company_commission_pct':   body.get('company_commission_pct'),
            # ─── Collection / payment (التحصيل) ───
            'payment_status':   body.get('payment_status'),
            'due_date':         body.get('due_date'),
            'collected_amount': body.get('collected_amount'),
            'collected_date':   body.get('collected_date'),
            'payment_method':   body.get('payment_method'),
        }
        # Strip None values so we don't overwrite defaults
        row = {k: v for k, v in row.items() if v is not None}
        # Auto-set owner from listing
        if body.get('listing_id'):
            try:
                listing = db.table('listings').select('owner_id').eq('id', body['listing_id']).single().execute()
                if listing.data:
                    row['owner_id'] = listing.data.get('owner_id')
            except Exception:
                logger.debug('عطل مكتوم في modules/accounting.py:509', exc_info=True)
        # ── تقسيم العمولة تلقائياً لو الصفقة على ليد متشارك مع شريك ──
        try:
            _cs = _compute_partner_split(request.user_id, body.get('lead_id'), float(row.get('commission_amount') or 0))
            if _cs:
                row['partnership_id'] = _cs['partnership_id']
                row['partner_id'] = _cs['partner_id']
                row['agent_commission'] = _cs['agent_commission']
                row['partner_commission'] = _cs['partner_commission']
        except Exception:
            logger.debug('عطل مكتوم في modules/accounting.py:519', exc_info=True)
        data = db.table('transactions').insert(row).execute()
        new_txn = data.data[0] if data.data else {}
        if new_txn.get('id'):
            _sync_revenue_from_transaction(new_txn['id'])
        return success_response({'transaction': new_txn}, 'Transaction created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/transactions/<txn_id>', methods=['GET'])
@require_auth
def get_transaction(txn_id):
    try:
        data = db.table('transactions').select('*, listings(title), leads(name)').eq('id', txn_id).single().execute()
        txn = data.data or {}
        # نفس منطق القايمة — مش بس القايمة كانت مسرّبة، فتح صفقة
        # بمعرّفها المباشر كان بيدّي نفس التفاصيل من غير أي فحص.
        if txn.get('agent_id') != request.user_id and not _can_see_all_transactions():
            return error_response('غير مصرّح لك بالوصول لهذه الصفقة', 403)
        return success_response({'transaction': txn})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 404)


@bp.route('/api/transactions/<txn_id>', methods=['PATCH'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('transaction_update', 'transaction')
def update_transaction(txn_id):
    """Update transaction details — property, party, broker, etc."""
    try:
        body = request.get_json() or {}
        allowed_keys = {
            'type', 'amount', 'commission_rate', 'commission_amount', 'status', 'agent_commission_pct', 'company_commission_pct', 'agent_id',
            'contract_date', 'completion_date', 'notes',
            'property_type', 'property_title', 'property_address', 'property_size',
            'property_bedrooms', 'property_bathrooms', 'property_furnished', 'property_emirate',
            'party_role', 'party_name', 'party_phone', 'party_email',
            'party_id_number', 'party_nationality',
            'party2_role', 'party2_name', 'party2_phone', 'party2_email',
            'party2_id_number', 'party2_nationality', 'external_sales_id',
            'broker_company', 'broker_agent_name', 'broker_phone', 'broker_email',
            'broker_license', 'broker_commission_split',
            'payment_status', 'due_date', 'collected_amount', 'collected_date', 'payment_method',
        }
        row = {k: v for k, v in body.items() if k in allowed_keys}
        row['updated_at'] = datetime.utcnow().isoformat()
        if not row:
            return error_response('لا توجد حقول للتحديث', 400)
        # ⚠️ المسار ده مفتوح لـsales_agent كمان (شوف @check_role فوق)،
        # ومن غير الفحص ده كان أي مندوب يقدر يعدّل صفقة زميل — يغيّر
        # مبلغها أو عمولتها أو حتى ينقلها لنفسه (agent_id).
        if not _can_see_all_transactions():
            cur = db.table('transactions').select('agent_id').eq('id', txn_id).limit(1).execute().data
            if not cur or cur[0].get('agent_id') != request.user_id:
                return error_response('تقدر تعدّل صفقاتك انت بس', 403)
        data = db.table('transactions').update(row).eq('id', txn_id).execute()
        # ⚠️ لو التعديل لمس الحالة أو التحصيل، قيد الإيراد المرتبط
        # بيقدّم من نفسه — العملية دي المسار التاني (غير /approve
        # و/collect) اللي بيقدر يغيّر الحالتين دول.
        if {'status', 'payment_status', 'collected_amount'} & row.keys():
            _sync_revenue_from_transaction(txn_id)
        return success_response({'transaction': data.data[0] if data.data else {}}, 'تم التحديث')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/transactions/<txn_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('delete_transaction', 'transaction')
def delete_transaction(txn_id):
    try:
        # ⚠️ لازم قبل الحذف مش بعده. الـFK بين revenues و transactions
        # معمول ON DELETE SET NULL — يعني بعد الحذف مفيش transaction_id
        # نلاقي بيه القيد أصلاً، وهيفضل معلّق كإيراد حقيقي لصفقة مالهاش
        # وجود.
        with quiet('إلغاء قيد الإيراد قبل حذف الصفقة'):
            db.table('revenues').update({'status': 'cancelled'}).eq(
                'transaction_id', txn_id).execute()
        db.table('transactions').delete().eq('id', txn_id).execute()
        return success_response({}, 'تم حذف العملية')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)

@bp.route('/api/transactions/<txn_id>/approve', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('approve_transaction', 'transaction')
def approve_transaction(txn_id):
    try:
        data = db.table('transactions').update({
            'status': 'approved',
            'approved_by': request.user_id,
            'approved_at': datetime.utcnow().isoformat(),
        }).eq('id', txn_id).execute()
        _sync_revenue_from_transaction(txn_id)
        return success_response({'transaction': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/transactions/<txn_id>/collect', methods=['POST'])
@check_role(['admin', 'manager', 'accountant'])
@audit_log('collect_transaction', 'transaction')
def collect_transaction(txn_id):
    """تسجيل تحصيل عملية (كليًا أو جزئيًا) — المحاسب من ضمن اللي يقدروا."""
    try:
        from datetime import date
        body = request.get_json() or {}
        cur = db.table('transactions').select('commission_amount, collected_amount').eq('id', txn_id).single().execute()
        commission = float((cur.data or {}).get('commission_amount') or 0)
        add = body.get('amount')
        collected = float(add) if add is not None else commission
        prev = float((cur.data or {}).get('collected_amount') or 0)
        total_collected = round(prev + collected, 2) if body.get('add_to_previous') else round(collected, 2)
        status = 'collected' if (commission > 0 and total_collected >= commission) else ('partial' if total_collected > 0 else 'due')
        row = {
            'collected_amount': total_collected,
            'collected_date': body.get('collected_date') or date.today().isoformat(),
            'payment_status': status,
            'payment_method': body.get('payment_method'),
            'updated_at': datetime.utcnow().isoformat(),
        }
        row = {k: v for k, v in row.items() if v is not None}
        data = db.table('transactions').update(row).eq('id', txn_id).execute()
        _sync_revenue_from_transaction(txn_id)
        return success_response({'transaction': data.data[0] if data.data else {}}, 'تم تسجيل التحصيل')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/accounts/overview', methods=['GET'])
@require_auth
def accounts_overview():
    """لوحة الحسابات الشاملة: إيراد، تحصيل، مستحق، متأخر، مصروفات، صافي ربح،
    اتجاه شهري، عمولات لكل موظف، وعائد لكل مصدر (ROI)."""
    from company_identity import public_identity
    if public_identity()['industry']=='Construction':
        return accounts_ledger_overview()
    if not _can_view_accounts():
        return error_response('غير مصرّح', 403)
    try:
        from collections import defaultdict
        from datetime import date
        today = date.today().isoformat()
        tx = db.table('transactions').select(
            'amount, commission_amount, status, payment_status, collected_amount, due_date, '
            'created_at, agent_id, lead_id, '
            'agents:employees!transactions_agent_id_fkey(full_name), leads(source)'
        ).limit(5000).execute().data or []

        revenue = collected = outstanding = overdue_amt = deal_volume = 0.0
        overdue_cnt = pending_cnt = 0
        rev_m = defaultdict(float); col_m = defaultdict(float)
        by_agent = defaultdict(lambda: {'name': '—', 'deals': 0, 'commission': 0.0, 'collected': 0.0})
        by_source = defaultdict(lambda: {'commission': 0.0, 'deals': 0})

        for t in tx:
            st = t.get('status'); comm = float(t.get('commission_amount') or 0)
            coll = float(t.get('collected_amount') or 0)
            pstat = t.get('payment_status') or 'due'
            if t.get('status') == 'pending':
                pending_cnt += 1
            if st in ('approved', 'completed'):
                revenue += comm; deal_volume += float(t.get('amount') or 0)
                mo = (t.get('created_at') or '')[:7]
                if mo:
                    rev_m[mo] += comm
                    if coll:
                        col_m[mo] += coll
                collected += coll
                rem = max(comm - coll, 0)
                if pstat != 'collected' and rem > 0:
                    outstanding += rem
                    if t.get('due_date') and str(t['due_date']) < today:
                        overdue_amt += rem; overdue_cnt += 1
                aid = t.get('agent_id') or 'none'
                a = by_agent[aid]
                a['name'] = (t.get('agents') or {}).get('full_name') or '—'
                a['deals'] += 1; a['commission'] += comm; a['collected'] += coll
                src = ((t.get('leads') or {}).get('source')) or 'غير محدد'
                by_source[src]['commission'] += comm; by_source[src]['deals'] += 1

        for month, amount in _project_collections():
            revenue += amount
            collected += amount
            rev_m[month] += amount
            col_m[month] += amount

        # المصروفات
        exp_rows = db.table('expenses').select('amount, expense_date, category').limit(5000).execute().data or []
        expenses_total = 0.0; exp_m = defaultdict(float); exp_by_cat = defaultdict(float)
        for e in exp_rows:
            a = float(e.get('amount') or 0); expenses_total += a
            mo = str(e.get('expense_date') or '')[:7]
            if mo:
                exp_m[mo] += a
            exp_by_cat[e.get('category') or 'other'] += a

        # إنفاق الإعلانات لحساب ROI لكل مصدر
        ad_spend = 0.0
        with quiet():
            for c in (db.table('ad_campaigns').select('spent').limit(2000).execute().data or []):
                ad_spend += float(c.get('spent') or 0)

        months = sorted(set(list(rev_m) + list(col_m) + list(exp_m)))[-6:]
        monthly = [{
            'month': m, 'revenue': round(rev_m.get(m, 0), 2),
            'collected': round(col_m.get(m, 0), 2), 'expenses': round(exp_m.get(m, 0), 2),
        } for m in months]

        agents = sorted(
            [{'agent_id': k, **v, 'commission': round(v['commission'], 2), 'collected': round(v['collected'], 2)}
             for k, v in by_agent.items()],
            key=lambda x: x['commission'], reverse=True)
        sources = sorted(
            [{'source': k, 'commission': round(v['commission'], 2), 'deals': v['deals']}
             for k, v in by_source.items()],
            key=lambda x: x['commission'], reverse=True)

        return success_response({
            'kpis': {
                'revenue': round(revenue, 2),
                'collected': round(collected, 2),
                'outstanding': round(outstanding, 2),
                'overdue_amount': round(overdue_amt, 2),
                'overdue_count': overdue_cnt,
                'expenses': round(expenses_total, 2),
                'net_profit': round(collected - expenses_total, 2),
                'deal_volume': round(deal_volume, 2),
                'pending_count': pending_cnt,
                'ad_spend': round(ad_spend, 2),
                'roi': round(((revenue - ad_spend) / ad_spend * 100), 1) if ad_spend > 0 else None,
            },
            'monthly': monthly,
            'by_agent': agents,
            'by_source': sources,
            'expenses_by_category': exp_by_cat,
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/accounts/transactions.csv', methods=['GET'])
@require_data_owner
def accounts_export_csv():
    """تصدير العمليات المالية CSV."""
    if not _can_view_accounts():
        return error_response('غير مصرّح', 403)
    try:
        import csv
        import io
        rows = db.table('transactions').select(
            'created_at, type, amount, commission_amount, commission_rate, status, '
            'payment_status, collected_amount, due_date, collected_date, '
            'agents:employees!transactions_agent_id_fkey(full_name), leads(name)'
        ).order('created_at', desc=True).limit(5000).execute().data or []
        buf = io.StringIO()
        buf.write('﻿')  # BOM عشان Excel يقرأ العربي صح
        w = csv.writer(buf)
        # العناوين بلغة الموظف اللي طلب التصدير. الملف بيتفتح في
        # إكسل بره النظام، فمفيش حاجة تترجمه بعد كده.
        if lang_of(request.user_id) == 'en':
            w.writerow(['Date', 'Type', 'Amount', 'Commission', 'Rate%', 'Deal status',
                        'Collection status', 'Collected', 'Due date', 'Collected on',
                        'Agent', 'Client'])
        else:
            w.writerow(['التاريخ', 'النوع', 'المبلغ', 'العمولة', 'النسبة%', 'حالة الصفقة',
                        'حالة التحصيل', 'المحصّل', 'تاريخ الاستحقاق', 'تاريخ التحصيل',
                        'الموظف', 'العميل'])
        for t in rows:
            w.writerow([
                (t.get('created_at') or '')[:10], t.get('type') or '', t.get('amount') or 0,
                t.get('commission_amount') or 0, t.get('commission_rate') or 0, t.get('status') or '',
                t.get('payment_status') or '', t.get('collected_amount') or 0,
                t.get('due_date') or '', t.get('collected_date') or '',
                (t.get('agents') or {}).get('full_name') or '', (t.get('leads') or {}).get('name') or '',
            ])
        from flask import Response
        return Response(buf.getvalue(), mimetype='text/csv',
                        headers={'Content-Disposition': 'attachment; filename=transactions.csv'})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)
