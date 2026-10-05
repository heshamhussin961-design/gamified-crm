-- لينك واتساب لكل موظف ولكل منصة (modules/ref_links.py) + صاحب الحملة الإعلانية.
-- طلب حسين للياسمين (٥ أكتوبر): العميل اللي جاي من فيديو/إعلان موظف يروحله هو،
-- مش يتوزّع على الأقل شغل.
CREATE TABLE IF NOT EXISTS employee_ref_codes (
    employee_id uuid PRIMARY KEY REFERENCES employees(id) ON DELETE CASCADE,
    code        text NOT NULL UNIQUE,
    created_at  timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE ad_campaigns ADD COLUMN IF NOT EXISTS owner_employee_id uuid REFERENCES employees(id) ON DELETE SET NULL;

DO $$
BEGIN
    GRANT SELECT, INSERT, UPDATE, DELETE ON employee_ref_codes TO alsaeb_api;
EXCEPTION WHEN undefined_object THEN
    NULL;
END $$;
