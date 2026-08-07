-- ═══════════════════════════════════════════════════════════════
--  `assigned_at` يتكتب لوحده — تريجر، مش ١٥ مكان في الكود
-- ═══════════════════════════════════════════════════════════════
--
--  العطل: `assigned_at` كان فيه **صف واحد** في ١٠,٤٨٣ ليد. العمود
--  اتضاف في `lead_pool.sql` ومحدش بيملّاه، لأن الكتابة على
--  `assigned_to` بتحصل من أكتر من ١٥ مكان (٦ في `app.py`، الحارس،
--  `bot_agents`, `distribute_leads`, وRPCs جوه السكيما نفسها).
--
--  النتيجة: `lead_watchdog.reclaim_untouched_leads` كان بيحسب الخمول
--  من `created_at` (= `2026-06-23` للـ٨,٧٤١ ليد المستوردين)، فأي ليد
--  `new` يتعيّن بيتحسب خامل ٤٥ يوم ويتسحب في أول لفّة للحارس.
--
--  إصلاح الكود لوحده كان معناه ١٥ تعديل + كل مكان جديد بعدين ينسى.
--  التريجر بيقفل السطح كله من نقطة واحدة.
--
--  آمن لإعادة التشغيل.

-- ١. التريجر
CREATE OR REPLACE FUNCTION trg_leads_stamp_assigned_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    -- اتعيّن لحد (جديد أو تغيّر) → بصمة وقت + إلغاء أثر الإرجاع القديم
    IF NEW.assigned_to IS NOT NULL
       AND (OLD.assigned_to IS NULL OR OLD.assigned_to <> NEW.assigned_to) THEN
        NEW.assigned_at := now();
        NEW.released_at := NULL;
        NEW.released_by := NULL;
    END IF;

    -- اترجع للأرشيف → `assigned_at` يتفضّى، عشان مايفضلش بصمة كدابة
    IF NEW.assigned_to IS NULL AND OLD.assigned_to IS NOT NULL THEN
        NEW.assigned_at := NULL;
    END IF;

    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS leads_stamp_assigned_at ON leads;
CREATE TRIGGER leads_stamp_assigned_at
    BEFORE UPDATE ON leads
    FOR EACH ROW EXECUTE FUNCTION trg_leads_stamp_assigned_at();

-- نفس الحكاية للإضافة: ليد بيتولد متعيّن
CREATE OR REPLACE FUNCTION trg_leads_stamp_assigned_at_ins()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.assigned_to IS NOT NULL AND NEW.assigned_at IS NULL THEN
        NEW.assigned_at := now();
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS leads_stamp_assigned_at_ins ON leads;
CREATE TRIGGER leads_stamp_assigned_at_ins
    BEFORE INSERT ON leads
    FOR EACH ROW EXECUTE FUNCTION trg_leads_stamp_assigned_at_ins();

-- ٢. ترقيع الموجود حالياً
--    ⚠️ مش بنخترع تاريخ. أقرب حقيقة معروفة للتعيين هي آخر لمسة
--    فعلية، وآخرها `updated_at`. الغرض إن الحارس مايسحبهمش فوراً.
UPDATE leads
   SET assigned_at = COALESCE(last_contact_at, last_status_change, updated_at, now())
 WHERE assigned_to IS NOT NULL
   AND assigned_at IS NULL;

DO $$
DECLARE n BIGINT; missing BIGINT;
BEGIN
    SELECT count(*) INTO n       FROM leads WHERE assigned_to IS NOT NULL;
    SELECT count(*) INTO missing FROM leads
     WHERE assigned_to IS NOT NULL AND assigned_at IS NULL;
    RAISE NOTICE '✅ متعيّن: % ليد — من غير assigned_at: %', n, missing;
    IF missing > 0 THEN
        RAISE EXCEPTION 'لسه % ليد متعيّن من غير assigned_at', missing;
    END IF;
END $$;
