-- ════════════════════════════════════════════════════════════════
--  موقع الجهاز في سجل النشاط
--  2026-08-15
-- ════════════════════════════════════════════════════════════════
--
--  ⚠️ **دقّتان مختلفتان تمامًا — والخلط بينهم بيدّي قرار غلط:**
--
--    من الـIP    →  مدينة/منطقة، ٥–٥٠ كم. بيرجّع مكان **مزوّد
--                   الخدمة** مش مكان الشخص. مع بيانات الموبايل
--                   ممكن يقول إمارة تانية خالص.
--    من الـGPS   →  ١٠–١٠٠ متر. بس **بيحتاج إذن الموظف**.
--
--  عشان كده العمودين منفصلين ومعاهم `location_source`. لو خزّنّاهم
--  في مكان واحد، حد هيبص على «دبي» ويفتكرها دقيقة وياخد قرار على
--  أساسها — وهي ممكن تكون ٤٠ كم بعيد عن الحقيقة.
--
--  ⚠️ واقع الاستخدام: ١٣٧ سجل حضور، **٢ بس فيهم إحداثيات**. يعني
--  الموظفين مش بيدّوا الإذن. الـGPS هيبقى استثناء مش قاعدة، والـIP
--  هو اللي هيغطّي الأغلبية.
--
--  آمن لإعادة التشغيل.
-- ════════════════════════════════════════════════════════════════

BEGIN;

ALTER TABLE activity_log ADD COLUMN IF NOT EXISTS latitude        double precision;
ALTER TABLE activity_log ADD COLUMN IF NOT EXISTS longitude       double precision;
ALTER TABLE activity_log ADD COLUMN IF NOT EXISTS accuracy_m      int;
ALTER TABLE activity_log ADD COLUMN IF NOT EXISTS location_source text;

COMMENT ON COLUMN activity_log.location_source IS
  'gps = من الجهاز (دقيق بالأمتار) · ip = من الشبكة (مدينة تقريبية)';

-- ─── كاش مواقع الـIP ───
--
-- ⚠️ من غير الكاش، كل فتحة للشاشة بتنده خدمة خارجية لكل صف — مئات
-- النداءات في الثانية، والخدمات المجانية بتحظر بعد ٤٥ في الدقيقة.
-- والـIP الواحد موقعه مابيتغيّرش، فالنداء بيتعمل مرة واحدة للأبد.
CREATE TABLE IF NOT EXISTS ip_geo_cache (
  ip          text PRIMARY KEY,
  city        text,
  region      text,
  country     text,
  latitude    double precision,
  longitude   double precision,
  isp         text,
  resolved_at timestamptz NOT NULL DEFAULT now(),
  -- الفشل بيتخزّن برضه: من غيره الـIP اللي الخدمة مش عارفاه
  -- بيتساءل عنه في كل مرة للأبد.
  failed      boolean NOT NULL DEFAULT false
);

COMMENT ON TABLE ip_geo_cache IS
  'موقع تقريبي لكل IP. الدقة مدينة مش عنوان — شوف activity_log.location_source.';

COMMIT;
