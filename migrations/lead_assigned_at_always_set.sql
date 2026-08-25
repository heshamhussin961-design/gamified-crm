-- ═══════════════════════════════════════════════════════════════════
--  assigned_at لازم يبقى مكتوب دايمًا لأي ليد متعيّن
-- ═══════════════════════════════════════════════════════════════════
--
--  ⚠️ **السبب — باگ اتكشف في التحقق على الإنتاج، مش نظري:**
--
--  ترتيب ليدز الموظف بقى `order=assigned_at.desc,created_at.desc`.
--  في بوستجرس، `DESC` افتراضيه **NULLS FIRST** — يعني أي ليد
--  `assigned_at` بتاعه فاضي بيطلع **فوق** الليدز اللي وصلت الموظف
--  حالاً. ده عكس المطلوب بالظبط.
--
--  وماينفعش نتصرّف من التطبيق: `postgrest-py` بتاعت النسخة دي بتعرف
--  تكتب `.nullsfirst` بس — مافيش طريقة تخرّج `nullslast` من الباني.
--  (اتأكدنا من `inspect.getsource` جوّه الكونتينر.)
--
--  فالحل إن الحالة دي **مايبقالهاش وجود**: أي ليد متعيّن بيبقى
--  `assigned_at` بتاعه مكتوب. والضمانة تريجر في القاعدة مش سطر في
--  كل مسار — عشان مسار رابع جديد مايفوّتهاش.

-- ── ١. التريجر ──
CREATE OR REPLACE FUNCTION stamp_lead_assigned_at()
RETURNS TRIGGER AS $$
BEGIN
  -- الليد بيتعيّن لحد جديد → نختمه بوقت التعيين.
  IF NEW.assigned_to IS NOT NULL
     AND (TG_OP = 'INSERT'
          OR OLD.assigned_to IS DISTINCT FROM NEW.assigned_to) THEN
    -- ⚠️ `coalesce` مش إسناد مباشر: لو اللي بيعيّن بعت `assigned_at`
    -- بنفسه (زي `create_lead`) بنحترم قيمته. التريجر بيغطّي الناسي،
    -- مش بيلغي اللي فاكر.
    NEW.assigned_at := coalesce(NEW.assigned_at, now());

  -- تعديل عادي على ليد متعيّن و`assigned_at` فاضي (بيانات قديمة) →
  -- نملاه من تاريخ الإنشاء. مش من `now()` — الليد ده مش وصل الموظف
  -- دلوقتي، وختمه بالنهاردة كان هيقفّزه لأول القايمة بالغلط.
  ELSIF NEW.assigned_to IS NOT NULL AND NEW.assigned_at IS NULL THEN
    NEW.assigned_at := NEW.created_at;

  -- الليد رجع للبول → الختم يتشال معاه.
  ELSIF NEW.assigned_to IS NULL THEN
    NEW.assigned_at := NULL;
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_stamp_lead_assigned_at ON leads;
CREATE TRIGGER trg_stamp_lead_assigned_at
  BEFORE INSERT OR UPDATE OF assigned_to, assigned_at ON leads
  FOR EACH ROW EXECUTE FUNCTION stamp_lead_assigned_at();

-- ── ٢. تعويض البيانات القديمة ──
--  آمن لإعادة التشغيل، وبيلمس الصفوف الناقصة بس. وقت الترحيل ده
--  كان العدد **صفر** على الإنتاج (كل ليد متعيّن كان مختوم فعلاً) —
--  السطر موجود عشان التركيبات التانية والبيانات المستوردة.
UPDATE leads
   SET assigned_at = created_at
 WHERE assigned_to IS NOT NULL
   AND assigned_at IS NULL;

-- ── ٣. فهرس الترتيب ──
--  ترتيب الموظف بيمشي على (assigned_to, assigned_at DESC).
CREATE INDEX IF NOT EXISTS idx_leads_assigned_to_assigned_at
  ON leads (assigned_to, assigned_at DESC) WHERE is_active;
