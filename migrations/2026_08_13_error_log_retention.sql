-- ════════════════════════════════════════════════════════════════
--  تنظيف جدول الأخطاء + سياسة احتفاظ + إصلاح إحصاءات المخطّط
--  2026-08-13
-- ════════════════════════════════════════════════════════════════
--
--  ثلاث مشاكل مقيسة على الإنتاج:
--
--  ١. `system_error_logs` = ١٢٢ ميجا من إجمالي ١٤٧ ميجا للقاعدة كلها
--     (٨٣٪). ٧٧,٤٢٧ صف، منهم ٧٧,٣٦٠ ردود 404 لبوتات بتدوّر على
--     `/wp-admin` و`/index.php` — كل واحدة معاها traceback بايثون
--     كامل. الباگ نفسه **متصلّح** (فيه فلتر 4xx في
--     `handle_global_exception` — عشان كده التسجيل وقف ٢٣ يوليو)،
--     بس الزبالة القديمة ماتمسحتش ومفيش سياسة احتفاظ، يعني أخطاء
--     الـ5xx الحقيقية هتتراكم بنفس الطريقة للأبد.
--
--  ⚠️ الطلب الأصلي كان `WHERE status_code BETWEEN 400 AND 499` —
--     العمود ده **مش موجود**. أعمدة الجدول: id, created_at,
--     error_message, error_stack, endpoint, method, user_id,
--     ip_address, user_agent, organization_id. الفلتر اتبنى على
--     `error_message` واتحقّقنا منه: ٧٧,٣٦٠ من ٧٧,٤٢٧ بيطابقوا.
--
--  ٢. المخطّط شايف أرقام غلط: `leads` عنده ٥ صفوف في الإحصاءات
--     والحقيقة ١٠,٤٩١، و`last_autoanalyze` = NULL على الاتنين —
--     يعني عمرهم ما اتحللوا ولا مرة. المخطّط بيختار خطة لجدول فيه
--     ٥ صفوف وهو بيقرا من ١٠,٥٠٠.
--
--  ٣. مفيش فهرس على `created_at` — وسياسة الاحتفاظ نفسها بتفلتر بيه.
--
--  آمن لإعادة التشغيل.
-- ════════════════════════════════════════════════════════════════

BEGIN;

-- ١. مسح ردود الـ4xx (بوتات) — مش أخطاء نظام أصلاً
DELETE FROM system_error_logs WHERE error_message ~ '^4[0-9][0-9] ';

-- ٣. الفهرس اللي سياسة الاحتفاظ هتشتغل عليه
CREATE INDEX IF NOT EXISTS idx_system_error_logs_created
  ON system_error_logs (created_at DESC);

-- ٢. سياسة الاحتفاظ — دالة، لأن pg_cron **مش متاح** على السيرفر ده
--    (pg_available_extensions مرجّعش أي صف). كرون النظام بيناديها.
CREATE OR REPLACE FUNCTION prune_system_error_logs(p_days int DEFAULT 30)
RETURNS int
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE n int;
BEGIN
  DELETE FROM system_error_logs
  WHERE created_at < now() - make_interval(days => p_days);
  GET DIAGNOSTICS n = ROW_COUNT;
  RAISE NOTICE 'اتمسح % سجل أقدم من % يوم', n, p_days;
  RETURN n;
END;
$$;

REVOKE ALL ON FUNCTION prune_system_error_logs(int) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION prune_system_error_logs(int) TO alsaeb_api;

COMMENT ON FUNCTION prune_system_error_logs(int) IS
  'بيمسح سجلات الأخطاء الأقدم من p_days. بيتنادى من كرون النظام يوميًا.';

COMMIT;


-- ⚠️ الجذر الحقيقي لمشكلة الإحصاءات: `ANALYZE` مرة واحدة بيصلّح
-- النهاردة بس. الإعدادات دي بتخلّي autovacuum يلحق الجدولين فعليًا
-- بدل ما يفضل مستنيهم يوصلوا لعتبة ٢٠٪ الافتراضية.
ALTER TABLE leads             SET (autovacuum_analyze_scale_factor = 0.02,
                                   autovacuum_vacuum_scale_factor  = 0.05);
ALTER TABLE system_error_logs SET (autovacuum_analyze_scale_factor = 0.05);


-- ════════════════════════════════════════════════════════════════
--  ⚠️ VACUUM ممنوع جوّه معاملة — شغّل السطرين دول **لوحدهم**:
--
--   docker exec alsaeb-postgres psql -U alsaeb -d alsaeb \
--     -c "VACUUM FULL ANALYZE system_error_logs;" \
--     -c "VACUUM ANALYZE leads;"
--
--  FULL على system_error_logs عشان الـ١٢٢ ميجا ترجع للقرص فعلاً —
--  الـVACUUM العادي بيسيب المساحة محجوزة للجدول. بيقفل الجدول، بس
--  هو فاضي تقريبًا بعد المسح فوق فالقفل ثواني.
-- ════════════════════════════════════════════════════════════════
