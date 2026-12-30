"""
modules/accounting.py — اتفصلت من app.py.

الأقسام المنقولة:
  • EXPENSES & ACCOUNTING (hussein only)
  • REVENUES (دفتر الإيرادات)
  • TRANSACTIONS & COMMISSIONS

مفيش أي تغيير في السلوك — نفس المسارات ونفس الردود.
"""

import hashlib
import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from uuid import UUID

from flask import Blueprint, request

import ai_client
import transaction_finance as finance
from report_dates import dubai_date, dubai_today
from transaction_finance import collected, contract_day, iter_rows, money, payments, recognized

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


def _unavailable(operation, exc):
    logger.error('Accounting %s failed (%s)', operation, type(exc).__name__)
    return error_response('تعذّر تنفيذ العملية المالية، حاول مرة أخرى', 503)


def _public(row):
    data = {k: v for k, v in row.items() if k not in ('request_signature', 'request_key', 'request_actor')}
    if 'collection_history' in data:
        data['collection_history'] = [{'date': p.get('date'), 'amount': p.get('amount')}
                                      for p in data['collection_history'] or []]
    return data


def _validate_manual(row):
    if not row or row.get('status', 'paid') not in ('pending', 'paid', 'cancelled'):
        raise ValueError('Invalid ledger entry')
    if 'amount' in row:
        amount = money(row['amount'])
        if amount <= 0:
            raise ValueError('Invalid amount')
        row['amount'] = float(amount)
    for key in ('entry_date', 'expense_date'):
        if key in row:
            row[key] = date.fromisoformat(row[key]).isoformat()
    _check_refs(row)


def _manual_create(table, field, row, body):
    _validate_manual(row)
    row.setdefault('expense_date' if table == 'expenses' else 'entry_date', dubai_today().isoformat())
    return _create_once(table, field, row, body)


def _linked_revenue(rid):
    if rid.startswith('txn-'):
        return True
    rows = db.table('revenues').select('transaction_id,reversed_transaction_id').eq('id', rid).limit(1).execute().data
    return bool(rows and (rows[0].get('transaction_id') or rows[0].get('reversed_transaction_id')))


def _ledger_list(expenses):
    kind = 'expenses' if expenses else 'revenues'
    date_key = 'expense_date' if expenses else 'entry_date'
    month = request.args.get('month')
    try:
        rows = (finance.expense_rows if expenses else finance.revenue_rows)(db, creators=True)
        rows = [
            r for r in rows
            if (not month or str(r.get(date_key))[:7] == month)
            and all(not request.args.get(k) or r.get(k) == request.args[k]
                    for k in ('category', 'status', 'payment_method'))
        ]
        rows.sort(key=lambda r: str(r.get(date_key) or ''), reverse=True)
        totals = finance.ledger_totals(rows, expenses=expenses)
        return success_response({kind: [_public(r) for r in rows], 'count': len(rows),
                                 'can_write': expenses or _is_accountant(),
                                 **{k: totals[k] for k in ('total', 'paid', 'pending', 'by_category')}})
    except Exception as exc:
        return _unavailable(kind, exc)


@bp.route('/api/expenses', methods=['GET'])
@require_auth
def get_expenses():
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    return _ledger_list(True)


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
        return _manual_create('expenses', 'expense', row, body)
    except (ValueError, TypeError):
        return error_response('راجع بيانات القيد', 400)
    except Exception as exc:
        return _unavailable('create expense', exc)


@bp.route('/api/expenses/<eid>', methods=['PATCH'])
@require_auth
def update_expense(eid):
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        body = request.get_json() or {}
        allowed = ['label', 'category', 'amount', 'currency', 'expense_date', 'payment_method', 'status', 'note', 'employee_id']
        updates = {k: v for k, v in body.items() if k in allowed}
        _validate_manual(updates)
        data = db.table('expenses').update(updates).eq('id', eid).execute()
        return success_response({'expense': _public(data.data[0])}) if data.data else error_response('القيد غير موجود', 404)
    except (ValueError, TypeError):
        return error_response('راجع بيانات القيد', 400)
    except Exception as exc:
        return _unavailable('update expense', exc)


@bp.route('/api/expenses/<eid>', methods=['DELETE'])
@require_auth
def delete_expense(eid):
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        db.table('expenses').delete().eq('id', eid).execute()
        return success_response({}, 'تم الحذف')
    except Exception as exc:
        return _unavailable('delete expense', exc)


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
        rev = finance.ledger_totals(finance.revenue_rows(db))
        exp = finance.ledger_totals(finance.expense_rows(db), expenses=True)
        return success_response({
            'revenue': rev['total'], 'collected': rev['paid'], 'expenses': exp['total'],
            'net': round(rev['paid'] - exp['total'], 2),
            'monthly': finance.ledger_months(rev, exp, 6),
        })
    except Exception as exc:
        return _unavailable('summary', exc)


@bp.route('/api/revenues', methods=['GET'])
@require_auth
def get_revenues():
    from modules.report_rows import ReportRowsChanged, read_revenue_page

    if not _can_view_accounts():
        return error_response('غير مصرّح', 403)
    try:
        page = int(request.args.get('page', 1))
        size = min(1000, int(request.args.get('per_page', 1000)))
        if page < 1 or size < 1:
            raise ValueError
    except ValueError:
        return error_response('Invalid revenue pagination', 400)
    month = request.args.get('month')
    status = request.args.get('status')
    category = request.args.get('category')
    start = (page - 1) * size
    if month:
        try:
            first = datetime.strptime(month, '%Y-%m')
        except ValueError:
            return error_response('Invalid revenue month', 400)
        if first.year == 9999 and first.month == 12:
            return error_response('Invalid revenue month', 400)
        next_month = first.replace(year=first.year + (first.month == 12), month=first.month % 12 + 1)

    if not any(k in request.args for k in ('page', 'per_page', 'expected_revision')):
        return _ledger_list(False)

    def query(fields):
        q = db.table('revenues').select(fields, count='exact').order('entry_date', desc=True)
        if month:
            q = q.gte('entry_date', first.date().isoformat()).lt('entry_date', next_month.date().isoformat())
        if status:
            q = q.eq('status', status)
        if request.args.get('payment_method'):
            q = q.eq('payment_method', request.args['payment_method'])
        if category:
            q = q.eq('category', category)
        return q

    def summarize(fields):
        def project(ledger):
            # Project linked deals once, including old rows missing a ledger entry.
            # Apply the same filters to synthesized rows as to the underlying query.
            rows = finance.revenue_rows(db, ledger=ledger)
            for item in sorted(rows, key=lambda r: str(r.get('entry_date') or ''), reverse=True):
                if month and str(item.get('entry_date'))[:7] != first.date().isoformat()[:7]:
                    continue
                if all(not request.args.get(k) or item.get(k) == request.args[k]
                       for k in ('category', 'status', 'payment_method')):
                    yield _public(item)

        total = paid = pending = Decimal(0)
        by_cat = {}

        def accumulate(r):
            nonlocal total, paid, pending
            st = r.get('status') or 'paid'
            if st == 'cancelled':
                return
            amount = Decimal(str(r.get('amount') or 0))
            total += amount
            received = finance.paid_revenue(r)
            paid += received
            pending += amount - received
            key = r.get('category') or 'other'
            by_cat[key] = by_cat.get(key, Decimal(0)) + amount

        rows, count, revision = read_revenue_page(
            lambda: query(fields), start, size, accumulate=accumulate,
            expected_revision=request.args.get('expected_revision'), project=project,
        )
        return success_response({'revenues': rows, 'total': float(total), 'paid': float(paid),
                                 'revision': revision, 'can_write': _is_accountant(),
                                 'pending': float(pending), 'count': count, 'page': page, 'per_page': size,
                                 'by_category': {k: float(v) for k, v in by_cat.items()}})

    try:
        try:
            return summarize('*, creators:employees!revenues_created_by_fkey(full_name)')
        except Exception as exc:
            # Older schemas may lack this optional join. Keep all filters on retry.
            if getattr(exc, 'code', None) != 'PGRST200':
                raise
            return summarize('*')
    except ReportRowsChanged:
        return error_response('Revenue list changed. Reload from the first page.', 409)
    except Exception:
        logger.warning('Incomplete revenue query', exc_info=True)
        return error_response('Revenue query unavailable', 503)


@bp.route('/api/revenues', methods=['POST'])
@require_auth
def create_revenue():
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        body = request.get_json() or {}
        if body.get('amount') is None:
            return error_response('المبلغ مطلوب', 400)
        if body.get('transaction_id'):
            return error_response('قيد الصفقة بيتسجّل تلقائيًا', 409)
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
            'created_by': request.user_id,
        }
        row = {k: v for k, v in row.items() if v is not None}
        return _manual_create('revenues', 'revenue', row, body)
    except (ValueError, TypeError):
        return error_response('راجع بيانات القيد', 400)
    except Exception as exc:
        return _unavailable('create revenue', exc)


@bp.route('/api/revenues/<rid>', methods=['PATCH'])
@require_auth
def update_revenue(rid):
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        body = request.get_json() or {}
        allowed = ['label', 'category', 'amount', 'currency', 'entry_date', 'payment_method', 'status', 'note']
        updates = {k: v for k, v in body.items() if k in allowed}
        _validate_manual(updates)
        if body.get('transaction_id') or _linked_revenue(rid):
            return error_response('عدّل القيد من الصفقة المرتبطة', 409)
        result = db.table('revenues').update(updates).eq('id', rid).is_(
            'transaction_id', 'null').is_('reversed_transaction_id', 'null').execute()
        return success_response({'revenue': _public(result.data[0])}) if result.data else error_response('القيد غير موجود', 404)
    except (ValueError, TypeError):
        return error_response('راجع بيانات القيد', 400)
    except Exception as exc:
        return _unavailable('update revenue', exc)


@bp.route('/api/revenues/<rid>', methods=['DELETE'])
@require_auth
def delete_revenue(rid):
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        if _linked_revenue(rid):
            return error_response('عدّل القيد من الصفقة المرتبطة', 409)
        db.table('revenues').delete().eq('id', rid).is_(
            'transaction_id', 'null').is_('reversed_transaction_id', 'null').execute()
        return success_response({}, 'تم الحذف')
    except Exception as exc:
        return _unavailable('delete revenue', exc)


@bp.route('/api/accounts/ledger-overview', methods=['GET'])
@require_auth
def accounts_ledger_overview():
    if not _can_view_accounts():
        return error_response('غير مصرّح', 403)
    try:
        period = request.args.get('period', 'all')
        today = dubai_today()
        first = today.replace(day=1)
        start = first if period in ('month', '6m') else None
        if period == '6m':
            for _ in range(5):
                start = (start - timedelta(days=1)).replace(day=1)
        rev = finance.ledger_totals(finance.revenue_rows(db), start=start, end=today)
        exp = finance.ledger_totals(finance.expense_rows(db), expenses=True, start=start, end=today)

        def mom(series):
            cur = series.get(first.strftime('%Y-%m'), 0)
            prev = series.get((first - timedelta(days=1)).strftime('%Y-%m'), 0)
            return round((cur - prev) / prev * 100, 1) if prev else None

        return success_response({
            'kpis': {
                'revenue_total': rev['total'], 'revenue_pending': rev['pending'],
                'revenue_paid': rev['paid'], 'paid_revenue': rev['cash'],
                'expense_total': exp['total'], 'expense_pending': exp['pending'], 'expense_paid': exp['paid'],
                'net_profit': round(rev['cash'] - exp['total'], 2),
                'pending_total': round(rev['pending'] + exp['pending'], 2),
                'revenue_mom': mom(rev['by_month']), 'expense_mom': mom(exp['by_month']),
            },
            'monthly': finance.ledger_months(rev, exp, 7),
            'revenue_by_category': rev['by_category'], 'expense_by_category': exp['by_category'],
            'revenue_by_label': rev['by_label'], 'expense_by_label': exp['by_label'],
        })
    except Exception as exc:
        return _unavailable('ledger overview', exc)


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
    paged = 'page' in request.args or 'per_page' in request.args
    try:
        page = int(request.args.get('page', 1))
        size = min(200, int(request.args.get('per_page', 25)))
        if page < 1 or size < 1:
            raise ValueError
    except ValueError:
        return error_response('Invalid transaction pagination', 400)
    try:
        status = request.args.get('status')
        search = request.args.get('search', '').strip()
        ttype = request.args.get('type')
        # ⚠️ الترتيب بتاريخ العقد (الأحدث فوق). كان بـ`created_at` — والـ٥٥
        # صفقة المستوردة كلهم متسجّلين في نفس اللحظة (٢٩ أغسطس)، فالترتيب
        # كان عشوائي والتاريخ المعروض واحد لكل الصفوف.
        # ⚠️ المندوب/التيلي سيلز يشوف صفقاته هو بس — مش مبلغ ولا عمولة
        # زمايله. أدمن/مدير/أونر/محاسب يشوفوا الكل، زي ما هو مطلوب
        # لشغلهم. من غير الفلتر ده، إجمالي عمولات الشركة كان بيوصل
        # لأي مندوب يفتح الشاشة.
        own_only = not _can_see_all_transactions()

        def filtered():
            q = db.table('transactions').select(
                '*, listings(title), leads(name), owners(name), agents:employees!transactions_agent_id_fkey(full_name)',
                count='exact',
            )
            if own_only:
                q = q.eq('agent_id', request.user_id)
            if status:
                q = q.eq('status', status)
            if ttype in ('sale', 'rent'):
                q = q.eq('type', ttype)
            if search:
                q = q.or_(or_ilike(('property_title', 'notes'), search))
            return q.order('contract_date', desc=True).order('created_at', desc=True).order('id', desc=True)

        pagination = {}
        if paged:
            start = (page - 1) * size
            try:
                data = filtered().range(start, start + size - 1).execute()
                txns = data.data or []
            except Exception as exc:
                if page == 1 or getattr(exc, 'code', None) != 'PGRST103':
                    raise
                # Count the same scoped query again if the final page disappeared.
                data = filtered().range(0, 0).execute()
                txns = []
            total = int(data.count)
            if len(txns) != max(0, min(size, total - start)):
                raise ValueError('Incomplete transaction page')
            pagination = {'page': page, 'per_page': size, 'total': total}
        else:
            txns = list(iter_rows(filtered))

        earned = [t for t in txns if recognized(t)]
        amount = sum(money(t.get('amount')) for t in earned)
        commission = sum(money(t.get('commission_amount')) for t in earned)
        received = sum(collected(t) for t in earned)
        return success_response({
            **pagination,
            'transactions': [_public(t) for t in txns],
            'summary': {
                'total_count': len(earned), 'row_count': len(txns),
                'total_amount': float(amount), 'total_commission': float(commission),
                'total_collected': float(received), 'outstanding': float(commission - received),
                'pending_count': sum(t.get('status') == 'pending' for t in txns),
            },
        })
    except Exception as exc:
        return _unavailable('transactions', exc)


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
    if not lead_id or commission is None or commission < 0:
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


# The transaction trigger in 2026_12_23_transaction_finance.sql synchronizes the
# ledger in the same statement. No second, fallible HTTP write to revenues.
def _request_key(body):
    raw = body.get('request_key') or request.headers.get('Idempotency-Key')
    return str(UUID(str(raw))) if raw else None


def _create_once(table, field, row, body):
    """Keys are scoped to the company through db and to the authenticated actor."""
    key = _request_key(body)
    actor_column = 'request_actor' if table == 'transactions' else 'created_by'

    def previous():
        rows = db.table(table).select('*').eq(actor_column, request.user_id).eq('request_key', key).limit(1).execute().data
        if not rows:
            return None
        prior = rows[0]
        if (prior.get('request_signature') != row['request_signature']
                or (table == 'transactions' and prior.get('agent_id') != request.user_id
                    and not _can_see_all_transactions())):
            return error_response('الطلب اتسجّل قبل كده ببيانات مختلفة', 409)
        return success_response({field: _public(prior), 'replayed': True})

    if key:
        row[actor_column] = request.user_id
        row['request_key'] = key
        row['request_signature'] = hashlib.sha256(
            json.dumps(body, sort_keys=True, separators=(',', ':')).encode()
        ).hexdigest()
        replay = previous()
        if replay is not None:
            return replay
    try:
        rows = db.table(table).insert(row).execute().data
    except Exception as exc:
        if key and getattr(exc, 'code', None) == '23505':
            replay = previous()
            if replay is not None:
                return replay
        raise
    if not rows:
        return error_response('تعذّر تأكيد الحفظ', 503)
    return success_response({field: _public(rows[0] if isinstance(rows, list) else rows)}, 'created', 201)


def _transaction(txn_id):
    rows = db.table('transactions').select('*').eq('id', txn_id).limit(1).execute().data
    return rows[0] if rows else None


def _save_transaction(current, change):
    change['updated_at'] = datetime.utcnow().isoformat()
    # Optimistic lock covers approvals, edits, reassignment and simultaneous receipts.
    update = db.table('transactions').update(change).eq('id', current['id']).eq(
        'finance_revision', current['finance_revision'])
    if 'collection_history' in change:
        for field in ('commission_amount', 'collected_amount', 'payment_status'):
            value = current[field]
            update = update.is_(field, 'null') if value is None else update.eq(field, value)
    rows = update.execute().data
    if not rows:
        return error_response('الصفقة اتعدلت من جهاز آخر، حدّث الصفحة وراجع الرصيد', 409)
    return success_response({'transaction': _public(rows[0])})


def _check_refs(row):
    for field, table in (('agent_id', 'employees'), ('lead_id', 'leads'),
                         ('listing_id', 'listings'), ('external_sales_id', 'external_sales'),
                         ('employee_id', 'employees')):
        if not row.get(field) or (field == 'agent_id' and row[field] == request.user_id):
            continue
        fields = 'id,owner_id' if field == 'listing_id' else 'id'
        matches = db.table(table).select(fields).eq('id', row[field]).limit(1).execute().data
        if not matches:
            raise ValueError('Reference is not available')
        if field == 'listing_id':
            row['owner_id'] = matches[0].get('owner_id')


def _validate_deal(row):
    if row.get('type', 'sale') not in ('sale', 'rent'):
        raise ValueError('Invalid transaction type')
    for key in ('contract_date', 'due_date', 'completion_date'):
        if key in row:
            row[key] = None if row[key] in (None, '') else date.fromisoformat(row[key]).isoformat()
    for key in ('broker_commission_split', 'agent_commission_pct', 'company_commission_pct'):
        if row.get(key) is not None:
            value = money(row[key])
            if not 0 <= value <= 100:
                raise ValueError('Invalid share')
            row[key] = float(value)
    _check_refs(row)


def _price(row, current=None):
    current = current or {}
    price = money(row.get('amount', current.get('amount')))
    rate = money(row.get('commission_rate', current.get('commission_rate', 2)))
    if not (price > 0 and 0 <= rate <= 100):
        raise ValueError('Invalid amount or rate')
    if row.get('commission_amount') is not None:
        commission = money(row['commission_amount'])
    elif current and price == money(current['amount']) and rate == money(current.get('commission_rate')):
        # The legacy form resends unchanged pricing even when editing only notes.
        row.update(amount=float(price), commission_rate=float(rate))
        row.pop('commission_amount', None)
        return
    else:
        commission = money(price * rate / 100)
    if commission < 0:
        raise ValueError('Invalid commission')
    if current and commission < finance.recorded(current):
        raise ValueError('Commission below receipts')
    row.update(amount=float(price), commission_rate=float(rate), commission_amount=float(commission))
    if current and finance.recorded(current):
        # Never reinterpret a legacy "collected" row as a larger payment after a rate change.
        paid = finance.recorded(current)
        row['collected_amount'] = float(paid)
        row['payment_status'] = 'collected' if paid == commission else 'partial'


def _apply_split(row, current=None):
    current = current or {}
    agent = row.get('agent_id') or current.get('agent_id')
    lead = row.get('lead_id') or current.get('lead_id')
    if current.get('partnership_id') and agent == current.get('agent_id'):
        # Preserve the original parties and agreement when correcting the price.
        parts = db.table('partnerships').select('*').eq('id', current['partnership_id']).limit(1).execute().data
        if not parts:
            raise ValueError('Missing commission agreement')
        p = parts[0]
        first, second = p['requester_share'], p['partner_share']
        if agent == p['partner_id']:
            first, second = second, first
        a, b = _split_two_ways(row['commission_amount'], first, second)
        row.update(agent_commission=float(a), partner_commission=float(b))
    else:
        split = _compute_partner_split(agent, lead, row['commission_amount'])
        if split:
            row.update(split)
        elif current.get('partnership_id'):
            row.update(partnership_id=None, partner_id=None, agent_commission=None, partner_commission=None)


@bp.route('/api/transactions', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_transaction():
    try:
        body = request.get_json() or {}
        if body.get('agent_id') not in (None, '', request.user_id) and not _can_see_all_transactions():
            return error_response('غير مصرّح', 403)
        if (body.get('status', 'pending') != 'pending' or body.get('payment_status') not in (None, 'due', 'overdue')
                or money(body.get('collected_amount'))):
            return error_response('اعتمد الصفقة قبل تسجيل التحصيل', 409)
        row = {
            'listing_id':      body.get('listing_id'),
            'lead_id':         body.get('lead_id'),
            'agent_id':        body.get('agent_id') or request.user_id,
            'type':            body.get('type', 'sale'),
            'amount':          body.get('amount'),
            'commission_rate':  body.get('commission_rate'),
            'commission_amount': body.get('commission_amount'),
            'contract_date': body.get('contract_date'),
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
            'payment_method':   body.get('payment_method'),
        }
        # Strip None values so we don't overwrite defaults
        row = {k: v for k, v in row.items() if v is not None}
        _validate_deal(row)
        row['finance_revision'] = 0
        _price(row)
        _apply_split(row)
        return _create_once('transactions', 'transaction', row, body)
    except (ValueError, TypeError):
        return error_response('راجع قيمة الصفقة والعمولة والبيانات المرتبطة', 400)
    except Exception as exc:
        return _unavailable('create deal', exc)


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
        return success_response({'transaction': _public(txn)})
    except Exception as exc:
        if getattr(exc, 'code', None) == 'PGRST116':
            return error_response('الصفقة غير موجودة', 404)
        return _unavailable('read deal', exc)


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
        if not row:
            return error_response('لا توجد حقول للتحديث', 400)
        current = _transaction(txn_id)
        if not current:
            return error_response('الصفقة غير موجودة', 404)
        manager = _can_see_all_transactions()
        if not manager:
            if (current.get('agent_id') != request.user_id or current.get('status') != 'pending'
                    or row.get('agent_id', request.user_id) not in (None, request.user_id)
                    or {'status', 'collected_amount', 'collected_date', 'payment_status'} & row.keys()):
                return error_response('تقدر تعدّل صفقاتك المعلّقة فقط', 403)
        if row.get('agent_id') is None:
            row.pop('agent_id', None)
        status = row.get('status', current['status'])
        if current['status'] == 'cancelled':
            if row == {'status': 'cancelled'}:
                return success_response({'transaction': _public(current), 'replayed': True})
            return error_response('الصفقة ملغية', 409)
        if 'finance_revision' in body and body['finance_revision'] != current['finance_revision']:
            return error_response('الصفقة اتعدلت من جهاز آخر، حدّث الصفحة وراجع الرصيد', 409)
        if status not in ('approved', 'completed', 'pending', 'cancelled'):
            return error_response('حالة غير صالحة', 400)
        if status == 'cancelled':
            if set(row) != {'status'}:
                return error_response('سجّل الإلغاء في طلب مستقل', 409)
            return _save_transaction(current, row)
        if status == 'pending' and finance.recorded(current):
            return error_response('الصفقة عليها تحصيل مسجّل', 409)
        if {'collected_amount', 'collected_date', 'payment_status'} & row.keys():
            return error_response('استخدم تسجيل التحصيل لتعديل الرصيد', 409)
        if current['status'] == 'pending' and status in ('approved', 'completed'):
            row.update(approved_by=request.user_id, approved_at=datetime.utcnow().isoformat())
        _validate_deal(row)
        if {'amount', 'commission_rate', 'commission_amount'} & row.keys():
            _price(row, current)
        if 'commission_amount' in row or row.get('agent_id', current.get('agent_id')) != current.get('agent_id'):
            row.setdefault('commission_amount', current.get('commission_amount'))
            _apply_split(row, current)
        return _save_transaction(current, row)
    except (ValueError, TypeError):
        return error_response('راجع قيمة الصفقة والعمولة والبيانات المرتبطة', 400)
    except Exception as exc:
        return _unavailable('edit deal', exc)


@bp.route('/api/transactions/<txn_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('delete_transaction', 'transaction')
def delete_transaction(txn_id):
    try:
        current = _transaction(txn_id)
        if not current:
            return success_response({'replayed': True}, 'تم حذف العملية')
        if finance.recorded(current) or current.get('collection_history'):
            return error_response('الصفقة عليها تحصيل مسجّل، استخدم الإلغاء بدل الحذف', 409)
        deleted = db.table('transactions').delete().eq('id', txn_id).eq(
            'finance_revision', current['finance_revision']).execute()
        if not deleted.data:
            return error_response('حدّث الصفحة وراجع الصفقة', 409)
        return success_response({}, 'تم حذف العملية')
    except Exception as exc:
        return _unavailable('delete deal', exc)


@bp.route('/api/transactions/<txn_id>/approve', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('approve_transaction', 'transaction')
def approve_transaction(txn_id):
    try:
        current = _transaction(txn_id)
        if not current:
            return error_response('الصفقة غير موجودة', 404)
        if recognized(current):
            return success_response({'transaction': _public(current), 'replayed': True})
        if current.get('status') != 'pending':
            return error_response('الصفقة ملغية', 409)
        return _save_transaction(current, {
            'status': 'approved', 'approved_by': request.user_id,
            'approved_at': datetime.utcnow().isoformat(),
        })
    except Exception as exc:
        return _unavailable('approve deal', exc)


def _receipt_amount(value):
    """Validate a plain, nonnegative amount that fits NUMERIC(15,2) exactly."""
    import re
    text = str(value).strip()
    if not re.fullmatch(r'[0-9]{1,13}(?:\.[0-9]{1,2})?', text):
        raise ValueError('invalid receipt')
    return Decimal(text)


def _record_installment(txn_id, body, amount, expected):
    """One authoritative mutation. A lost response must never trigger a second credit."""
    import re
    from datetime import date

    raw = body.get('receipt_reference')
    if not isinstance(raw, str) or not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._/-]{2,63}', raw.strip()):
        return error_response('أدخل مرجع الإيصال المطبوع أو مرجع التحويل الصحيح', 422)
    ref = raw.strip().upper()
    method = body.get('payment_method')
    if method is not None and (not isinstance(method, str) or len(method) > 80):
        return error_response('راجع طريقة الدفع', 422)
    paid_on = body.get('collected_date')
    if paid_on is not None:
        try:
            paid_on = date.fromisoformat(paid_on).isoformat()
        except (ValueError, TypeError):
            return error_response('راجع تاريخ الإيصال', 422)

    review = body.get('reconcile_only') is True
    if review:
        result = db.rpc('reconcile_commission_receipt', {
            'p_transaction_id': txn_id, 'p_reference': ref,
        }).execute().data
    else:
        result = db.rpc('collect_commission_receipt', {
            'p_transaction_id': txn_id, 'p_reference': ref, 'p_amount': str(amount),
            'p_expected': str(expected), 'p_date': paid_on, 'p_method': method,
        }).execute().data
    if not isinstance(result, dict):
        result = {}
    outcome = result.get('outcome')
    if outcome == 'missing':
        return error_response('الإيصال غير موجود لهذه الصفقة' if review else 'الصفقة غير موجودة', 404)
    if outcome == 'conflict':
        return error_response('راجع الرصيد ومرجع الإيصال قبل إعادة المحاولة', 409)
    if outcome == 'invalid':
        return error_response('راجع مبلغ التحصيل ومرجع الإيصال', 422)
    row, receipt = result.get('transaction'), result.get('receipt')
    if not (outcome == 'ok' and isinstance(row, dict) and str(row.get('id')) == txn_id
            and row.get('collected_amount') is not None and isinstance(receipt, dict)
            and receipt.get('reference') == ref and isinstance(receipt.get('duplicate'), bool)
            and isinstance(receipt.get('revenue_synced'), bool)
            and (not review or receipt['duplicate'])):
        logger.warning('Receipt response needs review')
        return error_response('تعذر تأكيد الإيصال. راجع الرصيد واستخدم نفس المرجع.', 503)
    message = 'الإيصال مسجّل بالفعل' if receipt['duplicate'] else 'تم تسجيل التحصيل'
    if not receipt['revenue_synced']:
        logger.warning('Commission revenue reconciliation pending for %s', txn_id)
        message = 'الإيصال مسجل ومطابقة الإيراد معلّقة. راجع نفس المرجع.'
    return success_response({'transaction': _public(row), 'receipt': receipt}, message)


@bp.route('/api/transactions/<txn_id>/collect', methods=['POST'])
@check_role(['admin', 'manager', 'accountant'])
@audit_log('collect_transaction', 'transaction')
def collect_transaction(txn_id):
    """Add one installment against the balance the operator actually reviewed."""

    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get('add_to_previous', False), bool):
        return error_response('بيانات التحصيل غير صالحة', 422)
    if 'reconcile_only' in body and (
        body['reconcile_only'] is not True or set(body) != {'receipt_reference', 'reconcile_only'}
    ):
        return error_response('المطابقة تتطلب مرجع الإيصال فقط', 422)
    additive = body.get('add_to_previous', False)
    conflict = 'تغيّر الرصيد أو الدفعة أكبر من المتبقي. راجع المبالغ قبل إعادة المحاولة.'
    if additive and 'expected_collected_amount' not in body:
        return error_response(conflict, 409)
    try:
        expected = (_receipt_amount(body['expected_collected_amount'])
                    if 'expected_collected_amount' in body else None)
        amount = _receipt_amount(body.get('amount')) if additive or 'amount' in body else None
        if amount is not None and amount <= 0:
            raise ValueError('empty receipt')
    except ValueError:
        return error_response('أدخل مبلغًا موجبًا بحد أقصى منزلتين عشريتين', 422 if additive else 409)

    try:
        if additive or body.get('reconcile_only'):
            return _record_installment(txn_id, body, amount, expected)
        if 'receipt_reference' in body:
            return error_response('يجب تسجيل الإيصال كدفعة مستقلة', 422)
        current = _transaction(txn_id)
        if not current:
            return error_response('الصفقة غير موجودة', 404)
        if not recognized(current) or current.get('payment_status') == 'cancelled':
            return error_response('التحصيل للصفقات المعتمدة فقط', 409)
        if expected is not None and expected != finance.recorded(current):
            return error_response(conflict, 409)
        change = finance.receipt_change(current, body, request.user_id, _request_key(body))
        if not change:
            return success_response({'transaction': _public(current), 'replayed': True})
        # The finance trigger synchronizes the ledger in the transaction's own write.
        return _save_transaction(current, change)
    except (ValueError, TypeError):
        return error_response('راجع مبلغ الدفعة ورصيد العمولة وتاريخ التحصيل', 409)
    except Exception as exc:
        return _unavailable('collection', exc)


@bp.route('/api/accounts/overview', methods=['GET'])
@require_auth
def accounts_overview():
    if not _can_view_accounts():
        return error_response('غير مصرّح', 403)
    try:
        today = dubai_today()
        tx = list(iter_rows(lambda: db.table('transactions').select(
            'id,type,amount,commission_amount,status,payment_status,collected_amount,due_date,'
            'created_at,agent_id,lead_id,contract_date,collected_date,collection_history,'
            'agents:employees!transactions_agent_id_fkey(full_name),leads(source)', count='exact',
        ).order('id')))
        rev = finance.ledger_totals(finance.revenue_rows(db, tx))
        exp = finance.ledger_totals(finance.expense_rows(db), expenses=True)
        earned = received = overdue = volume = Decimal(0)
        overdue_count = 0
        rev_m, col_m = defaultdict(Decimal), defaultdict(Decimal)
        agents = defaultdict(lambda: {'name': '—', 'deals': 0, 'commission': Decimal(0), 'collected': Decimal(0)})
        sources = defaultdict(lambda: {'commission': Decimal(0), 'deals': 0})
        for t in tx:
            if not recognized(t):
                continue
            commission, paid = money(t.get('commission_amount')), collected(t)
            earned += commission
            volume += money(t.get('amount'))
            received += paid
            day = contract_day(t)
            if day:
                rev_m[day.strftime('%Y-%m')] += commission
            for when, value in payments(t):
                col_m[when.strftime('%Y-%m')] += value
            due = dubai_date(t.get('due_date'))
            if due and due < today and commission > paid:
                overdue += commission - paid
                overdue_count += 1
            agent = agents[t.get('agent_id') or 'none']
            agent['name'] = (t.get('agents') or {}).get('full_name') or '—'
            agent['deals'] += 1
            agent['commission'] += commission
            agent['collected'] += paid
            source = sources[(t.get('leads') or {}).get('source') or 'غير محدد']
            source['commission'] += commission
            source['deals'] += 1

        ad_spend = sum(money(c.get('spent')) for c in iter_rows(
            lambda: db.table('ad_campaigns').select('spent', count='exact').order('id')))
        monthly = finance.ledger_months(rev, exp, 6)
        for m in monthly:
            m['revenue_total'] = m['revenue']
            m['revenue'] = float(rev_m[m['month']])
            m['collected'] = float(col_m[m['month']])

        return success_response({
            # Advertise the existing ledger gate, including the designated accountant.
            'can_edit_ledger': _is_accountant(),
            'kpis': {
                'revenue': float(earned), 'collected': float(received),
                'revenue_total': rev['total'], 'revenue_paid': rev['paid'],
                'outstanding': float(earned - received), 'overdue_amount': float(overdue),
                'overdue_count': overdue_count, 'expenses': exp['total'],
                'net_profit': round(rev['paid'] - exp['total'], 2), 'deal_volume': float(volume),
                'pending_count': sum(t.get('status') == 'pending' for t in tx),
                'ad_spend': float(ad_spend),
                'roi': float(round((earned - ad_spend) / ad_spend * 100, 1)) if ad_spend > 0 else None,
            },
            'monthly': monthly, 'can_view_expenses': _is_accountant(),
            'by_agent': [{'agent_id': k, **v, 'commission': float(v['commission']), 'collected': float(v['collected'])}
                         for k, v in sorted(agents.items(), key=lambda item: -item[1]['commission'])],
            'by_source': [{'source': k, **v, 'commission': float(v['commission'])}
                          for k, v in sorted(sources.items(), key=lambda item: -item[1]['commission'])],
            'expenses_by_category': exp['by_category'],
        })
    except Exception as exc:
        return _unavailable('accounts overview', exc)


@bp.route('/api/accounts/transactions.csv', methods=['GET'])
@require_data_owner
def accounts_export_csv():
    """تصدير العمليات المالية CSV."""
    if not _can_view_accounts():
        return error_response('غير مصرّح', 403)
    try:
        import csv
        import io
        rows = iter_rows(lambda: db.table('transactions').select(
            'contract_date, created_at, type, amount, commission_amount, commission_rate, status, '
            'payment_status, collected_amount, due_date, collected_date, '
            'agents:employees!transactions_agent_id_fkey(full_name), leads(name)', count='exact',
        ).order('contract_date', desc=True).order('id'))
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
                contract_day(t) or '', t.get('type') or '', money(t.get('amount')) if recognized(t) else 0,
                money(t.get('commission_amount')) if recognized(t) else 0, t.get('commission_rate') or 0, t.get('status') or '',
                t.get('payment_status') or '', collected(t),
                t.get('due_date') or '', t.get('collected_date') or '',
                (t.get('agents') or {}).get('full_name') or '', (t.get('leads') or {}).get('name') or '',
            ])
        from flask import Response
        return Response(buf.getvalue(), mimetype='text/csv',
                        headers={'Content-Disposition': 'attachment; filename=transactions.csv'})
    except Exception as exc:
        return _unavailable('export deals', exc)
