-- ============================================================
-- إصلاح انحراف قاعدة البيانات (schema drift)
--
-- ده اللي طلع ناقص فعلًا من قاعدة البيانات الحقيقية بعد الفحص
-- (verify_schema.sql) — عمودين بس:
--
--   1. employees.last_lead_assigned_at
--      الكود بيستخدمه في تدوير الليدز (round-robin) — بدونه الاستعلام بيفشل
--      وتوزيع الليدز التلقائي على الموظفين مابيشتغلش.
--
--   2. projects.is_active
--      بيستخدم في فلترة الحملات النشطة.
--
-- آمن تمامًا لإعادة التشغيل — لو العمود موجود بيتخطّاه.
-- ============================================================

DO $$ BEGIN ALTER TABLE employees ADD COLUMN last_lead_assigned_at timestamptz;
  EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN ALTER TABLE projects ADD COLUMN is_active boolean DEFAULT true;
  EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- فهرس لتسريع اختيار الموظف اللي جاله ليد من أطول وقت
CREATE INDEX IF NOT EXISTS idx_employees_last_assigned ON employees(last_lead_assigned_at);

-- الحملات الموجودة تبقى نشطة بشكل افتراضي
UPDATE projects SET is_active = true WHERE is_active IS NULL;
