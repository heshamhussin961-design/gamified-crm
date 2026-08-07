-- ═══════════════════════════════════════════════════════════════
--  قيد فريد على رقم الليد — الحزام الأخير
-- ═══════════════════════════════════════════════════════════════
--
--  الكود بقى بيفحص قبل الإضافة في كل مسار (`lead_upsert.py`)، بس
--  الفحص في بايثون بيعدّي في حالة واحدة: **اتنين بيضيفوا نفس الرقم
--  في نفس اللحظة**. جونيكورن شغّال ٤ عمال × ٨ خيوط — الفحص بيقول
--  «مش موجود» للاتنين، والاتنين بيضيفوا.
--
--  الحالة دي نادرة، بس بتحصل بالظبط لما اتنين مندوبين يشتغلوا على
--  نفس القايمة — يعني في أكتر لحظة بتهمّ.
--
--  ⚠️ الفهرس **جزئي** (`WHERE is_active`): الليد المعطّل (المدموج،
--  أو المؤرشف) مايمنعش إن رقمه يترجع تاني. من غير الشرط ده، إعادة
--  تفعيل عميل قديم بتفشل من غير سبب مفهوم.
--
--  لازم يتشغّل **بعد** `scripts/merge_duplicate_leads.py --apply`،
--  وإلا هيفشل على الـ٢٨ نسخة الموجودة.

-- ١) اتأكد إن مافيش مكرر لسه. لو طلع رقم هنا، متكملش —
--    شغّل سكريبت الدمج الأول.
DO $$
DECLARE dups INT;
BEGIN
    SELECT count(*) INTO dups FROM (
        SELECT phone_clean FROM leads
        WHERE is_active AND phone_clean IS NOT NULL AND phone_clean <> ''
        GROUP BY phone_clean HAVING count(*) > 1
    ) d;
    IF dups > 0 THEN
        RAISE EXCEPTION 'لسه فيه % رقم مكرر — شغّل scripts/merge_duplicate_leads.py --apply الأول', dups;
    END IF;
END $$;

-- ٢) الفهرس الفريد.
--    `CONCURRENTLY` مش مستخدم عشان الأمر جوه transaction مع الفحص
--    اللي فوق. الجدول ١٠ آلاف صف — القفل ثواني.
CREATE UNIQUE INDEX IF NOT EXISTS uq_leads_phone_active
    ON leads (phone_clean)
    WHERE is_active AND phone_clean IS NOT NULL AND phone_clean <> '';

-- ٣) تأكيد
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE indexname = 'uq_leads_phone_active') THEN
        RAISE EXCEPTION 'الفهرس ماتعملش';
    END IF;
    RAISE NOTICE '✅ uq_leads_phone_active اتعمل — التكرار مقفول على مستوى قاعدة البيانات';
END $$;
