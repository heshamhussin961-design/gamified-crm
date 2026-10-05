-- ════════════════════════════════════════════════════════════════
--  تفعيل RLS — ٥ أكتوبر ٢٠٢٦ (WORK_REMAINING §١)
-- ════════════════════════════════════════════════════════════════
--
--  السياسات نفسها اتعملت في 2026_08_13_rls_tenant_isolation.sql. الملف ده
--  بيشغّلها بس، وماتشغّلش قبل ما التطبيق يبعت شركته للقاعدة:
--    • الطلبات الموثّقة → توكن شركة المستخدم (core.set_tenant)
--    • الكرون/الويبهوك/الخيوط الخلفية → DEFAULT_ORG_ID في .env (db_client)
--
--  اتجرّب الأول على نسخة كاملة من قاعدة الإنتاج (alsaeb_stg):
--    ١٣٨ مسار قراءة بنفس الأكواد والأحجام، والكتابة كلها (ليد/ملاحظة/حالة/
--    مكالمة/متابعة/مسح) والكرون شغّالين، وطلب لـPostgREST من غير توكن = صفر صفوف.
--
--  الرجوع لو حصل أي حاجة (ثانية واحدة):
--    ALTER TABLE ... NO FORCE ROW LEVEL SECURITY; ... DISABLE ROW LEVEL SECURITY;
--    = نفس البلوك تحت بـ v_enable := false (أو 2026_08_13 زي ما هو).
-- ════════════════════════════════════════════════════════════════
-- جداول اتعملت بعد ١٣ أغسطس ومالهاش سياسة لسه → نفس السياسة بالظبط
DO $$
DECLARE t text;
BEGIN
  FOR t IN
    SELECT c.relname FROM pg_class c
    JOIN pg_namespace n2 ON n2.oid = c.relnamespace
    JOIN pg_attribute a  ON a.attrelid = c.oid
    WHERE n2.nspname = 'public' AND c.relkind = 'r'
      AND a.attname = 'organization_id' AND a.attnum > 0 AND NOT a.attisdropped
      AND NOT EXISTS (SELECT 1 FROM pg_policies p WHERE p.schemaname = 'public'
                      AND p.tablename = c.relname AND p.policyname = 'tenant_isolation')
  LOOP
    EXECUTE format($f$
      CREATE POLICY tenant_isolation ON public.%I FOR ALL TO alsaeb_api
        USING (organization_id = app.current_org())
        WITH CHECK (organization_id = app.current_org())
    $f$, t);
    RAISE NOTICE 'سياسة جديدة: %', t;
  END LOOP;
END $$;

DO $$
DECLARE
  t text;
  n int := 0;
BEGIN
  FOR t IN
    SELECT c.relname
    FROM pg_class c
    JOIN pg_namespace n2 ON n2.oid = c.relnamespace
    JOIN pg_attribute a  ON a.attrelid = c.oid
    WHERE n2.nspname = 'public' AND c.relkind = 'r'
      AND a.attname = 'organization_id' AND a.attnum > 0 AND NOT a.attisdropped
      -- الجدول لازم يبقى عليه سياسة، وإلا التفعيل = صفر صفوف للأبد
      AND EXISTS (SELECT 1 FROM pg_policies p WHERE p.schemaname = 'public'
                  AND p.tablename = c.relname AND p.policyname = 'tenant_isolation')
  LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE public.%I FORCE  ROW LEVEL SECURITY', t);
    n := n + 1;
  END LOOP;
  RAISE NOTICE 'RLS اتفعّل على % جدول', n;
END $$;
