-- ════════════════════════════════════════════════════════════════
--  سجل النشاط — مين فتح إيه وامتى وقعد قد إيه
--  2026-08-15
-- ════════════════════════════════════════════════════════════════
--
--  ⚠️ السبب: حسين سأل «عمر دخل عمل إيه بالظبط؟» ومكانش فيه إجابة.
--  اللي قدرنا نطلعه كان ٧ صفوف من `rate_limit_log` (بيسجّل المسارات
--  المحدودة بمعدّل بس) — طلع إنه دخل دقيقة و١١ ثانية وفتح شاشة
--  الليدز ٣ مرات. أي حاجة تانية عملها كانت هتضيع.
--
--  الموجود قبل ده وليه مش كفاية:
--    `actions_log`      → الأفعال اللي بتدّي XP بس (مكالمة، واتساب)
--    `admin_audit_log`  → أفعال الأدمن الحساسة بس
--    `rate_limit_log`   → المسارات المحدودة، وبيتنضّف
--    `lead_views`       → فتح الليدز بس
--    `last_seen_at`     → آخر لحظة بس، من غير أي تفصيل
--
--  ─── الحجم ───
--
--  قِسنا من لوجات nginx: ~٨,٠٠٠ طلب/يوم، منهم ٤,٢٦٧ تقارير CSP
--  (المتصفح مش المستخدم) و١,٢٠٦ من عاصفة 403 اتصلّحت. الباقي
--  ~٢,٥٠٠ طلب حقيقي.
--
--  بنسجّل الطلبات الموثّقة بس وبنستثني الاستطلاع المتكرر
--  (إشعارات، heartbeat، presence…) عن طريق `_ACT_DENY` الموجود
--  أصلاً في `app.py`. المتوقّع ~١,٥٠٠–٢,٠٠٠ صف/يوم = ~٦٠ ألف/شهر.
--  مع الاحتفاظ ٩٠ يوم، الجدول بيستقر حوالي ١٨٠ ألف صف.
--
--  آمن لإعادة التشغيل.
-- ════════════════════════════════════════════════════════════════

BEGIN;

CREATE TABLE IF NOT EXISTS activity_log (
  id           bigserial PRIMARY KEY,
  employee_id  uuid NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
  method       text NOT NULL,
  path         text NOT NULL,
  status       int,
  duration_ms  int,
  ip_address   text,
  user_agent   text,
  created_at   timestamptz NOT NULL DEFAULT now(),
  organization_id uuid DEFAULT '00000000-0000-0000-0000-000000000001'
);

-- الاستعلام الأساسي: نشاط موظف معيّن مرتّب بالوقت
CREATE INDEX IF NOT EXISTS idx_activity_emp_time
  ON activity_log (employee_id, created_at DESC);

-- للتنضيف وللعرض العام
CREATE INDEX IF NOT EXISTS idx_activity_time
  ON activity_log (created_at DESC);

COMMENT ON TABLE activity_log IS
  'كل طلب موثّق من أي موظف. للعرض المقصور على المالك.';
COMMENT ON COLUMN activity_log.duration_ms IS
  'زمن معالجة الطلب — بيوضّح الطلبات البطيئة كمان مش النشاط بس.';

-- ─── الاحتفاظ ───
-- ⚠️ من غير ده الجدول بينمو للأبد. ٩٠ يوم كفاية للسؤال اللي
-- الجدول اتعمل عشانه («فلان عمل إيه الشهر ده؟») من غير ما نخزّن
-- سنين من الحركة.
CREATE OR REPLACE FUNCTION prune_activity_log(p_days int DEFAULT 90)
RETURNS int
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE n int;
BEGIN
  DELETE FROM activity_log WHERE created_at < now() - make_interval(days => p_days);
  GET DIAGNOSTICS n = ROW_COUNT;
  RAISE NOTICE 'اتمسح % سطر نشاط أقدم من % يوم', n, p_days;
  RETURN n;
END;
$$;

REVOKE ALL ON FUNCTION prune_activity_log(int) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION prune_activity_log(int) TO alsaeb_api;

COMMIT;


-- ── جلسات الموظف: تجميع الطلبات المتقاربة في «جلسة» ──
--
-- السؤال «قعد قد إيه؟» مالوش إجابة مباشرة — الويب مافيهوش «خروج».
-- بنعرّف الجلسة: طلبات بينها أقل من ٣٠ دقيقة. الفجوة الأكبر من كده
-- تبدأ جلسة جديدة.
--
-- ⚠️ المدة دي **نشاط** مش وقت فتح المتصفح: لو ساب الشاشة مفتوحة
-- من غير ما يعمل حاجة، مش هتتحسب. وده الصح — الرقم اللي يهم هو
-- الشغل مش الجلوس.
CREATE OR REPLACE FUNCTION employee_sessions(
  p_employee uuid,
  p_days     int DEFAULT 7,
  p_gap_min  int DEFAULT 30
) RETURNS TABLE (
  بداية      timestamptz,
  نهاية      timestamptz,
  دقايق      numeric,
  طلبات      bigint,
  مسارات     text[]
)
LANGUAGE sql
STABLE
AS $$
  WITH ordered AS (
    SELECT created_at, path,
           CASE WHEN created_at - lag(created_at) OVER (ORDER BY created_at)
                     > make_interval(mins => p_gap_min)
                THEN 1 ELSE 0 END AS is_new
    FROM activity_log
    WHERE employee_id = p_employee
      AND created_at >= now() - make_interval(days => p_days)
  ), grouped AS (
    SELECT *, sum(is_new) OVER (ORDER BY created_at) AS session_id FROM ordered
  )
  SELECT min(created_at), max(created_at),
         round(extract(epoch FROM max(created_at) - min(created_at)) / 60.0, 1),
         count(*),
         (array_agg(DISTINCT path))[1:12]
  FROM grouped GROUP BY session_id ORDER BY 1 DESC;
$$;

REVOKE ALL ON FUNCTION employee_sessions(uuid, int, int) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION employee_sessions(uuid, int, int) TO alsaeb_api;
