-- ══════════════════════════════════════════════════════════════
--  مين ضاف الليد؟
-- ══════════════════════════════════════════════════════════════
--
--  الجدول كان بيحفظ `assigned_to` (مين شغّال عليه دلوقتي) وبس.
--  ومين **كتبه** أصلاً مكانش متسجّل في أي مكان:
--
--    · `actions_log` نوعه enum ثابت ومفيهوش `lead_created`.
--    · `admin_audit_log` بيسجّل الإنشاء بس بيتقلّم كل فترة،
--      ومربوط بالأدمن مش بكل الموظفين.
--
--  والفرق بينهم حقيقي: المندوب يضيف ليد، المدير يحوّله لزميله،
--  وبعد شهر محدش يعرف مين اللي جابه. ومع العمولات ده بيبقى خلاف.
--
--  ⚠️ الليدز القديمة هتفضل NULL — مفيش مصدر نستنتج منه مين ضافها.
--  الواجهة بتعرض «—» في الحالة دي، مش اسم غلط.
--
--  التشغيل:
--    docker exec -i alsaeb-postgres psql -U alsaeb -d alsaeb \
--        < migrations/leads_created_by.sql
--    docker restart alsaeb-postgrest      ← **لازم**، PostgREST
--                                            بيخزّن شكل الجدول
-- ══════════════════════════════════════════════════════════════

ALTER TABLE leads
    ADD COLUMN IF NOT EXISTS created_by UUID REFERENCES employees(id) ON DELETE SET NULL;

COMMENT ON COLUMN leads.created_by IS
    'الموظف اللي ضاف الليد. NULL = جاي من النظام (استيراد/ويبهوك/بوت) أو ليد قديم قبل أغسطس ٢٠٢٦.';

-- الاستعلام المتوقع: «ليدز الموظف ده اللي هو ضافها» — فهرس جزئي
-- عشان مانفهرسش الـNULL (وهي الأغلبية في الليدز القديمة).
CREATE INDEX IF NOT EXISTS idx_leads_created_by
    ON leads (created_by) WHERE created_by IS NOT NULL;
