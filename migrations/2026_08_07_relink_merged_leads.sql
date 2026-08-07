-- ═══════════════════════════════════════════════════════════════
--  ترحيل الصفوف المعلّقة في ليدز مدموجة
-- ═══════════════════════════════════════════════════════════════
--
--  `scripts/merge_duplicate_leads.py` كان بينقل السجلات المرتبطة
--  من قايمة **مكتوبة بالإيد** فيها ٦ جداول. السكيما فيها **١٥**
--  جدول بيشاور على `leads(id)` — وتلاتة من الستة كانوا بأسماء
--  غلط أصلاً (`messages` و`appointments` مش موجودين، و`documents`
--  بيستخدم `entity_id`).
--
--  النتيجة: صفوف فضلت بتشاور على ليدز اتعطّلت. مافيش حاجة اتمسحت،
--  فالإصلاح كامل.
--
--  ⚠️ الملف ده **مابيكتبش قايمة جداول**. بيقراها من
--  `information_schema` وقت التشغيل — عشان مايتكررش نفس الغلط لو
--  اتضاف جدول جديد بعدين.
--
--  الربط: الليد المدموج ملاحظته بتبدأ بـ`[مدموج في <id>]`، ومن
--  هناك بنعرف الرابح.

DO $$
DECLARE
    r      RECORD;
    n      BIGINT;
    total  BIGINT := 0;
    tables INT := 0;
BEGIN
    FOR r IN
        SELECT c.table_name
        FROM information_schema.columns c
        JOIN information_schema.tables t
          ON t.table_name = c.table_name AND t.table_schema = c.table_schema
        WHERE c.table_schema = 'public'
          AND c.column_name  = 'lead_id'
          AND t.table_type   = 'BASE TABLE'
        ORDER BY 1
    LOOP
        tables := tables + 1;
        EXECUTE format($f$
            UPDATE %I x
               SET lead_id = w.id
              FROM leads l
              JOIN leads w
                ON w.id = substring(l.notes from '\[مدموج في ([0-9a-fA-F-]{36})\]')::uuid
             WHERE x.lead_id = l.id
               AND NOT l.is_active
               AND l.notes LIKE '[مدموج في %%'
        $f$, r.table_name);
        GET DIAGNOSTICS n = ROW_COUNT;
        IF n > 0 THEN
            RAISE NOTICE '  % → % صف اترحّل', rpad(r.table_name, 26), n;
        END IF;
        total := total + n;
    END LOOP;

    RAISE NOTICE '─────────────';
    RAISE NOTICE 'اتفحص % جدول، واترحّل % صف.', tables, total;
END $$;

-- تأكيد: لازم يبقى صفر
DO $$
DECLARE r RECORD; n BIGINT; left_over BIGINT := 0;
BEGIN
    FOR r IN
        SELECT c.table_name FROM information_schema.columns c
        JOIN information_schema.tables t
          ON t.table_name = c.table_name AND t.table_schema = c.table_schema
        WHERE c.table_schema='public' AND c.column_name='lead_id'
          AND t.table_type='BASE TABLE'
    LOOP
        EXECUTE format(
            'SELECT count(*) FROM %I x JOIN leads l ON l.id = x.lead_id
              WHERE NOT l.is_active AND l.notes LIKE ''[مدموج في %%''', r.table_name)
        INTO n;
        left_over := left_over + n;
    END LOOP;

    IF left_over > 0 THEN
        RAISE EXCEPTION 'لسه % صف معلّق — الترحيل مكملش', left_over;
    END IF;
    RAISE NOTICE '✅ مافيش صف معلّق — كل السجلات وصلت للّيد الصح';
END $$;
