-- ═══════════════════════════════════════════════════════════════
--  لغة الموظف
-- ═══════════════════════════════════════════════════════════════
--
--  الواجهة بتترجم في المتصفح، فالسيرفر مكانش محتاج يعرف اللغة.
--  الإشعارات كسرت الافتراض ده — بتروح من السيرفر لتليفون الموظف
--  على طول، فالموظف الشغّال إنجليزي كان بيلاقي واجهة إنجليزي
--  وإشعارات عربي.
--
--  الافتراضي `ar`: ده اللي كل الفريق شغّال بيه دلوقتي، والترحيل
--  مايغيّرش سلوك أي حد لحد ما يدوس زرار اللغة بنفسه.
--
--  آمن يتشغّل أكتر من مرة.

ALTER TABLE employees
  ADD COLUMN IF NOT EXISTS language text NOT NULL DEFAULT 'ar';

DO $$
BEGIN
  ALTER TABLE employees
    ADD CONSTRAINT employees_language_check CHECK (language IN ('ar', 'en'));
EXCEPTION
  WHEN duplicate_object THEN NULL;
END $$;

-- التأكيد
SELECT language, count(*) FROM employees GROUP BY language;
