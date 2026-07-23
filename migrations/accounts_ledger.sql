-- ============================================================
-- دفتر الحسابات: إيرادات + مصروفات مفصّلة (بند/فئة/طريقة دفع/حالة/من أضاف)
-- آمن لإعادة التشغيل (idempotent).
-- ============================================================

-- ── حقول إضافية على المصروفات ──
DO $$ BEGIN ALTER TABLE expenses ADD COLUMN label text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE expenses ADD COLUMN payment_method text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE expenses ADD COLUMN status text DEFAULT 'paid'; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- ── دفتر الإيرادات ──
CREATE TABLE IF NOT EXISTS revenues (
  id            uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at    timestamptz DEFAULT now(),
  label         text,                       -- البند
  category      text NOT NULL DEFAULT 'other',
  amount        numeric(15,2) NOT NULL DEFAULT 0,
  currency      text DEFAULT 'AED',
  entry_date    date DEFAULT CURRENT_DATE,
  payment_method text,                      -- طريقة الدفع
  status        text DEFAULT 'paid',        -- paid | pending | cancelled
  note          text,
  lead_id       uuid REFERENCES leads(id) ON DELETE SET NULL,
  transaction_id uuid REFERENCES transactions(id) ON DELETE SET NULL,
  created_by    uuid REFERENCES employees(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_revenues_date ON revenues(entry_date);
CREATE INDEX IF NOT EXISTS idx_revenues_status ON revenues(status);
CREATE INDEX IF NOT EXISTS idx_revenues_category ON revenues(category);
