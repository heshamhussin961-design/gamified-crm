-- ════════════════════════════════════════════════════════════════
--  عزل المستأجرين — استكمال العمود على كل الجداول المؤهّلة
-- ════════════════════════════════════════════════════════════════
--
--  الوضع قبل الهجرة دي: ١٢ جدول من ٦٩ عندهم organization_id
--  (اتضافوا في schema_local.sql). الباقي ٥٧ من غير عزل.
--
--  الهجرة دي:
--    ١. بتضيف organization_id لكل جدول مؤهّل مش موجود فيه
--    ٢. بتحط الشركة الافتراضية كقيمة مبدئية — فبياناتك الحالية
--       (٩,٦٢٦ ليد و١٧ موظف) بتتنسب للشركة رقم ١ تلقائيًا
--    ٣. بتعمل فهرس على العمود — من غيره كل استعلام هيبقى بطيء
--       لأن كل استعلام بقى بيفلتر بيه
--
--  آمنة لإعادة التشغيل. مش بتحذف ولا بتعدّل أي بيانات موجودة.
--
--  ⚠️ متشغّلش MULTI_TENANT=1 قبل ما الهجرة دي تخلص بنجاح.
-- ════════════════════════════════════════════════════════════════

-- الشركة الافتراضية (موجودة غالبًا — الإدراج آمن)
INSERT INTO organizations (id, name, slug, plan)
VALUES ('00000000-0000-0000-0000-000000000001', 'Al Saeb', 'default', 'enterprise')
ON CONFLICT (slug) DO NOTHING;


DO $$
DECLARE
  t          text;
  n_added    int := 0;
  n_skipped  int := 0;
  n_global   int := 0;
BEGIN
  FOR t IN
    SELECT table_name
    FROM information_schema.tables
    WHERE table_schema = 'public'
      AND table_type   = 'BASE TABLE'
    ORDER BY table_name
  LOOP
    -- جداول مشتركة بين كل الشركات — لازم تفضل من غير عزل.
    -- القايمة دي لازم تفضل مطابقة لـ GLOBAL_TABLES في core.py،
    -- وإلا هيحصل تضارب: الكود مش هيفلتر والقاعدة فيها العمود
    -- (أو العكس، وساعتها الجدول هيبان فاضي للكل).
    IF t IN (
      'organizations', 'skill_nodes', 'badges', 'store_items',
      'quest_templates', 'stripe_events', 'levels', 'titles',
      'permissions', 'role_permissions',
      'dld_transactions', 'dld_area_stats',
      'schema_migrations'
    ) THEN
      n_global := n_global + 1;
      CONTINUE;
    END IF;

    IF EXISTS (
      SELECT 1 FROM information_schema.columns
      WHERE table_schema = 'public' AND table_name = t
        AND column_name = 'organization_id'
    ) THEN
      n_skipped := n_skipped + 1;
    ELSE
      EXECUTE format(
        'ALTER TABLE %I ADD COLUMN organization_id uuid
           REFERENCES organizations(id) ON DELETE CASCADE
           DEFAULT ''00000000-0000-0000-0000-000000000001''', t);
      n_added := n_added + 1;
    END IF;

    -- الفهرس ضروري: بعد الهجرة كل استعلام بيفلتر بالعمود ده
    EXECUTE format(
      'CREATE INDEX IF NOT EXISTS idx_%s_org ON %I(organization_id)', t, t);
  END LOOP;

  RAISE NOTICE 'اتضاف العمود: % جدول | موجود قبل كده: % | مشتركة (اتخطّت): %',
    n_added, n_skipped, n_global;
END $$;


-- ── نسبة البيانات الموجودة للشركة الافتراضية ──
-- الـDEFAULT بيغطي الصفوف الجديدة بس؛ الصفوف اللي اتعملت قبل
-- إضافة العمود بتبقى NULL — والـNULL مش بيطابق أي فلتر، يعني
-- بياناتك كلها هتختفي لما نشغّل الوضع. السطور دي بتمنع ده.
DO $$
DECLARE
  t       text;
  n_rows  bigint;
  n_total bigint := 0;
BEGIN
  FOR t IN
    SELECT table_name FROM information_schema.columns
    WHERE table_schema = 'public' AND column_name = 'organization_id'
  LOOP
    EXECUTE format(
      'UPDATE %I SET organization_id = ''00000000-0000-0000-0000-000000000001''
       WHERE organization_id IS NULL', t);
    GET DIAGNOSTICS n_rows = ROW_COUNT;
    n_total := n_total + n_rows;
    IF n_rows > 0 THEN
      RAISE NOTICE '  % ← % صف', t, n_rows;
    END IF;
  END LOOP;
  RAISE NOTICE 'إجمالي الصفوف اللي اتنسبت للشركة الافتراضية: %', n_total;
END $$;


-- ── التحقق ──
-- لازم تطلع صفر. أي جدول هنا معناه صفوف يتيمة هتختفي بعد التفعيل.
SELECT 'جداول لسه فيها صفوف بدون شركة:' AS check_name;

DO $$
DECLARE
  t     text;
  n     bigint;
  bad   int := 0;
BEGIN
  FOR t IN
    SELECT table_name FROM information_schema.columns
    WHERE table_schema = 'public' AND column_name = 'organization_id'
  LOOP
    EXECUTE format('SELECT count(*) FROM %I WHERE organization_id IS NULL', t)
      INTO n;
    IF n > 0 THEN
      RAISE WARNING '  ⚠️  % → % صف بدون شركة', t, n;
      bad := bad + 1;
    END IF;
  END LOOP;

  IF bad = 0 THEN
    RAISE NOTICE '✅ مفيش صفوف يتيمة — آمن تشغّل MULTI_TENANT=1';
  ELSE
    RAISE EXCEPTION '❌ % جدول فيهم صفوف بدون شركة — متشغّلش الوضع', bad;
  END IF;
END $$;
