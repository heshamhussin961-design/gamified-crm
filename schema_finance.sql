-- =====================================================================
-- AlSaeb CRM — الوحدة المالية / المحاسبة  (schema_finance.sql)
-- =====================================================================
-- شغّل هذا الملف بعد schema_complete.sql
-- Supabase Dashboard → SQL Editor → paste → Run
-- آمن لإعادة التشغيل (IF NOT EXISTS / OR REPLACE / EXCEPTION blocks)
--
-- يضيف:
--   1. دور المحاسب (accountant)
--   2. جدول المصروفات (expenses)
--   3. دفعات الفواتير (invoice_payments)
--   4. صرف العمولات (commission_payouts + عناصرها)
--   5. ربط الفواتير بالعمليات
--   6. صلاحيات مالية + RLS
--   7. دوال RPC للمحاسبة
-- =====================================================================


-- =====================================================================
-- 1) دور المحاسب — يُضاف كقيمة جديدة في enum الأدوار
-- =====================================================================
-- ملاحظة: يُنفَّذ كأمر مستقل (ALTER TYPE ... ADD VALUE لا يعمل داخل DO block).
-- كل السياسات أدناه تقارن role::text حتى لا تعتمد على وجود القيمة في نفس الترانزاكشن.
ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'accountant';


-- =====================================================================
-- 2) المصروفات
-- =====================================================================
CREATE TABLE IF NOT EXISTS expenses (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at    TIMESTAMPTZ DEFAULT now(),
    updated_at    TIMESTAMPTZ DEFAULT now(),
    expense_no    TEXT UNIQUE,
    category      TEXT NOT NULL DEFAULT 'other',
                  -- rent | salaries | marketing | commissions | utilities
                  -- | office | transport | legal | software | other
    description   TEXT NOT NULL,
    amount        NUMERIC(15,2) NOT NULL DEFAULT 0 CHECK (amount >= 0),
    currency      TEXT DEFAULT 'AED',
    vendor        TEXT,
    payment_method TEXT DEFAULT 'cash',   -- cash | bank | card | cheque
    reference     TEXT,                   -- رقم الشيك / التحويل
    expense_date  DATE NOT NULL DEFAULT CURRENT_DATE,
    status        TEXT DEFAULT 'pending'
                  CHECK (status IN ('pending','approved','rejected','paid')),
    receipt_url   TEXT,
    employee_id   UUID REFERENCES employees(id) ON DELETE SET NULL,  -- مصروف يخص موظف
    created_by    UUID REFERENCES employees(id) ON DELETE SET NULL,
    approved_by   UUID REFERENCES employees(id) ON DELETE SET NULL,
    approved_at   TIMESTAMPTZ,
    notes         TEXT
);
CREATE INDEX IF NOT EXISTS idx_expenses_date     ON expenses(expense_date DESC);
CREATE INDEX IF NOT EXISTS idx_expenses_status   ON expenses(status);
CREATE INDEX IF NOT EXISTS idx_expenses_category ON expenses(category);
CREATE INDEX IF NOT EXISTS idx_expenses_employee ON expenses(employee_id);


-- =====================================================================
-- 3) دفعات الفواتير — تحصيل جزئي أو كامل
-- =====================================================================
CREATE TABLE IF NOT EXISTS invoice_payments (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at     TIMESTAMPTZ DEFAULT now(),
    invoice_id     UUID NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    amount         NUMERIC(15,2) NOT NULL CHECK (amount > 0),
    currency       TEXT DEFAULT 'AED',
    payment_method TEXT DEFAULT 'bank',   -- cash | bank | card | cheque | online
    reference      TEXT,
    paid_at        DATE NOT NULL DEFAULT CURRENT_DATE,
    recorded_by    UUID REFERENCES employees(id) ON DELETE SET NULL,
    notes          TEXT
);
CREATE INDEX IF NOT EXISTS idx_inv_payments_invoice ON invoice_payments(invoice_id);
CREATE INDEX IF NOT EXISTS idx_inv_payments_date    ON invoice_payments(paid_at DESC);

-- أعمدة إضافية على الفواتير
DO $$ BEGIN ALTER TABLE invoices ADD COLUMN transaction_id UUID REFERENCES transactions(id) ON DELETE SET NULL; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE invoices ADD COLUMN amount_paid NUMERIC(15,2) DEFAULT 0; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE invoices ADD COLUMN notes TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE invoices ADD COLUMN sent_at TIMESTAMPTZ; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE invoices ADD COLUMN tax_rate NUMERIC(5,2) DEFAULT 0; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
CREATE INDEX IF NOT EXISTS idx_invoices_txn ON invoices(transaction_id);


-- =====================================================================
-- 4) صرف العمولات
-- =====================================================================
CREATE TABLE IF NOT EXISTS commission_payouts (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at     TIMESTAMPTZ DEFAULT now(),
    payout_no      TEXT UNIQUE,
    agent_id       UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    amount         NUMERIC(15,2) NOT NULL DEFAULT 0 CHECK (amount >= 0),
    currency       TEXT DEFAULT 'AED',
    period_start   DATE,
    period_end     DATE,
    payment_method TEXT DEFAULT 'bank',
    reference      TEXT,
    status         TEXT DEFAULT 'pending'
                   CHECK (status IN ('pending','paid','cancelled')),
    paid_at        TIMESTAMPTZ,
    created_by     UUID REFERENCES employees(id) ON DELETE SET NULL,
    notes          TEXT
);
CREATE INDEX IF NOT EXISTS idx_payouts_agent  ON commission_payouts(agent_id);
CREATE INDEX IF NOT EXISTS idx_payouts_status ON commission_payouts(status);

-- ربط كل عملية بالصرفية التي دُفعت ضمنها
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN commission_paid BOOLEAN DEFAULT false; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN commission_payout_id UUID REFERENCES commission_payouts(id) ON DELETE SET NULL; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
CREATE INDEX IF NOT EXISTS idx_transactions_comm_paid ON transactions(agent_id, commission_paid);


-- =====================================================================
-- 5) الصلاحيات المالية
-- =====================================================================
INSERT INTO permissions (code, description) VALUES
  ('finance.view',     'View financial reports & dashboards'),
  ('finance.manage',   'Manage financial records'),
  ('expenses.view',    'View expenses'),
  ('expenses.manage',  'Create/approve expenses'),
  ('invoices.view',    'View invoices'),
  ('invoices.manage',  'Create/send invoices & record payments'),
  ('payouts.view',     'View commission payouts'),
  ('payouts.manage',   'Create & settle commission payouts')
ON CONFLICT (code) DO NOTHING;

INSERT INTO role_permissions (role, permission) VALUES
  -- المحاسب: كل الصلاحيات المالية + عرض الفريق (بدون لمس الليدز)
  ('accountant', 'finance.view'),    ('accountant', 'finance.manage'),
  ('accountant', 'expenses.view'),   ('accountant', 'expenses.manage'),
  ('accountant', 'invoices.view'),   ('accountant', 'invoices.manage'),
  ('accountant', 'payouts.view'),    ('accountant', 'payouts.manage'),
  ('accountant', 'team.view'),
  -- الأدمن يرث كل شيء
  ('admin', 'finance.view'),         ('admin', 'finance.manage'),
  ('admin', 'expenses.view'),        ('admin', 'expenses.manage'),
  ('admin', 'invoices.view'),        ('admin', 'invoices.manage'),
  ('admin', 'payouts.view'),         ('admin', 'payouts.manage'),
  -- المدير: عرض فقط + إنشاء فواتير
  ('manager', 'finance.view'),       ('manager', 'expenses.view'),
  ('manager', 'invoices.view'),      ('manager', 'invoices.manage'),
  ('manager', 'payouts.view')
ON CONFLICT DO NOTHING;


-- =====================================================================
-- 6) RLS
-- =====================================================================
ALTER TABLE expenses           ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoice_payments   ENABLE ROW LEVEL SECURITY;
ALTER TABLE commission_payouts ENABLE ROW LEVEL SECURITY;

-- المصروفات: المالية فقط
DO $$ BEGIN
    CREATE POLICY expenses_finance ON expenses FOR ALL USING (
        EXISTS (SELECT 1 FROM employees
                WHERE id = auth.uid()
                  AND role::text IN ('admin','manager','accountant'))
    );
    EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- دفعات الفواتير: المالية فقط
DO $$ BEGIN
    CREATE POLICY invoice_payments_finance ON invoice_payments FOR ALL USING (
        EXISTS (SELECT 1 FROM employees
                WHERE id = auth.uid()
                  AND role::text IN ('admin','manager','accountant'))
    );
    EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- صرف العمولات: المالية تشوف الكل، والموظف يشوف صرفياته هو فقط
DO $$ BEGIN
    CREATE POLICY payouts_finance ON commission_payouts FOR ALL USING (
        EXISTS (SELECT 1 FROM employees
                WHERE id = auth.uid()
                  AND role::text IN ('admin','manager','accountant'))
    );
    EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE POLICY payouts_own ON commission_payouts FOR SELECT USING (agent_id = auth.uid());
    EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- المحاسب يقرأ الفواتير أيضاً (السياسة الأصلية تشمل admin/manager/sales_agent فقط)
DO $$ BEGIN
    CREATE POLICY invoices_accountant ON invoices FOR ALL USING (
        EXISTS (SELECT 1 FROM employees
                WHERE id = auth.uid() AND role::text = 'accountant')
    );
    EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- trigger لتحديث updated_at على المصروفات
DO $$ BEGIN
    CREATE TRIGGER expenses_updated_at BEFORE UPDATE ON expenses
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
    EXCEPTION WHEN duplicate_object THEN NULL; WHEN undefined_function THEN NULL;
END $$;


-- =====================================================================
-- 7) دوال RPC
-- =====================================================================

-- ─────────────────────────────────────────────────────────────────────
-- تسجيل دفعة على فاتورة — يحدّث amount_paid وحالة الفاتورة تلقائياً
-- ─────────────────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION record_invoice_payment(
    p_invoice_id     UUID,
    p_amount         NUMERIC,
    p_payment_method TEXT DEFAULT 'bank',
    p_reference      TEXT DEFAULT NULL,
    p_paid_at        DATE DEFAULT CURRENT_DATE,
    p_recorded_by    UUID DEFAULT NULL,
    p_notes          TEXT DEFAULT NULL
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_total      NUMERIC;
    v_paid       NUMERIC;
    v_status     TEXT;
    v_new_status TEXT;
    v_payment_id UUID;
BEGIN
    IF p_amount IS NULL OR p_amount <= 0 THEN
        RAISE EXCEPTION 'مبلغ الدفعة يجب أن يكون أكبر من صفر';
    END IF;

    SELECT total, COALESCE(amount_paid, 0), status
      INTO v_total, v_paid, v_status
      FROM invoices WHERE id = p_invoice_id
      FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'الفاتورة غير موجودة';
    END IF;

    IF v_status = 'cancelled' THEN
        RAISE EXCEPTION 'لا يمكن تحصيل فاتورة ملغاة';
    END IF;

    IF v_paid + p_amount > v_total + 0.01 THEN
        RAISE EXCEPTION 'المبلغ يتجاوز المتبقي على الفاتورة (المتبقي: %)', (v_total - v_paid);
    END IF;

    INSERT INTO invoice_payments (
        invoice_id, amount, payment_method, reference, paid_at, recorded_by, notes
    ) VALUES (
        p_invoice_id, p_amount, p_payment_method, p_reference,
        COALESCE(p_paid_at, CURRENT_DATE), p_recorded_by, p_notes
    ) RETURNING id INTO v_payment_id;

    v_paid := v_paid + p_amount;
    v_new_status := CASE
        WHEN v_paid >= v_total - 0.01 THEN 'paid'
        WHEN v_status = 'draft'       THEN 'sent'
        ELSE v_status
    END;

    UPDATE invoices
       SET amount_paid = v_paid,
           status      = v_new_status
     WHERE id = p_invoice_id;

    RETURN jsonb_build_object(
        'payment_id', v_payment_id,
        'invoice_id', p_invoice_id,
        'amount',     p_amount,
        'amount_paid', v_paid,
        'remaining',  GREATEST(v_total - v_paid, 0),
        'status',     v_new_status
    );
END;
$$;


-- ─────────────────────────────────────────────────────────────────────
-- كشف عمولات موظف — المستحق / المصروف / المتبقي
-- ─────────────────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION agent_commission_statement(
    p_agent_id UUID,
    p_from     DATE DEFAULT NULL,
    p_to       DATE DEFAULT NULL
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_earned  NUMERIC;
    v_paid    NUMERIC;
    v_pending NUMERIC;
    v_count   INT;
BEGIN
    -- المستحق = عمولات العمليات المعتمدة/المكتملة
    SELECT COALESCE(SUM(commission_amount), 0), COUNT(*)
      INTO v_earned, v_count
      FROM transactions
     WHERE agent_id = p_agent_id
       AND status IN ('approved', 'completed')
       AND (p_from IS NULL OR COALESCE(contract_date, created_at::date) >= p_from)
       AND (p_to   IS NULL OR COALESCE(contract_date, created_at::date) <= p_to);

    -- المصروف فعلياً
    SELECT COALESCE(SUM(commission_amount), 0)
      INTO v_paid
      FROM transactions
     WHERE agent_id = p_agent_id
       AND status IN ('approved', 'completed')
       AND commission_paid = true
       AND (p_from IS NULL OR COALESCE(contract_date, created_at::date) >= p_from)
       AND (p_to   IS NULL OR COALESCE(contract_date, created_at::date) <= p_to);

    v_pending := v_earned - v_paid;

    RETURN jsonb_build_object(
        'agent_id',    p_agent_id,
        'deals_count', v_count,
        'earned',      v_earned,
        'paid',        v_paid,
        'pending',     v_pending
    );
END;
$$;


-- ─────────────────────────────────────────────────────────────────────
-- إنشاء صرفية عمولة — يجمع العمولات غير المصروفة ويعلّمها كمدفوعة
-- ─────────────────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION create_commission_payout(
    p_agent_id       UUID,
    p_period_start   DATE DEFAULT NULL,
    p_period_end     DATE DEFAULT NULL,
    p_payment_method TEXT DEFAULT 'bank',
    p_reference      TEXT DEFAULT NULL,
    p_created_by     UUID DEFAULT NULL,
    p_notes          TEXT DEFAULT NULL
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_amount    NUMERIC;
    v_count     INT;
    v_payout_id UUID;
    v_payout_no TEXT;
BEGIN
    SELECT COALESCE(SUM(commission_amount), 0), COUNT(*)
      INTO v_amount, v_count
      FROM transactions
     WHERE agent_id = p_agent_id
       AND status IN ('approved', 'completed')
       AND COALESCE(commission_paid, false) = false
       AND (p_period_start IS NULL OR COALESCE(contract_date, created_at::date) >= p_period_start)
       AND (p_period_end   IS NULL OR COALESCE(contract_date, created_at::date) <= p_period_end);

    IF v_count = 0 THEN
        RAISE EXCEPTION 'لا توجد عمولات غير مصروفة لهذا الموظف في الفترة المحددة';
    END IF;

    v_payout_no := 'PAY-' || to_char(now(), 'YYYYMMDD-HH24MISS');

    INSERT INTO commission_payouts (
        payout_no, agent_id, amount, period_start, period_end,
        payment_method, reference, status, paid_at, created_by, notes
    ) VALUES (
        v_payout_no, p_agent_id, v_amount, p_period_start, p_period_end,
        p_payment_method, p_reference, 'paid', now(), p_created_by, p_notes
    ) RETURNING id INTO v_payout_id;

    UPDATE transactions
       SET commission_paid      = true,
           commission_payout_id = v_payout_id
     WHERE agent_id = p_agent_id
       AND status IN ('approved', 'completed')
       AND COALESCE(commission_paid, false) = false
       AND (p_period_start IS NULL OR COALESCE(contract_date, created_at::date) >= p_period_start)
       AND (p_period_end   IS NULL OR COALESCE(contract_date, created_at::date) <= p_period_end);

    RETURN jsonb_build_object(
        'payout_id',    v_payout_id,
        'payout_no',    v_payout_no,
        'agent_id',     p_agent_id,
        'amount',       v_amount,
        'deals_count',  v_count
    );
END;
$$;


-- ─────────────────────────────────────────────────────────────────────
-- التقرير المالي للفترة — إيرادات / عمولات / مصروفات / صافي الربح
-- ─────────────────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION finance_summary(
    p_from DATE DEFAULT NULL,
    p_to   DATE DEFAULT NULL
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_sales_volume   NUMERIC;
    v_gross_revenue  NUMERIC;
    v_deals_count    INT;
    v_invoiced       NUMERIC;
    v_collected      NUMERIC;
    v_outstanding    NUMERIC;
    v_expenses       NUMERIC;
    v_commissions_due NUMERIC;
    v_commissions_paid NUMERIC;
BEGIN
    -- حجم المبيعات وإيراد العمولات من العمليات المعتمدة
    SELECT COALESCE(SUM(amount), 0), COALESCE(SUM(commission_amount), 0), COUNT(*)
      INTO v_sales_volume, v_gross_revenue, v_deals_count
      FROM transactions
     WHERE status IN ('approved', 'completed')
       AND (p_from IS NULL OR COALESCE(contract_date, created_at::date) >= p_from)
       AND (p_to   IS NULL OR COALESCE(contract_date, created_at::date) <= p_to);

    -- عمولات الموظفين
    SELECT COALESCE(SUM(commission_amount) FILTER (WHERE COALESCE(commission_paid, false) = false), 0),
           COALESCE(SUM(commission_amount) FILTER (WHERE commission_paid = true), 0)
      INTO v_commissions_due, v_commissions_paid
      FROM transactions
     WHERE status IN ('approved', 'completed')
       AND (p_from IS NULL OR COALESCE(contract_date, created_at::date) >= p_from)
       AND (p_to   IS NULL OR COALESCE(contract_date, created_at::date) <= p_to);

    -- الفواتير
    SELECT COALESCE(SUM(total), 0), COALESCE(SUM(COALESCE(amount_paid, 0)), 0)
      INTO v_invoiced, v_collected
      FROM invoices
     WHERE status <> 'cancelled'
       AND (p_from IS NULL OR created_at::date >= p_from)
       AND (p_to   IS NULL OR created_at::date <= p_to);

    v_outstanding := GREATEST(v_invoiced - v_collected, 0);

    -- المصروفات المعتمدة/المدفوعة
    SELECT COALESCE(SUM(amount), 0)
      INTO v_expenses
      FROM expenses
     WHERE status IN ('approved', 'paid')
       AND (p_from IS NULL OR expense_date >= p_from)
       AND (p_to   IS NULL OR expense_date <= p_to);

    RETURN jsonb_build_object(
        'period_from',       p_from,
        'period_to',         p_to,
        'sales_volume',      v_sales_volume,
        'gross_revenue',     v_gross_revenue,
        'deals_count',       v_deals_count,
        'invoiced',          v_invoiced,
        'collected',         v_collected,
        'outstanding',       v_outstanding,
        'expenses',          v_expenses,
        'commissions_due',   v_commissions_due,
        'commissions_paid',  v_commissions_paid,
        'net_profit',        v_gross_revenue - v_expenses
    );
END;
$$;


-- =====================================================================
-- تم — الوحدة المالية جاهزة
-- =====================================================================
