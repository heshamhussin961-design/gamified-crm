-- ═══════════════════════════════════════════════════════════════
--  إحصائيات المسار: المسحوب والنشط بس
-- ═══════════════════════════════════════════════════════════════
--
--  الدالة القديمة كانت:
--      SELECT status, count(*) FROM leads GROUP BY status;
--
--  من غير أي فلتر. يعني كانت بتعدّ:
--    • الـ٩,٧٥٤ ليد اللي لسه في الأرشيف ومحدش شغّال عليهم
--    • والـ٢٨ نسخة المعطّلة اللي اندمجت
--
--  فالداشبورد كان بيقول ١٠,٤٨٠ وشاشة الليدز بتقول ٦٩٨. الرقمين
--  صح كل واحد في سياقه — بس اللي بيبص على الاتنين مش عارف أنهي
--  واحد يصدّق، **ومعدل التحويل بيتحسب على المقام الغلط**:
--  صفقة واحدة من ٧٠٠ = ٠.١٪، ومن ١٠,٤٨٠ = ٠.٠١٪. الرقم التاني
--  بيخلّي فريق شغّال يبان كأنه واقف.
--
--  ⚠️ عدد الأرشيف **مش بيضيع** — هو ظاهر بالخط العريض على صفحة
--  «أرشيف الليدز» وفي تبويب «المخزن»، وده مكانه الصح.

DROP FUNCTION IF EXISTS get_pipeline_stats();

CREATE OR REPLACE FUNCTION get_pipeline_stats()
RETURNS TABLE(status TEXT, count BIGINT) LANGUAGE sql STABLE AS $$
  SELECT leads.status, count(*)::BIGINT
    FROM leads
   WHERE leads.is_active
     AND leads.assigned_to IS NOT NULL
   GROUP BY leads.status;
$$;

-- عدد الأرشيف لوحده — عشان يتعرض جنبه بدل ما يختفي
CREATE OR REPLACE FUNCTION get_pool_count()
RETURNS BIGINT LANGUAGE sql STABLE AS $$
  SELECT count(*)::BIGINT FROM leads
   WHERE leads.is_active AND leads.assigned_to IS NULL;
$$;

DO $$
DECLARE assigned BIGINT; pool BIGINT;
BEGIN
    SELECT sum(count) INTO assigned FROM get_pipeline_stats();
    SELECT get_pool_count() INTO pool;
    RAISE NOTICE '✅ المسار (مسحوب ونشط): % ليد', coalesce(assigned, 0);
    RAISE NOTICE '   الأرشيف: % ليد', pool;
END $$;
