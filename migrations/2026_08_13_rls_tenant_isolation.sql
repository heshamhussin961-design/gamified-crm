-- ════════════════════════════════════════════════════════════════
--  Row Level Security — عزل المستأجرين على مستوى القاعدة
--  2026-08-13
-- ════════════════════════════════════════════════════════════════
--
--  الوضع الحالي: العزل كله في التطبيق (`core.py` → `_ScopedQuery`
--  بيحقن `organization_id` في كل استعلام). ده بيقع لو:
--    • راوت واحد نسي يعدّي على الـscoped query
--    • حد وصل لـPostgREST مباشرة (المنفذ ٣٠٠٠)
--    • SQL injection في أي RPC
--  RLS بيخلّي القاعدة نفسها ترفض — مش التطبيق.
--
--  ⚠️⚠️ اقرا ده قبل ما تشغّل:
--
--  PostgREST دلوقتي بيتصل بدور واحد ثابت (`alsaeb_api`) **من غير
--  أي سياق للمستخدم أو الشركة**. `db_client.py` عميل singleton
--  مش بيبعت Authorization header لكل طلب. يعني `app.current_org()`
--  هترجع NULL، وكل سياسة هترفض كل صف → **الـCRM كله يرجع فاضي**.
--
--  عشان كده الملف مقسوم:
--    الجزء ١ + ٢  → الدالة والسياسات. آمن تشغّله دلوقتي. مالوش أي
--                   أثر على التشغيل لأن RLS نفسه لسه مقفول.
--    الجزء ٣      → تفعيل RLS. متشغّلوش غير بعد ما التطبيق يبعت
--                   السياق (شوف "التوصيل" تحت).
--
--  التوصيل المطلوب قبل الجزء ٣ — اختار واحد:
--    (أ) JWT لكل طلب: Flask يعمل sign بـPOSTGREST_JWT_SECRET
--        وفيه claim اسمه `organization_id`، ويبعته في
--        Authorization: Bearer — والدالة تقراه من request.jwt.claims
--    (ب) PGRST_DB_PRE_REQUEST + هيدر X-Org-Id بيتقرا من
--        current_setting('request.headers')
--    الدالة تحت بتدعم الاتنين + GUC مباشر (app.organization_id)
--    عشان الاتصالات من psql/السكربتات.
--
--  آمن لإعادة التشغيل بالكامل.
-- ════════════════════════════════════════════════════════════════

BEGIN;

-- ────────────────────────────────────────────────────────────────
-- ١. دالة قراءة الشركة الحالية من سياق الجلسة
-- ────────────────────────────────────────────────────────────────
CREATE SCHEMA IF NOT EXISTS app;

CREATE OR REPLACE FUNCTION app.current_org()
RETURNS uuid
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
  v_raw text;
BEGIN
  -- (١) GUC مباشر — أعلى أولوية: psql، السكربتات، الهجرات
  v_raw := nullif(current_setting('app.organization_id', true), '');
  IF v_raw IS NOT NULL THEN
    RETURN v_raw::uuid;
  END IF;

  -- (٢) claim جوّه الـJWT اللي PostgREST فكّه
  BEGIN
    v_raw := nullif(
      current_setting('request.jwt.claims', true)::json ->> 'organization_id',
      ''
    );
  EXCEPTION WHEN others THEN
    v_raw := NULL;   -- claims مش JSON صالح
  END;
  IF v_raw IS NOT NULL THEN
    RETURN v_raw::uuid;
  END IF;

  -- (٣) هيدر X-Org-Id (محتاج PGRST_DB_PRE_REQUEST أو
  --     PGRST_SERVER_TRACE_HEADER — شوف الشرح فوق)
  BEGIN
    v_raw := nullif(
      current_setting('request.headers', true)::json ->> 'x-org-id',
      ''
    );
  EXCEPTION WHEN others THEN
    v_raw := NULL;
  END;
  IF v_raw IS NOT NULL THEN
    RETURN v_raw::uuid;
  END IF;

  -- مفيش سياق → NULL → كل السياسات هترفض كل صف
  RETURN NULL;
EXCEPTION WHEN invalid_text_representation THEN
  RETURN NULL;   -- قيمة مش UUID → ارفض، متكسرش
END;
$$;

REVOKE ALL ON FUNCTION app.current_org() FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION app.current_org() TO alsaeb_api;
GRANT  USAGE   ON SCHEMA app TO alsaeb_api;

COMMENT ON FUNCTION app.current_org() IS
  'الشركة الحالية من سياق الطلب. NULL = مفيش سياق = ارفض كل صف.';


-- ────────────────────────────────────────────────────────────────
-- ٢. السياسات — على كل جدول عنده organization_id
-- ────────────────────────────────────────────────────────────────
--
-- سياسة واحدة FOR ALL بتغطي SELECT/INSERT/UPDATE/DELETE:
--   USING      → أنهي صفوف تتشاف/تتعدّل/تتمسح
--   WITH CHECK → أنهي صفوف مسموح تتكتب أو تتحوّل ليها
-- الاتنين نفس الشرط، فمحدش يقدر يقرا برّه شركته ولا ينقل صف
-- لشركة تانية.
--
DO $$
DECLARE
  t        text;
  n_pol    int := 0;
BEGIN
  FOR t IN
    SELECT c.relname
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    JOIN pg_attribute a ON a.attrelid = c.oid
    WHERE n.nspname = 'public'
      AND c.relkind = 'r'
      AND a.attname = 'organization_id'
      AND a.attnum  > 0
      AND NOT a.attisdropped
    ORDER BY c.relname
  LOOP
    EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON public.%I', t);
    EXECUTE format($f$
      CREATE POLICY tenant_isolation ON public.%I
        FOR ALL
        TO alsaeb_api
        USING      (organization_id = app.current_org())
        WITH CHECK (organization_id = app.current_org())
    $f$, t);
    n_pol := n_pol + 1;
  END LOOP;

  RAISE NOTICE 'RLS: اتعملت % سياسة عزل (لسه مش مفعّلة)', n_pol;
END $$;


-- ────────────────────────────────────────────────────────────────
-- ٣. التفعيل — ⚠️ سيبه false لحد ما التطبيق يبعت السياق
-- ────────────────────────────────────────────────────────────────
--
-- غيّر v_enable لـ true وأعد تشغيل الملف عشان تقفل القفل.
-- للرجوع: خليها false وأعد التشغيل (ALTER ... DISABLE).
--
-- FORCE مهمة: من غيرها مالك الجدول (`alsaeb`) بيتخطّى RLS تلقائيًا،
-- وأي سكربت شغّال بالدور ده بيفضل شايف كل الشركات.
--
DO $$
DECLARE
  v_enable boolean := false;   -- ← بدّلها لـ true بعد التوصيل
  t        text;
  n        int := 0;
BEGIN
  FOR t IN
    SELECT c.relname
    FROM pg_class c
    JOIN pg_namespace n2 ON n2.oid = c.relnamespace
    JOIN pg_attribute a  ON a.attrelid = c.oid
    WHERE n2.nspname = 'public'
      AND c.relkind = 'r'
      AND a.attname = 'organization_id'
      AND a.attnum  > 0
      AND NOT a.attisdropped
    ORDER BY c.relname
  LOOP
    IF v_enable THEN
      EXECUTE format('ALTER TABLE public.%I ENABLE  ROW LEVEL SECURITY', t);
      EXECUTE format('ALTER TABLE public.%I FORCE   ROW LEVEL SECURITY', t);
    ELSE
      EXECUTE format('ALTER TABLE public.%I NO FORCE ROW LEVEL SECURITY', t);
      EXECUTE format('ALTER TABLE public.%I DISABLE  ROW LEVEL SECURITY', t);
    END IF;
    n := n + 1;
  END LOOP;

  RAISE NOTICE 'RLS: % جدول — التفعيل = %', n, v_enable;
END $$;

COMMIT;


-- ════════════════════════════════════════════════════════════════
--  التحقق — شغّلهم بعد الهجرة
-- ════════════════════════════════════════════════════════════════
--
-- (أ) الجداول اللي عليها سياسة وحالة التفعيل:
--     SELECT c.relname, c.relrowsecurity AS enabled, c.relforcerowsecurity AS forced
--     FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
--     WHERE n.nspname='public' AND EXISTS (
--       SELECT 1 FROM pg_policy p WHERE p.polrelid = c.oid AND p.polname='tenant_isolation')
--     ORDER BY 1;
--
-- (ب) اختبار العزل يدويًا (لازم يرجّع صفر ثم العدد الصحيح):
--     SET ROLE alsaeb_api;
--     SET app.organization_id = '00000000-0000-0000-0000-000000000002';
--     SELECT count(*) FROM leads;   -- المتوقع: 0
--     SET app.organization_id = '00000000-0000-0000-0000-000000000001';
--     SELECT count(*) FROM leads;   -- المتوقع: كل الليدز
--     RESET ROLE;
--
-- (ج) جداول عندها organization_id ومن غير سياسة (لازم تبقى فاضية):
--     SELECT a.attrelid::regclass FROM pg_attribute a
--     JOIN pg_class c ON c.oid=a.attrelid
--     JOIN pg_namespace n ON n.oid=c.relnamespace
--     WHERE n.nspname='public' AND c.relkind='r' AND a.attname='organization_id'
--       AND NOT EXISTS (SELECT 1 FROM pg_policy p
--                       WHERE p.polrelid=c.oid AND p.polname='tenant_isolation');
-- ════════════════════════════════════════════════════════════════
