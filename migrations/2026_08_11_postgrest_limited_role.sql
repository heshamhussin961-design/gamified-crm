-- ═══════════════════════════════════════════════════════════════
--  دور محدود لـPostgREST بدل الـsuperuser
-- ═══════════════════════════════════════════════════════════════
--
-- ⚠️ المشكلة: `PGRST_DB_ANON_ROLE` كان `alsaeb` — وده **superuser**
-- (rolsuper=true, rolcreaterole=true, rolcreatedb=true) ومالك الـ79
-- جدول. يعني كل طلب بيعدّي على PostgREST بيتنفّذ بصلاحيات كاملة.
--
-- مع superuser، PostgREST مش بس بيقرا ويكتب أي جدول — كمان:
--   • COPY ... FROM PROGRAM  → تنفيذ أوامر شل على السيرفر
--   • pg_read_file()         → قراية أي ملف على القرص
--   • إنشاء أدوار وقواعد بيانات
--
-- والحماية الوحيدة دلوقتي إن المنفذ 3000 مربوط على 127.0.0.1.
-- طبقة **واحدة**: أي SSRF من التطبيق، أو كونتينر متكسّر، أو سطر
-- nginx غلط، بيحوّل الفجوة دي لسيطرة كاملة على السيرفر.
--
-- الدور الجديد `alsaeb_api` بياخد اللي التطبيق محتاجه **بس**:
-- قراية وكتابة بيانات، وتشغيل الـRPCs. من غير DDL، من غير قراية
-- ملفات، من غير تنفيذ أوامر.
--
-- ⚠️ ده **مش** بديل عن RLS — عزل المستأجرين لسه في التطبيق
-- (`core.py` → `_ScopedQuery`). ده بيقلّل الضرر لو حد وصل
-- لـPostgREST، مش بيمنع الوصول.
--
-- آمن للتشغيل أكتر من مرة.
--
-- بعد التشغيل: غيّر PGRST_DB_ANON_ROLE لـ alsaeb_api في
-- docker-compose.yml وأعد تشغيل alsaeb-postgrest.
-- الرجوع: رجّع القيمة لـ alsaeb وأعد التشغيل (الدور بيفضل موجود).

BEGIN;

-- ١. الدور نفسه — NOLOGIN لأن PostgREST بيعمل SET ROLE مش اتصال جديد
DO $$
BEGIN
    CREATE ROLE alsaeb_api NOLOGIN;
EXCEPTION WHEN duplicate_object THEN
    NULL;
END $$;

-- الدور لازم يبقى ممنوح لمستخدم الاتصال عشان PostgREST يقدر
-- يعمل SET ROLE ليه
GRANT alsaeb_api TO alsaeb;

-- ٢. الوصول للسكيما — USAGE بس، مش CREATE
GRANT USAGE ON SCHEMA public TO alsaeb_api;
REVOKE CREATE ON SCHEMA public FROM alsaeb_api;

-- ٣. البيانات: قراية وكتابة على الجداول الموجودة
GRANT SELECT, INSERT, UPDATE, DELETE
    ON ALL TABLES IN SCHEMA public TO alsaeb_api;

-- ٤. المتتاليات — لازمة عشان أعمدة الـserial/identity تشتغل
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO alsaeb_api;

-- ٥. الدوال (award_xp_and_coins, change_lead_status, … ) — التطبيق
--    بينده عليها عن طريق /rpc/
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO alsaeb_api;

-- ٦. أي جدول/دالة تتعمل بعد كده تاخد نفس الصلاحيات تلقائياً.
--    من غير ده، أول migration جديدة بتكسر التطبيق بصمت: الجدول
--    بيتعمل والدور مايقدرش يقراه.
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO alsaeb_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO alsaeb_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT EXECUTE ON FUNCTIONS TO alsaeb_api;

COMMIT;

-- ═══════════════════════════════════════════════════════════════
--  تحقق
-- ═══════════════════════════════════════════════════════════════
--   SELECT rolsuper, rolcreaterole, rolcreatedb, rolcanlogin
--     FROM pg_roles WHERE rolname = 'alsaeb_api';
--   -- المفروض كلها false
--
--   SET ROLE alsaeb_api;
--   SELECT count(*) FROM leads;              -- المفروض تشتغل
--   COPY (SELECT 1) TO PROGRAM 'id';         -- المفروض ترفض
--   RESET ROLE;
