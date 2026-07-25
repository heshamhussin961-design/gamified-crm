-- ============================================================
-- الملفات الشخصية والمستندات (موظفين + عملاء)
-- بيانات حسّاسة — الوصول للأدمن فقط (مطبّق في طبقة التطبيق).
-- آمن لإعادة التشغيل (idempotent).
-- ============================================================

CREATE TABLE IF NOT EXISTS personal_records (
  id                uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at        timestamptz DEFAULT now(),
  updated_at        timestamptz DEFAULT now(),

  -- صاحب الملف: موظف أو عميل (واحد بس بيتملّي)
  subject_type      text NOT NULL CHECK (subject_type IN ('employee','lead')),
  employee_id       uuid REFERENCES employees(id) ON DELETE CASCADE,
  lead_id           uuid REFERENCES leads(id) ON DELETE CASCADE,

  -- ── بيانات شخصية ──
  date_of_birth     date,
  nationality       text,
  gender            text,
  marital_status    text,
  address           text,
  personal_email    text,
  emergency_name    text,
  emergency_phone   text,
  emergency_relation text,

  -- ── الجواز ──
  passport_no       text,
  passport_country  text,
  passport_issue    date,
  passport_expiry   date,

  -- ── الهوية الإماراتية ──
  emirates_id_no    text,
  emirates_id_expiry date,

  -- ── الإقامة / الفيزا ──
  visa_no           text,
  visa_type         text,
  visa_expiry       date,
  labour_card_no    text,
  labour_card_expiry date,

  -- ── بيانات وظيفية ومالية (موظفين) ──
  hire_date         date,
  contract_type     text,
  contract_expiry   date,
  basic_salary      numeric(12,2),
  allowances        numeric(12,2),
  commission_pct    numeric(5,2),
  bank_name         text,
  iban              text,
  account_holder    text,

  -- ── بيانات مالية (عملاء — للتمويل العقاري) ──
  monthly_income    numeric(12,2),
  employer_name     text,
  credit_note       text,

  notes             text,
  created_by        uuid REFERENCES employees(id) ON DELETE SET NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_personal_employee ON personal_records(employee_id) WHERE employee_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_personal_lead ON personal_records(lead_id) WHERE lead_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_personal_passport_exp ON personal_records(passport_expiry);
CREATE INDEX IF NOT EXISTS idx_personal_eid_exp ON personal_records(emirates_id_expiry);
CREATE INDEX IF NOT EXISTS idx_personal_visa_exp ON personal_records(visa_expiry);
