"""Construction register. Quantities have three decimals, AED two. Cash entries post atomically through the construction_cash database trigger."""

from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from company_workflows import WorkflowError

from construction_roles import DESKS

# label, group, required and optional fields, default specialist
SPECS = {
    "project": (
        "بيانات المشروع",
        "Project details",
        0,
        "client site engineer date due staff? notes?",
        "barq",
    ),
    "survey": ("المعاينات", "Surveys", 0, "date person status notes?", "yusuf"),
    "tender": ("المناقصات", "Tenders", 0, "date due person status notes?", "salma"),
    "boq": ("جدول الكميات", "Bill of quantities", 0, "unit qty cost rate notes?", "hana"),
    "quote": ("عروض الأسعار", "Quotations", 0, "date due amount status notes?", "dareen"),
    "contract": ("العقد الرئيسي", "Main contract", 0, "date due amount retention notes?", "layla"),
    "variation": ("أوامر التغيير", "Variations", 0, "date amount status notes?", "layla"),
    "phase": ("مراحل التنفيذ", "Work schedule", 1, "date due person qty progress notes?", "farah"),
    "daily": ("يوميات الموقع", "Site diary", 1, "date person count notes", "farah"),
    "task": ("المهام", "Tasks", 1, "date due person status notes?", "barq"),
    "labour": (
        "العمالة والحضور",
        "Labour and attendance",
        1,
        "date person qty rate notes?",
        "mahmoud",
    ),
    "equipment": ("تشغيل المعدات", "Plant and vehicles", 1, "date person qty rate notes?", "hana"),
    "service": (
        "صيانة المعدات",
        "Equipment servicing",
        1,
        "date due person amount notes?",
        "farah",
    ),
    "supplier": ("الموردون", "Suppliers", 2, "person notes?", "salma"),
    "order": (
        "أوامر الشراء",
        "Purchase orders",
        2,
        "date due ref unit qty rate status notes?",
        "salma",
    ),
    "receipt": ("استلام بالمخزن", "Stock receipts", 2, "date ref qty notes?", "hana"),
    "issue": ("صرف للموقع", "Stock issues", 2, "date ref qty person notes?", "hana"),
    "subcontract": ("عقود الباطن", "Subcontracts", 2, "person date due amount notes?", "layla"),
    "subcert": (
        "مستخلصات الباطن",
        "Subcontract certificates",
        2,
        "date ref amount notes?",
        "mahmoud",
    ),
    "subpay": (
        "مدفوعات الباطن",
        "Subcontract payments",
        2,
        "date ref amount method? notes?",
        "mahmoud",
    ),
    "certificate": ("مستخلصات معتمدة", "Certified work", 3, "date due amount notes?", "mahmoud"),
    "payment": ("تحصيل من العميل", "Client receipts", 3, "date amount method? notes?", "mahmoud"),
    "release": ("فك ضمان محتجز", "Retention released", 3, "date amount notes?", "mahmoud"),
    "disbursement": (
        "سداد تكاليف المشروع",
        "Project payments",
        3,
        "date ref amount method? notes?",
        "mahmoud",
    ),
    "expense": ("تكاليف أخرى", "Other direct costs", 3, "date amount notes", "mahmoud"),
    "safety": (
        "الجودة والسلامة",
        "Quality and safety",
        4,
        "date due person status notes",
        "mustafa",
    ),
    "snag": ("ملاحظات الاستلام", "Snags", 4, "date due person status notes", "noor"),
    "handover": ("محاضر التسليم", "Handover records", 4, "date person status due notes?", "noor"),
    "warranty": ("بلاغات الضمان", "Warranty calls", 4, "date due person status notes?", "noor"),
    "highlight": (
        "إنجازات للنشر بعد الموافقة",
        "Marketing drafts",
        4,
        "date status notes",
        "mirna",
    ),
}
PAYABLE = ("order", "labour", "equipment", "service", "expense")
REF = {
    "disbursement": PAYABLE,
    "order": "supplier",
    "receipt": "order",
    "issue": "receipt",
    "subcert": "subcontract",
    "subpay": "subcontract",
}
OPTIONS = {
    "tender": ["pending", "submitted", "won", "lost"],
    "handover": ["initial", "final"],
    **dict.fromkeys(
        ["quote", "variation", "order", "highlight"], ["pending", "approved", "rejected"]
    ),
}
FIELD = {"daily", "task", "safety", "snag", "warranty"}
SITE = FIELD | {"phase", "survey", "tender", "handover", "highlight", "project"}
FINANCE = {"owner", "admin", "accountant"}


def visible(role):
    if role in FINANCE:
        return set(SPECS)
    if role == "manager":
        return SITE
    return FIELD | {"phase", "project"} if role == "sales_agent" else set()


def today():
    return datetime.now(ZoneInfo("Asia/Dubai")).date().isoformat()


def check(ok, en, ar):
    if not ok:
        from flask import request, has_request_context

        english = has_request_context() and request.headers.get("Accept-Language", "").startswith(
            "en"
        )
        raise WorkflowError(en if english else ar, 422)


def clean(kind, body):
    check(kind in SPECS and isinstance(body, dict), "Invalid entry", "بيانات غير صالحة")
    data = {}
    for key in ["title", *SPECS[kind][3].split()]:
        field = key.rstrip("?")
        raw = body.get(field)
        if key.endswith("?") and not raw:
            continue
        check(
            isinstance(raw, (str, int, float)) and not isinstance(raw, bool),
            "Missing field",
            "استكمل الحقول المطلوبة",
        )
        v = str(raw).strip()
        check(
            v and len(v) <= (3000 if field == "notes" else 170) and "\x00" not in v,
            "Missing or invalid value",
            "قيمة ناقصة أو غير صالحة",
        )
        if field in ("amount", "qty", "rate", "cost", "count", "progress", "retention"):
            try:
                n = Decimal(v)
            except InvalidOperation:
                raise WorkflowError("قيمة رقمية غير صالحة / Invalid number", 422) from None
            places = 3 if field == "qty" else 0 if field == "count" else 2
            check(
                n.is_finite()
                and n.as_tuple().exponent >= -places
                and abs(n) <= 999999999
                and (n >= 0 or kind == "variation")
                and (field != "qty" or n > 0)
                and (field not in ("retention", "progress") or n <= 100)
                and (field != "amount" or n != 0),
                "Check amount, precision or percentage",
                "راجع المبلغ والكسور والنسبة المئوية",
            )
            v = format(n, "f")
        if field in ("date", "due"):
            try:
                v = date.fromisoformat(v).isoformat()
            except ValueError:
                raise WorkflowError("تاريخ غير صالح / Invalid date", 422) from None
        if field == "method":
            check(
                v in ("bank_transfer", "cash", "card", "cheque", "direct_debit"),
                "Invalid payment method",
                "طريقة دفع غير صالحة",
            )
        if field == "status":
            check(v in OPTIONS.get(kind, ["open", "closed"]), "Invalid state", "حالة غير صالحة")
        data[field] = v
    check(
        "due" not in data or data["due"] >= data["date"],
        "End precedes start",
        "النهاية قبل البداية",
    )
    if kind in ("payment", "subpay", "disbursement"):
        check(
            data["date"] <= today(),
            "Payment date is in the future",
            "تاريخ الدفع أو التحصيل في المستقبل",
        )
    return data


def d(r, key):
    return Decimal(str(r.get(key, 0)))


def money(x):
    return Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def rows(items, k):
    return [r for r in items if r["kind"] == k]


def total(items, k):
    return sum((d(r, "amount") for r in rows(items, k)), Decimal(0))


def line(r, key="rate"):
    return money(d(r, "qty") * d(r, key))


def progress(items):
    phases = rows(items, "phase")
    weight = sum(d(r, "qty") for r in phases)
    if not weight:
        return Decimal(0)
    value = money(sum(d(r, "qty") * d(r, "progress") for r in phases) / weight)
    if value == 100 and any(d(r, "progress") < 100 for r in phases):
        return Decimal("99.99")
    return value


def pending_work(r):
    if r["kind"] == "phase":
        return d(r, "progress") < 100
    return r["kind"] in ("task", "snag", "warranty") and r.get("status") == "open"


def followup(items, day):
    """Overdue work and the seven calendar days starting today in Dubai."""
    until = (date.fromisoformat(day) + timedelta(days=7)).isoformat()
    work = [r for r in items if pending_work(r)]
    actions = sorted((r for r in work if r["due"] < until), key=lambda r: (r["due"], r["id"]))
    return dict(
        progress=progress(items),
        open=len(work),
        late=sum(r["due"] < day for r in work),
        actions=actions,
    )


def check_handover(items, has_contract):
    check(has_contract, "Record a signed contract first", "سجّل العقد الموقّع أولاً")
    if not any(r["status"] == "final" for r in rows(items, "handover")):
        return
    phases = rows(items, "phase")
    check(
        phases
        and all(d(r, "progress") == 100 for r in phases)
        and not any(r["kind"] in ("snag", "safety") and r["status"] == "open" for r in items),
        "Finish phases and close inspection items before final handover",
        "أكمل المراحل وأغلق ملاحظات الفحص قبل التسليم النهائي",
    )


def validate_subpayments(items):
    # Same-day certificates count first, independently of creation or edit order.
    balances = {}
    events = [r for r in items if r["kind"] in ("subcert", "subpay")]
    for r in sorted(events, key=lambda r: (r.get("date", ""), r["kind"] == "subpay")):
        ref = r["ref"]
        amount = d(r, "amount")
        balances[ref] = balances.get(ref, 0) + (amount if r["kind"] == "subcert" else -amount)
        check(
            balances[ref] >= 0,
            "Payment exceeds certified amount on that date",
            "السداد يتجاوز قيمة المستخلصات المعتمدة حتى تاريخ الدفعة",
        )


def totals(items):
    by = {r["id"]: r for r in items}

    def stock_value(r):
        receipt = r if r["kind"] == "receipt" else by[r["ref"]]
        order = by[receipt["ref"]]
        return d(r, "qty") * d(order, "rate")

    change = sum(d(r, "amount") for r in rows(items, "variation") if r["status"] == "approved")
    price = total(items, "contract") + change
    prog = progress(items)
    day = today()
    boq = rows(items, "boq")
    budget = sum(line(r, "cost") for r in boq)
    used = sum(map(stock_value, rows(items, "issue")))
    cost = (
        money(used)
        + sum(line(r) for r in items if r["kind"] in ("labour", "equipment"))
        + sum(total(items, k) for k in ("service", "expense", "subcert"))
    )
    certified = total(items, "certificate")
    held = money(certified * sum(d(r, "retention") for r in rows(items, "contract")) / 100) - total(
        items, "release"
    )
    paid = total(items, "payment")
    cash_out = total(items, "subpay") + total(items, "disbursement")
    return dict(
        bid=sum(line(r) for r in boq),
        budget=budget,
        contract=price,
        change=change,
        progress=prog,
        cost=cost,
        stock=money(sum(map(stock_value, rows(items, "receipt"))) - used),
        certified=certified,
        held=held,
        paid=paid,
        cash_out=cash_out,
        cash_net=paid - cash_out,
        due=certified - held - paid,
        subdue=total(items, "subcert") - total(items, "subpay"),
        forecast=price - budget if price and boq else None,
        remaining=price - paid,
        overdue=sum(pending_work(r) and r.get("due", "9999") < day for r in items),
    )


def validate(items):
    by = {r["id"]: r for r in items}
    check(len(rows(items, "contract")) <= 1, "Only one main contract", "العقد الرئيسي موجود بالفعل")
    amounts = {}
    for r in items:
        kind = r["kind"]
        if kind not in REF:
            continue
        ref = r.get("ref")
        parent = by.get(ref, {})
        valid_parent = (
            parent.get("kind") in PAYABLE
            if kind == "disbursement"
            else parent.get("kind") == REF[kind]
        )
        check(
            valid_parent and r.get("date", "") >= parent.get("date", ""),
            "Check linked record and date",
            "راجع السجل المرتبط والتاريخ",
        )
        if parent["kind"] == "order":
            check(
                parent.get("status") == "approved",
                "Approve the purchase first",
                "اعتمد أمر الشراء أولاً",
            )
        key = "qty" if kind in ("receipt", "issue") else "amount"
        amounts[kind, ref] = amounts.get((kind, ref), 0) + d(r, key)
    for (kind, ref), amount in amounts.items():
        if kind == "order":
            continue
        if kind == "disbursement":
            source = by[ref]
            value = d(source, "amount") if "amount" in source else line(source)
            check(amount <= value, "Payment exceeds balance", "السداد يتجاوز الرصيد المتبقي")
            continue
        limit = (
            amounts.get(("subcert", ref), 0)
            if kind == "subpay"
            else d(by[ref], "qty" if kind in ("receipt", "issue") else "amount")
        )
        check(
            amount <= limit,
            "Exceeds order, stock or subcontract balance",
            "تجاوز رصيد أمر الشراء أو المخزون أو الباطن",
        )
    if any(
        r["kind"] in ("variation", "certificate", "release", "payment", "handover") for r in items
    ):
        check(rows(items, "contract"), "Record a signed contract first", "سجّل العقد الموقّع أولاً")
    t = totals(items)
    check(
        t["held"] >= 0 and t["contract"] >= max(t["certified"], t["paid"]),
        "Check contract, certificates and retention",
        "راجع قيمة العقد والمستخلصات والاحتجاز",
    )
    validate_subpayments(items)
    if rows(items, "handover"):
        check_handover(items, bool(rows(items, "contract")))


def report(persona, project, items, english, finance):
    """Deterministic private desk report. Values come only from this caller's project."""

    def tr(a, b):
        return b if english else a

    def names(records):
        return "، ".join(str(r["title"])[:70] for r in records[:6]) or tr("لا يوجد", "None")

    t = totals(items)

    def cash(k):
        return f"{t[k]:,.2f} AED" if finance and t[k] is not None else "—"

    def group(k):
        return rows(items, k)

    def active(k):
        return [
            r
            for r in group(k)
            if r.get("status") not in ("closed", "approved", "lost", "won", "rejected")
        ]

    title = project["title"] + " · " + DESKS[persona][int(english)]
    lines = [title]

    def add(ar, en, v):
        lines.append(tr(ar, en) + " · " + str(v))

    if persona == "barq":
        add("التقدم الموزون", "Weighted progress", str(t["progress"]) + "%")
        add("مهام مفتوحة", "Open tasks", names(active("task")))
        add("متأخرات التنفيذ", "Overdue items", t["overdue"])
        if finance:
            add("التكلفة حتى اليوم", "Cost to date", cash("cost"))
    elif persona == "yusuf":
        add("المعاينات المفتوحة", "Open surveys", names(active("survey")))
        add("الموقع", "Site", project.get("site", "—"))
        add(
            "المتابعة",
            "Follow-up",
            tr(
                "تأكيد نطاق الأعمال وموعد المعاينة مع العميل",
                "Confirm scope and survey date with the client",
            ),
        )
    elif persona == "salma":
        tenders = sorted(active("tender"), key=lambda r: r["due"])
        add("عطاءات قيد المتابعة", "Live bids", len(tenders))
        for r in tenders[:6]:
            add("التسليم", "Submit by", r["due"] + " · " + r["title"] + " · " + r["person"])
    elif persona == "mirna":
        approved = [r for r in group("highlight") if r["status"] == "approved"]
        add("إنجازات معتمدة", "Approved highlights", names(approved))
        add(
            "مسودة داخلية",
            "Internal draft",
            tr("تقدم أعمالنا", "Work progress") + " " + str(t["progress"]) + "%",
        )
    elif persona == "mustafa":
        add("ملاحظات جودة وسلامة مفتوحة", "Open inspection items", len(active("safety")))
        for r in sorted(active("safety"), key=lambda r: r["due"])[:6]:
            add(
                "مسؤول الإغلاق",
                "Close-out owner",
                r["person"] + " · " + r["due"] + " · " + r["title"],
            )
        lines.append(tr("يلزم اعتماد المختص بالموقع.", "Site specialist sign-off required."))
    elif persona == "mahmoud":
        for k, a, b in [
            ("certified", "المعتمد", "Certified"),
            ("paid", "المحصّل", "Collected"),
            ("cash_out", "المدفوع فعليًا", "Paid out"),
            ("cash_net", "صافي التدفق النقدي", "Net cash flow"),
            ("held", "محتجز", "Retention"),
            ("due", "صافي المستحق", "Net due"),
            ("subdue", "مستحق للباطن", "Due to subcontractors"),
        ]:
            add(a, b, cash(k))
    elif persona == "layla":
        add("التسليم", "Acceptance", names(group("handover")))
        if finance:
            add("العقد بعد التعديل", "Revised contract", cash("contract"))
            add("تغييرات تنتظر قرارًا", "Variations pending", names(active("variation")))
            add("الرصيد المحتجز", "Held retention", cash("held"))
    elif persona == "dareen":
        add("نطاق العرض", "Proposal scope", project.get("notes") or project["title"])
        add("مراحل العرض", "Proposed stages", names(group("phase")))
        if finance:
            add("سعر بنود العرض", "Priced BOQ", cash("bid"))
    elif persona == "noor":
        add("ملاحظات الاستلام المفتوحة", "Open snags", names(active("snag")))
        add("بلاغات الصيانة", "Warranty calls", names(active("warranty")))
        add(
            "نهاية الضمان", "Warranty ends", max((r["due"] for r in group("handover")), default="—")
        )
    elif persona == "hana":
        add("الإنجاز الموزون", "Weighted completion", str(t["progress"]) + "%")
        if finance:
            add("التكلفة المقدرة", "Budget", cash("budget"))
            add("التكلفة الفعلية", "Actual cost", cash("cost"))
            add("باقي المخزون", "Stock value", cash("stock"))
            add(
                "بنود تجاوزت سعر البيع",
                "Above selling rate",
                names([r for r in group("boq") if d(r, "cost") > d(r, "rate")]),
            )
    elif persona == "farah":
        add("يوميات مسجلة", "Diary reports", len(group("daily")))
        remaining = sorted(
            [r for r in group("phase") if d(r, "progress") < 100], key=lambda r: r["due"]
        )
        add("المراحل المتبقية", "Remaining phases", len(remaining))
        for r in remaining[:6]:
            add(
                "متأخر" if r["due"] < today() else "الموعد",
                "Late" if r["due"] < today() else "Due",
                r["due"] + " · " + r["title"] + " · " + r["person"] + " · " + r["progress"] + "%",
            )
    return "\n".join(lines)
