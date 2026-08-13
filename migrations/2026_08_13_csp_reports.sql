-- ════════════════════════════════════════════════════════════════
--  تقارير CSP — تخزين يعيش بعد النشر
--  2026-08-13
-- ════════════════════════════════════════════════════════════════
--
--  ⚠️ العطل اللي ده بيصلحه هو في شغل الصبح نفسه:
--
--  حطّينا هيدر `Content-Security-Policy-Report-Only` وراوت
--  `/api/csp-report` عشان نجمّع المخالفات أسبوع وبعدين نقرر إزاي
--  نشيل `unsafe-inline`. الراوت شغّال والهيدر طالع — بس التقارير
--  بتتكتب على `stdout` بتاع الكونتينر، و`docker compose up --build`
--  بيعمل كونتينر **جديد** كل مرة.
--
--  نشرنا ١٢ مرة النهاردة. عدد التقارير المتاحة دلوقتي: **صفر**.
--  يعني خطة «سيبها أسبوع وقرر بأرقام» مكانتش هتشتغل أصلاً — مفيش
--  أرقام كانت هتتجمع.
--
--  ─── ليه الجدول مجمّع مش سطر لكل تقرير ───
--
--  الراوت ده **عام ومن غير توثيق** بالضرورة — المتصفح بيبعت التقرير
--  من غير أي هيدرز مننا. سطر لكل تقرير معناه إن أي حد يقدر يكتب
--  ملايين الصفوف في قاعدتنا بحلقة `curl`.
--
--  المفتاح الفريد (directive + blocked + document) بيحوّل ده لتحديث
--  عدّاد: نفس المخالفة مليون مرة = **صف واحد** عدّاده مليون. الحجم
--  محدود بعدد المخالفات المختلفة (مئات)، مش بعدد الطلبات.
--
--  آمن لإعادة التشغيل.
-- ════════════════════════════════════════════════════════════════

BEGIN;

CREATE TABLE IF NOT EXISTS csp_reports (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  violated_directive text NOT NULL,
  blocked_uri        text NOT NULL DEFAULT '',
  document_uri       text NOT NULL DEFAULT '',
  script_sample      text,
  line_number        int,
  hits               bigint NOT NULL DEFAULT 1,
  first_seen         timestamptz NOT NULL DEFAULT now(),
  last_seen          timestamptz NOT NULL DEFAULT now()
);

-- المفتاح اللي بيحوّل الإدراج لتحديث عدّاد
CREATE UNIQUE INDEX IF NOT EXISTS uq_csp_reports_signature
  ON csp_reports (violated_directive, blocked_uri, document_uri);

CREATE INDEX IF NOT EXISTS idx_csp_reports_hits
  ON csp_reports (hits DESC);

COMMENT ON TABLE csp_reports IS
  'مخالفات CSP مجمّعة. صف لكل مخالفة مختلفة، مش لكل طلب.';

-- ─── التسجيل: إدراج أو زيادة عدّاد ───
--
-- دالة مش INSERT مباشر عشان الـupsert لازم يشتغل في نداء واحد.
-- `ON CONFLICT` على المفتاح الفريد هو اللي بيمنع تضخّم الجدول.
CREATE OR REPLACE FUNCTION record_csp_violation(
  p_directive text,
  p_blocked   text DEFAULT '',
  p_document  text DEFAULT '',
  p_sample    text DEFAULT NULL,
  p_line      int  DEFAULT NULL
) RETURNS void
LANGUAGE sql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
  INSERT INTO csp_reports (violated_directive, blocked_uri, document_uri,
                           script_sample, line_number)
  VALUES (left(p_directive, 120), left(coalesce(p_blocked, ''), 300),
          left(coalesce(p_document, ''), 300), left(p_sample, 200), p_line)
  ON CONFLICT (violated_directive, blocked_uri, document_uri) DO UPDATE
    SET hits      = csp_reports.hits + 1,
        last_seen = now(),
        -- أول عيّنة بتتحفظ؛ اللي بعدها مابيستبدلوهاش إلا لو كانت فاضية
        script_sample = coalesce(csp_reports.script_sample, EXCLUDED.script_sample);
$$;

REVOKE ALL ON FUNCTION record_csp_violation(text, text, text, text, int) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION record_csp_violation(text, text, text, text, int) TO alsaeb_api;


-- ─── سياسة الاحتفاظ: نفس دالة الأخطاء ───
-- ⚠️ المخالفة اللي مااتشافتش من ٣٠ يوم يا إما اتصلحت يا إما الصفحة
-- بتاعتها اتشالت. الإبقاء عليها بيخلّي القايمة تقرا أطول من الحقيقة.
CREATE OR REPLACE FUNCTION prune_system_error_logs(p_days int DEFAULT 30)
RETURNS int
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE n int; m int;
BEGIN
  DELETE FROM system_error_logs
  WHERE created_at < now() - make_interval(days => p_days);
  GET DIAGNOSTICS n = ROW_COUNT;

  DELETE FROM csp_reports
  WHERE last_seen < now() - make_interval(days => p_days);
  GET DIAGNOSTICS m = ROW_COUNT;

  RAISE NOTICE 'اتمسح % سجل خطأ و% مخالفة CSP أقدم من % يوم', n, m, p_days;
  RETURN n + m;
END;
$$;

REVOKE ALL ON FUNCTION prune_system_error_logs(int) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION prune_system_error_logs(int) TO alsaeb_api;

COMMIT;


-- ── الاستعلام اللي هتقرا بيه النتيجة بعد أسبوع ──
--
--   SELECT violated_directive, blocked_uri, hits, last_seen
--   FROM csp_reports ORDER BY hits DESC LIMIT 40;
--
-- لو `script-src` مالهاش أي صف بعد أسبوع من استخدام حقيقي، يبقى
-- المعالجات الـinline مش بتتفعّل فعليًا وشيل `unsafe-inline` أرخص
-- بكتير من المتوقّع.
