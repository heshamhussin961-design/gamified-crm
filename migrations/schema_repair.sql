-- ============================================================
-- إصلاح انحراف قاعدة البيانات (schema drift)
-- أعمدة الكود بيستخدمها وكانت ناقصة من schema_local.sql.
-- آمن تمامًا لإعادة التشغيل — لو العمود موجود بيتخطّاه.
-- ============================================================

-- تدوير الليدز (round-robin) — كان بيفشل بدون العمود ده
DO $$ BEGIN ALTER TABLE employees ADD COLUMN last_lead_assigned_at timestamptz;
  EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- الفواتير/الاشتراكات
DO $$ BEGIN ALTER TABLE employees ADD COLUMN organization_id uuid;
  EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- تاريخ توزيع الليد
DO $$ BEGIN ALTER TABLE leads ADD COLUMN assigned_at timestamptz;
  EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- تفعيل/تعطيل الحملات
DO $$ BEGIN ALTER TABLE projects ADD COLUMN is_active boolean DEFAULT true;
  EXCEPTION WHEN duplicate_column THEN NULL; END $$;

CREATE INDEX IF NOT EXISTS idx_employees_last_assigned ON employees(last_lead_assigned_at);
