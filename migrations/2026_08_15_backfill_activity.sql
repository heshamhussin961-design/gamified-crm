-- ════════════════════════════════════════════════════════════════
--  استرجاع تاريخ النشاط من المصادر الموجودة
--  2026-08-15
-- ════════════════════════════════════════════════════════════════
--
--  ⚠️ المشكلة اللي بيحلها:
--
--  `activity_log` و`work_sessions` بدأوا من ساعة النشر. فالشاشة
--  كانت بتقول **«عمره ما دخل»** على ١٥ موظف — وده كذب: عمر دخل
--  النهاردة ٤:٣٧ ص، قبل ما التتبّع يشتغل بساعات.
--
--  ورقم زي ده أخطر من مفيش رقم: صاحب النظام بيبص على شاشة بتقول
--  «مفيش حد بيشتغل» ويبني عليها قرار، والحقيقة إن الأداة لسه
--  جديدة.
--
--  ─── المصادر ───
--
--  `rate_limit_log`     ١,٠٠٥ طلب من ٨ أغسطس، فيه employee_id
--                       ووقت — كفاية لإعادة بناء الجلسات
--  `employees.last_seen_at`  ١٣ موظف ليهم آخر ظهور حقيقي من يونيو
--
--  ⚠️ الاسترجاع **تقريبي وبيتعلّم**: `rate_limit_log` بيسجّل
--  المسارات المحدودة بمعدّل بس، فالعدد أقل من الحقيقة. الصفوف
--  المسترجعة بتتعلّم بـ`method='~'` عشان تتميّز عن المسجّل فعليًا.
--
--  آمن لإعادة التشغيل (بيتخطّى اللي اتسجّل خلاص).
-- ════════════════════════════════════════════════════════════════

BEGIN;

-- ١) نسخ الطلبات القديمة لسجل النشاط
--
-- `~` بدل الطريقة: المصدر مابيسجّلش POST/GET. العلامة دي بتخلّي
-- اللي بيقرا الشاشة يعرف إن الصف ده مسترجع مش مرصود.
INSERT INTO activity_log (employee_id, method, path, status, created_at)
SELECT r.employee_id, '~', '/api/' || r.endpoint, NULL, r.created_at
FROM rate_limit_log r
WHERE r.employee_id IS NOT NULL
  AND NOT EXISTS (
    SELECT 1 FROM activity_log a
    WHERE a.employee_id = r.employee_id AND a.created_at = r.created_at);

-- ٢) إعادة بناء الجلسات من السجل (فجوة ٣٠ دقيقة)
--
-- ⚠️ `ended_notified = true` **إجباري**: من غيرها الكرون هيبعتلك
-- عشرات إشعارات «فلان خرج» عن جلسات من أسبوع فات، دفعة واحدة.
WITH ordered AS (
  SELECT employee_id, created_at,
         CASE WHEN created_at - lag(created_at)
                    OVER (PARTITION BY employee_id ORDER BY created_at)
                  > interval '30 minutes'
              OR lag(created_at) OVER (PARTITION BY employee_id ORDER BY created_at) IS NULL
              THEN 1 ELSE 0 END AS is_new
  FROM activity_log
), grouped AS (
  SELECT employee_id, created_at,
         sum(is_new) OVER (PARTITION BY employee_id ORDER BY created_at) AS sid
  FROM ordered
), sessions AS (
  SELECT employee_id, min(created_at) AS started, max(created_at) AS ended, count(*) AS reqs
  FROM grouped GROUP BY employee_id, sid
)
INSERT INTO work_sessions (employee_id, started_at, last_seen_at, requests, ended_notified)
SELECT s.employee_id, s.started, s.ended, s.reqs, true
FROM sessions s
WHERE NOT EXISTS (
  SELECT 1 FROM work_sessions w
  WHERE w.employee_id = s.employee_id AND w.started_at = s.started);

COMMIT;


-- ─── ٣) الملخّص يقول الحقيقة ───
--
-- ⚠️ التغيير الجوهري: `last_seen` بقى من `employees.last_seen_at`
-- مش من الجلسات. العمود ده بيتحدّث مع كل طلب من يونيو، فهو
-- المصدر الوحيد اللي عنده التاريخ كامل.
--
-- ومعاه عمود `tracked` بيفرّق بين حالتين كانوا بيتلخبطوا:
--   • `false` = عمره ما دخل فعلاً (`last_seen_at IS NULL`)
--   • `true` بس بصفر جلسات = دخل قبل ما التتبّع يبدأ
-- ⚠️ DROP قبل CREATE: بوستجرس مابيسمحش بتغيير نوع الإرجاع بـ
-- REPLACE، وإحنا بنضيف عمود `ever_seen`. من غير السطر ده الهجرة
-- بتقع بـ"cannot change return type of existing function".
DROP FUNCTION IF EXISTS employee_activity_overview(int);

CREATE OR REPLACE FUNCTION employee_activity_overview(p_days int DEFAULT 7)
RETURNS TABLE (
  employee_id   uuid,
  employee_name text,
  role          text,
  sessions      bigint,
  total_minutes numeric,
  requests      bigint,
  last_seen     timestamptz,
  real_actions  bigint,
  ever_seen     boolean
)
LANGUAGE sql
STABLE
AS $$
  SELECT e.id, coalesce(e.full_name, e.email), e.role::text,
         count(DISTINCT s.id),
         coalesce(round(sum(extract(epoch FROM s.last_seen_at - s.started_at)) / 60.0, 1), 0),
         coalesce(sum(s.requests), 0),
         -- الأحدث بين آخر ظهور المسجّل وآخر جلسة
         greatest(e.last_seen_at, max(s.last_seen_at)),
         (SELECT count(*) FROM actions_log al
           WHERE al.employee_id = e.id
             AND al.created_at >= now() - make_interval(days => p_days)),
         (e.last_seen_at IS NOT NULL)
  FROM employees e
  LEFT JOIN work_sessions s
         ON s.employee_id = e.id
        AND s.started_at >= now() - make_interval(days => p_days)
  WHERE e.is_active
  GROUP BY e.id, e.full_name, e.email, e.role, e.last_seen_at
  ORDER BY greatest(e.last_seen_at, max(s.last_seen_at)) DESC NULLS LAST;
$$;

REVOKE ALL ON FUNCTION employee_activity_overview(int) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION employee_activity_overview(int) TO alsaeb_api;
