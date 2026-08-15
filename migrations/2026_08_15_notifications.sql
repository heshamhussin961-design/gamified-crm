-- ════════════════════════════════════════════════════════════════
--  إشعارات داخل التطبيق (الجرس 🔔)
--  2026-08-15
-- ════════════════════════════════════════════════════════════════
--
--  ⚠️ المشكلة اللي بيحلها:
--
--  الإشعارات كانت بتتبعت كـ«بانر» على الموبايل (Expo/APNs) بس،
--  ومابتتسجّلش في أي مكان. زرار الجرس في الواجهة مكانش موصّل بأي
--  مصدر أصلاً — فقايمة الإشعارات جوّه التطبيق كانت **دايمًا فاضية**،
--  حتى بعد ما إشعارات فعلية توصل للموبايل.
--
--  الجدول ده بيسجّل نسخة من كل إشعار بيتبعت من `send_push_to_employee`،
--  فالجرس يقدر يعرض التاريخ ويعدّ اللي لسه ماتقراش.
--
--  آمن لإعادة التشغيل.
-- ════════════════════════════════════════════════════════════════

BEGIN;

CREATE TABLE IF NOT EXISTS notifications (
  id           bigserial PRIMARY KEY,
  employee_id  uuid NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
  title        text NOT NULL,
  body         text,
  url          text,
  is_read      boolean NOT NULL DEFAULT false,
  created_at   timestamptz NOT NULL DEFAULT now()
);

-- الجرس بيقرا آخر إشعارات الموظف مرتّبة بالأحدث، وبيعدّ اللي ماتقراش.
CREATE INDEX IF NOT EXISTS idx_notifications_emp
  ON notifications (employee_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notifications_unread
  ON notifications (employee_id) WHERE is_read = false;

-- الصلاحيات بتتحطّ تلقائيًا (ALTER DEFAULT PRIVILEGES) بس نأكّدها صراحةً
-- عشان لو الافتراضي اتغيّر ماينكسرش بصمت.
GRANT SELECT, INSERT, UPDATE, DELETE ON notifications TO alsaeb_api;
GRANT USAGE, SELECT ON SEQUENCE notifications_id_seq TO alsaeb_api;

COMMIT;
