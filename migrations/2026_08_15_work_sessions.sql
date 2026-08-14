-- ════════════════════════════════════════════════════════════════
--  جلسات العمل — «دخل امتى وقعد قد إيه»
--  2026-08-15
-- ════════════════════════════════════════════════════════════════
--
--  ⚠️ ليه جدول منفصل عن `activity_log`؟
--
--  `employee_sessions()` بتحسب الجلسات **وقت السؤال** من الصفوف
--  الخام — كويسة للعرض، بس مالهاش ذاكرة. والإشعار محتاج ذاكرة:
--  لازم نعرف «الجلسة دي بعتنا عنها إشعار قبل كده ولا لأ»، وإلا
--  الكرون هيبعت نفس الملخّص كل ٥ دقايق للأبد.
--
--  الجدول ده هو الذاكرة دي.
--
--  ─── تعريف الجلسة ───
--  طلبات بينها أقل من ٣٠ دقيقة. فجوة أكبر = جلسة جديدة.
--
--  ⚠️ المدة **نشاط** مش وقت فتح المتصفح — الويب مافيهوش «خروج».
--  لو الموظف ساب الشاشة مفتوحة من غير ما يعمل حاجة، الوقت ده
--  مابيتحسبش. وده الصح: الرقم اللي يهم هو الشغل مش الجلوس.
--
--  آمن لإعادة التشغيل.
-- ════════════════════════════════════════════════════════════════

BEGIN;

CREATE TABLE IF NOT EXISTS work_sessions (
  id              bigserial PRIMARY KEY,
  employee_id     uuid NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
  started_at      timestamptz NOT NULL DEFAULT now(),
  last_seen_at    timestamptz NOT NULL DEFAULT now(),
  requests        int NOT NULL DEFAULT 1,
  -- إشعار «خرج» اتبعت؟ من غير العلم ده الكرون بيعيد نفس الملخّص
  -- كل ٥ دقايق للأبد.
  ended_notified  boolean NOT NULL DEFAULT false,
  organization_id uuid DEFAULT '00000000-0000-0000-0000-000000000001'
);

-- الاستعلام الساخن: «فيه جلسة مفتوحة للموظف ده؟» — بيتنادى مع كل طلب
CREATE INDEX IF NOT EXISTS idx_work_sessions_open
  ON work_sessions (employee_id, last_seen_at DESC);

-- استعلام الكرون: الجلسات اللي سكتت ولسه مابعتناش عنها
CREATE INDEX IF NOT EXISTS idx_work_sessions_pending
  ON work_sessions (last_seen_at) WHERE NOT ended_notified;

COMMENT ON TABLE work_sessions IS
  'جلسات عمل الموظفين — للإشعارات وللعرض. الجلسة = طلبات بينها أقل من ٣٠ دقيقة.';


-- ─── تسجيل نشاط + فتح/تمديد الجلسة في نداء واحد ───
--
-- ⚠️ نداء واحد مش تلاتة: الدالة دي بتتنادى مع **كل** طلب موثّق.
-- لو عملناها بقراءة ثم كتابة من بايثون، كل نداء في النظام بيبقى
-- ٣ رحلات للقاعدة بدل واحدة — وده تحت الحِمل بيبان.
--
-- بترجّع `true` لو دي **جلسة جديدة** (يعني الموظف لسه داخل)،
-- عشان اللي بينده يبعت إشعار «دخل».
CREATE OR REPLACE FUNCTION touch_work_session(
  p_employee uuid,
  p_gap_min  int DEFAULT 30
) RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE v_id bigint;
BEGIN
  SELECT id INTO v_id FROM work_sessions
  WHERE employee_id = p_employee
    AND last_seen_at > now() - make_interval(mins => p_gap_min)
  ORDER BY last_seen_at DESC LIMIT 1;

  IF v_id IS NOT NULL THEN
    UPDATE work_sessions
    SET last_seen_at = now(), requests = requests + 1
    WHERE id = v_id;
    RETURN false;                      -- جلسة مستمرة
  END IF;

  INSERT INTO work_sessions (employee_id) VALUES (p_employee);
  RETURN true;                         -- جلسة جديدة → ابعت «دخل»
END;
$$;

REVOKE ALL ON FUNCTION touch_work_session(uuid, int) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION touch_work_session(uuid, int) TO alsaeb_api;


-- ─── الجلسات اللي خلصت ولسه محتاجة إشعار «خرج» ───
--
-- بيرجّع ملخّص جاهز: المدة والطلبات وأهم المسارات وهل عمل شغل
-- حقيقي (مكالمة/واتساب) ولا فتح وخرج.
CREATE OR REPLACE FUNCTION pending_session_summaries(p_gap_min int DEFAULT 30)
RETURNS TABLE (
  session_id   bigint,
  employee_id  uuid,
  employee_name text,
  started_at   timestamptz,
  ended_at     timestamptz,
  minutes      numeric,
  requests     int,
  top_paths    text[],
  real_work    bigint
)
LANGUAGE sql
STABLE
AS $$
  SELECT s.id, s.employee_id, coalesce(e.full_name, e.email),
         s.started_at, s.last_seen_at,
         round(extract(epoch FROM s.last_seen_at - s.started_at) / 60.0, 1),
         s.requests,
         (SELECT array_agg(DISTINCT a.path)
            FROM activity_log a
           WHERE a.employee_id = s.employee_id
             AND a.created_at BETWEEN s.started_at AND s.last_seen_at),
         (SELECT count(*) FROM actions_log al
           WHERE al.employee_id = s.employee_id
             AND al.created_at BETWEEN s.started_at AND s.last_seen_at)
  FROM work_sessions s
  JOIN employees e ON e.id = s.employee_id
  WHERE NOT s.ended_notified
    AND s.last_seen_at < now() - make_interval(mins => p_gap_min);
$$;

REVOKE ALL ON FUNCTION pending_session_summaries(int) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION pending_session_summaries(int) TO alsaeb_api;


CREATE OR REPLACE FUNCTION mark_session_notified(p_session bigint)
RETURNS void
LANGUAGE sql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
  UPDATE work_sessions SET ended_notified = true WHERE id = p_session;
$$;

REVOKE ALL ON FUNCTION mark_session_notified(bigint) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION mark_session_notified(bigint) TO alsaeb_api;


-- ─── ملخّص لكل موظف — للصفحة ───
CREATE OR REPLACE FUNCTION employee_activity_overview(p_days int DEFAULT 7)
RETURNS TABLE (
  employee_id   uuid,
  employee_name text,
  role          text,
  sessions      bigint,
  total_minutes numeric,
  requests      bigint,
  last_seen     timestamptz,
  real_actions  bigint
)
LANGUAGE sql
STABLE
AS $$
  SELECT e.id, coalesce(e.full_name, e.email), e.role::text,
         count(DISTINCT s.id),
         coalesce(round(sum(extract(epoch FROM s.last_seen_at - s.started_at)) / 60.0, 1), 0),
         coalesce(sum(s.requests), 0),
         max(s.last_seen_at),
         (SELECT count(*) FROM actions_log al
           WHERE al.employee_id = e.id
             AND al.created_at >= now() - make_interval(days => p_days))
  FROM employees e
  LEFT JOIN work_sessions s
         ON s.employee_id = e.id
        AND s.started_at >= now() - make_interval(days => p_days)
  WHERE e.is_active
  GROUP BY e.id, e.full_name, e.email, e.role
  ORDER BY max(s.last_seen_at) DESC NULLS LAST;
$$;

REVOKE ALL ON FUNCTION employee_activity_overview(int) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION employee_activity_overview(int) TO alsaeb_api;

COMMIT;
