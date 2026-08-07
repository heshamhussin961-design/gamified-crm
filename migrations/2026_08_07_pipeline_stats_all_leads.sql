-- ═══════════════════════════════════════════════════════════════
--  لوحة التحكم: كل الليدز — تراجع عن الهجرة اللي قبلها
-- ═══════════════════════════════════════════════════════════════
--
--  القسمة اللي المالك طالبها:
--
--    صفحة الليدز   → المسحوب بس        (شغل الفريق الحالي)
--    أرشيف الليدز  → غير المسحوب       (المخزون المتاح)
--    لوحة التحكم   → **الكل**          (حجم الشركة)
--
--  الهجرة اللي قبلها (`..._assigned_only.sql`) فلترت لوحة التحكم
--  كمان — وده غلط. الشاشات التلاتة بتجاوب على تلات أسئلة مختلفة،
--  ومش مفروض يطلعوا نفس الرقم.
--
--  ⚠️ فلتر واحد بس فضل: `is_active`. المعطّل هنا **مش** الأرشيف —
--  ده الـ٢٨ نسخة المكررة اللي اندمجت. عدّها معناه إن لوحة التحكم
--  بتقول إن عندك عملاء أكتر من اللي عندك فعلاً.

DROP FUNCTION IF EXISTS get_pipeline_stats();

CREATE OR REPLACE FUNCTION get_pipeline_stats()
RETURNS TABLE(status TEXT, count BIGINT) LANGUAGE sql STABLE AS $$
  SELECT leads.status, count(*)::BIGINT
    FROM leads
   WHERE leads.is_active
   GROUP BY leads.status;
$$;

-- بتفضل موجودة — الواجهة ممكن تعرض تقسيمة «مسحوب / أرشيف»
-- تحت الرقم الكلي.
CREATE OR REPLACE FUNCTION get_pool_count()
RETURNS BIGINT LANGUAGE sql STABLE AS $$
  SELECT count(*)::BIGINT FROM leads
   WHERE leads.is_active AND leads.assigned_to IS NULL;
$$;

CREATE OR REPLACE FUNCTION get_assigned_count()
RETURNS BIGINT LANGUAGE sql STABLE AS $$
  SELECT count(*)::BIGINT FROM leads
   WHERE leads.is_active AND leads.assigned_to IS NOT NULL;
$$;

DO $$
DECLARE all_n BIGINT; pool BIGINT; assigned BIGINT;
BEGIN
    SELECT sum(count) INTO all_n FROM get_pipeline_stats();
    SELECT get_pool_count()     INTO pool;
    SELECT get_assigned_count() INTO assigned;
    RAISE NOTICE '✅ لوحة التحكم : % ليد (الكل)', coalesce(all_n, 0);
    RAISE NOTICE '   صفحة الليدز : % (مسحوب)', assigned;
    RAISE NOTICE '   الأرشيف     : % (غير مسحوب)', pool;
    IF coalesce(all_n,0) <> assigned + pool THEN
        RAISE WARNING 'الأرقام مش بتجمع — %  <>  % + %', all_n, assigned, pool;
    END IF;
END $$;
