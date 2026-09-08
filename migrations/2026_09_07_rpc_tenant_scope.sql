-- ════════════════════════════════════════════════════════════════
--  عزل المستأجرين داخل الـRPCs
--  2026-09-07
-- ════════════════════════════════════════════════════════════════
--
--  الفجوة اللي بتقفلها الهجرة دي:
--
--  `core.py` → `_ClientProxy.table()` بيحقن فلتر الشركة في كل
--  استعلام جداول تلقائيًا. لكن `_ClientProxy.rpc()` **بيمرّر
--  الاستدعاء خام** — من غير أي فلترة. و«الماجيك» بتاع النظام كله
--  (النقاط، الترتيب، إحصائيات المسار) عايش في الـRPCs دي.
--
--  يعني الفجوة مش في ركن جانبي — هي في القلب. أمثلة محقّقة:
--
--    • `get_pipeline_stats()` كان بيعدّ **كل** الليدز في القاعدة.
--      لوحة تحكم أي شركة كانت هتعرض أرقام كل الشركات.
--    • `refresh_leaderboard()` كان بيعمل DELETE للفترة كلها —
--      يعني شركة بتحدّث ترتيبها بتمسح ترتيب باقي الشركات.
--
--  ⚠️ **متوافقة مع النشر الحالي بشركة واحدة.** الفلتر بيتطبّق
--  **بس لو** `app.current_org()` رجّعت قيمة. في نشر بشركة واحدة
--  (من غير سياق) بترجّع NULL والسلوك بيفضل زي ما هو بالحرف.
--  ده مقصود: الهجرة دي مالهاش أي أثر لحد ما العزل يتفعّل.
--
--  الترتيب: شغّل `2026_08_13_rls_tenant_isolation.sql` (الجزء ١+٢)
--  قبل دي — منها بتيجي `app.current_org()`. الملف ده بيعمل نسخة
--  احتياطية منها لو مش موجودة عشان مايفشلش، لكن نسخة الـRLS أدق
--  (بتقرا الـJWT والهيدرز كمان).
--
--  آمنة لإعادة التشغيل بالكامل.
-- ════════════════════════════════════════════════════════════════

BEGIN;

CREATE SCHEMA IF NOT EXISTS app;

-- شبكة أمان: لو هجرة الـRLS ماتشغلتش، بننشئ نسخة بسيطة بتقرا
-- الـGUC بس. لو الدالة موجودة خلاص، مابنلمسهاش.
DO $outer$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
     WHERE n.nspname = 'app' AND p.proname = 'current_org'
  ) THEN
    EXECUTE $fn$
      CREATE FUNCTION app.current_org() RETURNS uuid
      LANGUAGE sql STABLE AS $body$
        SELECT nullif(current_setting('app.organization_id', true), '')::uuid
      $body$;
    $fn$;
    RAISE NOTICE 'app.current_org(): اتعملت نسخة احتياطية (GUC بس)';
  END IF;
END $outer$;


-- ────────────────────────────────────────────────────────────────
--  ١. إحصائيات المسار والعدّادات
-- ────────────────────────────────────────────────────────────────
DROP FUNCTION IF EXISTS get_pipeline_stats();
CREATE FUNCTION get_pipeline_stats()
RETURNS TABLE(status TEXT, count BIGINT) LANGUAGE sql STABLE AS $$
  -- لوحة التحكم بتعرض **الكل** — ده سؤال مختلف عن صفحة الليدز.
  -- الفلتر `is_active` مش الأرشيف: ده النسخ المكررة اللي اندمجت.
  SELECT leads.status, count(*)::BIGINT
    FROM leads
   WHERE leads.is_active
     AND (app.current_org() IS NULL
          OR leads.organization_id = app.current_org())
   GROUP BY leads.status;
$$;

CREATE OR REPLACE FUNCTION get_assigned_count()
RETURNS BIGINT LANGUAGE sql STABLE AS $$
  SELECT count(*)::BIGINT FROM leads
   WHERE leads.is_active AND leads.assigned_to IS NOT NULL
     AND (app.current_org() IS NULL
          OR leads.organization_id = app.current_org());
$$;

CREATE OR REPLACE FUNCTION get_pool_count()
RETURNS BIGINT LANGUAGE sql STABLE AS $$
  SELECT count(*)::BIGINT FROM leads
   WHERE leads.is_active AND leads.assigned_to IS NULL
     AND (app.current_org() IS NULL
          OR leads.organization_id = app.current_org());
$$;


-- ────────────────────────────────────────────────────────────────
--  ٢. الترتيب — أخطر واحدة، لأنها بتمسح مش بتقرا بس
-- ────────────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION refresh_leaderboard(p_period TEXT DEFAULT 'weekly')
RETURNS INT AS $$
DECLARE v_start TIMESTAMPTZ; v_count INT; v_org uuid;
BEGIN
    v_org := app.current_org();
    v_start := CASE p_period
        WHEN 'daily' THEN date_trunc('day', now())
        WHEN 'weekly' THEN date_trunc('week', now())
        WHEN 'monthly' THEN date_trunc('month', now())
        ELSE '1970-01-01'::TIMESTAMPTZ
    END;

    -- ⚠️ المسح لازم يبقى محدود بالشركة زي الإدخال بالظبط.
    -- DELETE من غير الشرط ده كان بيمسح صفوف شركات تانية،
    -- والإدخال بعديها بيملى صفوف شركة واحدة — يعني كل الباقيين
    -- بيفقدوا ترتيبهم لحد ما كل واحدة فيهم تعمل تحديث لنفسها.
    DELETE FROM leaderboard l
     WHERE l.period = p_period
       AND (v_org IS NULL OR l.employee_id IN (
             SELECT e.id FROM employees e WHERE e.organization_id = v_org));

    INSERT INTO leaderboard (employee_id, period, period_start, total_xp, deals_closed,
         messages_sent, calls_made, coins_earned, rank, updated_at)
    SELECT a.employee_id, p_period, v_start::DATE, COALESCE(SUM(a.xp_earned), 0),
        COUNT(*) FILTER (WHERE a.action = 'deal_closed'),
        COUNT(*) FILTER (WHERE a.action = 'whatsapp_sent'),
        COUNT(*) FILTER (WHERE a.action = 'call_made'),
        COALESCE(SUM(a.coins_earned), 0),
        RANK() OVER (ORDER BY COALESCE(SUM(a.xp_earned), 0) DESC), now()
    FROM actions_log a
    WHERE a.created_at >= v_start
      AND (v_org IS NULL OR a.employee_id IN (
            SELECT e.id FROM employees e WHERE e.organization_id = v_org))
    GROUP BY a.employee_id;

    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN v_count;
END;
$$ LANGUAGE plpgsql;


-- ────────────────────────────────────────────────────────────────
--  ٣. عدّاد صفوف الجداول
-- ────────────────────────────────────────────────────────────────
--  الدالة دي بتعدّ صفوف كل جدول في `public` عبر SQL ديناميكي.
--  في نشر متعدد الشركات كانت بتسرّب **حجم** كل شركة تانية — مش
--  محتوى، بس ده لسه رقم منافس بيدفع فيه.
--
--  دلوقتي: لو الجدول عنده `organization_id` وفيه سياق شركة،
--  العدّ بيتقيّد. الجداول اللي مالهاش العمود (جداول مرجعية زي
--  `levels` و`badges`) بتتعدّ زي ما هي — مفيهاش بيانات عميل.
CREATE OR REPLACE FUNCTION get_table_counts()
RETURNS TABLE(table_name TEXT, row_count BIGINT) LANGUAGE plpgsql AS $$
DECLARE v_org uuid; r RECORD; v_sql TEXT; v_n BIGINT;
BEGIN
  v_org := app.current_org();
  FOR r IN
    SELECT t.schemaname AS sname, t.tablename AS tname,
           EXISTS (SELECT 1 FROM information_schema.columns c
                    WHERE c.table_schema = t.schemaname
                      AND c.table_name  = t.tablename
                      AND c.column_name = 'organization_id') AS has_org
      FROM pg_tables t
     WHERE t.schemaname = 'public'
     ORDER BY t.tablename
  LOOP
    IF v_org IS NOT NULL AND r.has_org THEN
      v_sql := format('SELECT count(*) FROM %I.%I WHERE organization_id = %L',
                      r.sname, r.tname, v_org);
    ELSE
      v_sql := format('SELECT count(*) FROM %I.%I', r.sname, r.tname);
    END IF;
    EXECUTE v_sql INTO v_n;
    table_name := r.tname::TEXT;
    row_count  := v_n;
    RETURN NEXT;
  END LOOP;
END $$;

COMMIT;


-- ════════════════════════════════════════════════════════════════
--  التحقق — شغّلهم بعد الهجرة
-- ════════════════════════════════════════════════════════════════
--
-- (أ) من غير سياق شركة — لازم ترجّع نفس أرقام النهاردة بالظبط:
--     SELECT * FROM get_pipeline_stats();
--
-- (ب) بسياق شركة — لازم ترجّع أرقام الشركة دي بس:
--     SET app.organization_id = '00000000-0000-0000-0000-000000000001';
--     SELECT * FROM get_pipeline_stats();
--     SELECT get_pool_count(), get_assigned_count();
--     RESET app.organization_id;
--
-- (ج) الترتيب مابيمسحش صفوف غيره:
--     SET app.organization_id = '<شركة أ>';
--     SELECT refresh_leaderboard('weekly');
--     SET app.organization_id = '<شركة ب>';
--     SELECT count(*) FROM leaderboard WHERE period='weekly';  -- لازم يفضل زي ما هو
--     RESET app.organization_id;
-- ════════════════════════════════════════════════════════════════
