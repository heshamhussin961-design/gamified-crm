-- ============================================================
-- تحقق من قاعدة البيانات الحقيقية: إيه الناقص فعلًا؟
-- سكربت قراءة فقط — مش بيعدّل أي حاجة.
-- الاستخدام:
--   docker exec -i alsaeb-postgres psql -U alsaeb -d alsaeb < migrations/verify_schema.sql
-- ============================================================

\pset border 2

-- ── (1) الجداول اللي الكود محتاجها: موجودة ولا لأ؟ ──
\echo '=== الجداول المطلوبة ==='
WITH required(t) AS (VALUES
  ('leads'),('employees'),('projects'),('listings'),('owners'),('offplan_projects'),
  ('transactions'),('documents'),('quests'),('actions_log'),('activity_feed'),
  ('admin_audit_log'),('lead_status_history'),('notifications'),('attendance'),
  ('expenses'),('revenues'),('offers'),('offer_items'),('personal_records'),
  ('partnerships'),('shared_leads'),('device_tokens'),('lead_notes'),
  ('external_sales'),('developers'),('lead_return_log'),('ad_campaigns'),
  ('wa_accounts'),('wa_messages'),('store_items'),('employee_purchases'),
  ('badges'),('user_badges')
)
SELECT r.t AS "الجدول",
       CASE WHEN c.table_name IS NULL THEN '❌ ناقص' ELSE '✅ موجود' END AS "الحالة"
FROM required r
LEFT JOIN information_schema.tables c
       ON c.table_name = r.t AND c.table_schema = 'public'
ORDER BY (c.table_name IS NULL) DESC, r.t;

-- ── (2) الأعمدة المهمة اللي الكود بيعتمد عليها ──
\echo ''
\echo '=== الأعمدة الحرجة ==='
WITH required(t, c) AS (VALUES
  ('leads','assigned_at'),('leads','released_at'),('leads','released_by'),
  ('leads','bedrooms'),('leads','nationality'),('leads','property_type'),
  ('leads','budget'),('leads','preferred_location'),('leads','utm_campaign'),
  ('leads','facebook_form_id'),('leads','phone_clean'),('leads','is_active'),
  ('leads','developer'),('leads','imported_from'),('leads','quality'),
  ('leads','lead_score'),
  -- ملحوظة: pinned_note مش عمود — بيتحسب من lead_notes (is_pinned)
  ('lead_notes','is_pinned'),('lead_notes','note_text'),
  ('employees','phone'),('employees','work_email'),('employees','job_title'),
  ('employees','brn_number'),('employees','whatsapp'),('employees','avatar_url'),
  ('employees','last_lead_assigned_at'),('employees','organization_id'),
  ('projects','is_active'),
  ('transactions','payment_status'),('transactions','due_date'),
  ('transactions','collected_amount'),('transactions','collected_date'),
  ('transactions','payment_method'),('transactions','commission_amount'),
  ('expenses','label'),('expenses','payment_method'),('expenses','status'),
  ('lead_status_history','employee_id'),('lead_status_history','reason')
)
SELECT r.t AS "الجدول", r.c AS "العمود",
       CASE WHEN k.column_name IS NULL THEN '❌ ناقص' ELSE '✅ موجود' END AS "الحالة"
FROM required r
LEFT JOIN information_schema.columns k
       ON k.table_name = r.t AND k.column_name = r.c AND k.table_schema = 'public'
ORDER BY (k.column_name IS NULL) DESC, r.t, r.c;

-- ── (3) ملخص سريع ──
\echo ''
\echo '=== ملخص ==='
SELECT
  (SELECT count(*) FROM information_schema.tables WHERE table_schema='public') AS "عدد الجداول",
  (SELECT count(*) FROM information_schema.columns WHERE table_schema='public') AS "عدد الأعمدة",
  (SELECT count(*) FROM leads) AS "عدد الليدز",
  (SELECT count(*) FROM employees) AS "عدد الموظفين";
