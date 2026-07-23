-- ============================================================
-- نظام الحسابات المالي المتكامل — التحصيل + المصروفات
-- آمن لإعادة التشغيل (idempotent). شغّله مرة واحدة على قاعدة البيانات.
-- ============================================================

-- ── (1) حقول التحصيل على العمليات ──
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN payment_status text DEFAULT 'due'; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN due_date date; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN collected_amount numeric(15,2) DEFAULT 0; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN collected_date date; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN payment_method text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- قيم payment_status المسموحة: due (مستحق) / partial (جزئي) / collected (محصّل) / overdue (متأخر) / cancelled (ملغي)
DO $$ BEGIN
  ALTER TABLE transactions ADD CONSTRAINT chk_txn_payment_status
    CHECK (payment_status IN ('due','partial','collected','overdue','cancelled'));
EXCEPTION WHEN duplicate_object THEN NULL; WHEN others THEN NULL; END $$;

CREATE INDEX IF NOT EXISTS idx_txn_payment_status ON transactions(payment_status);
CREATE INDEX IF NOT EXISTS idx_txn_due_date ON transactions(due_date);

-- ── (2) جدول المصروفات (يتأكد إنه موجود للنشرات الجديدة) ──
CREATE TABLE IF NOT EXISTS expenses (
  id            uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at    timestamptz DEFAULT now(),
  category      text NOT NULL DEFAULT 'other',
  amount        numeric(15,2) NOT NULL DEFAULT 0,
  currency      text DEFAULT 'AED',
  expense_date  date DEFAULT CURRENT_DATE,
  note          text,
  created_by    uuid REFERENCES employees(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(expense_date);
CREATE INDEX IF NOT EXISTS idx_expenses_category ON expenses(category);
