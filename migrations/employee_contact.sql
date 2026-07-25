-- ============================================================
-- بيانات التواصل للموظف (تظهر في عروض العقارات وتوقيع الموظف)
-- آمن لإعادة التشغيل (idempotent).
-- ============================================================

DO $$ BEGIN ALTER TABLE employees ADD COLUMN phone text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE employees ADD COLUMN work_email text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE employees ADD COLUMN job_title text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE employees ADD COLUMN brn_number text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
