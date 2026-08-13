-- ════════════════════════════════════════════════════════════════
--  دالة تحقق: هل سياق الشركة وصل للقاعدة فعلاً؟
--  2026-08-13
-- ════════════════════════════════════════════════════════════════
--
--  `app.current_org()` هي اللي كل سياسات RLS بتعتمد عليها، بس هي في
--  سكيما `app` و PGRST_DB_SCHEMAS="public" — يعني مش قابلة للنداء من
--  التطبيق. فمكانش فيه أي طريقة نتأكد بيها إن التوكن اللي بيبعته
--  `_LocalDB.set_org` بيوصل ويتقري صح، غير إننا نفعّل RLS ونشوف
--  النظام بيقع ولا لأ. ده اختبار غالي جدًا.
--
--  الغلاف ده بيخلّي التحقق رخيص: نداء واحد بيرجّع الشركة اللي القاعدة
--  شايفاها للطلب ده.
--
--  🔒 مابيسرّبش حاجة: بيرجّع الـclaim بتاع اللي بينده هو نفسه — قيمة
--  التطبيق هو اللي وقّعها أصلاً. مفيش أي وصول لبيانات.
--
--  الاستخدام:
--      SELECT * FROM current_org();          -- من psql
--      POST /rpc/current_org                 -- من PostgREST
--
--  آمن لإعادة التشغيل.
-- ════════════════════════════════════════════════════════════════

BEGIN;

CREATE OR REPLACE FUNCTION public.current_org()
RETURNS uuid
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, app
AS $$
  SELECT app.current_org();
$$;

REVOKE ALL ON FUNCTION public.current_org() FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION public.current_org() TO alsaeb_api;

COMMENT ON FUNCTION public.current_org() IS
  'الشركة اللي القاعدة شايفاها للطلب الحالي. NULL = مفيش سياق. للتحقق فقط.';

COMMIT;
