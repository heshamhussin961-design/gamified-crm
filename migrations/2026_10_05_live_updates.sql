-- التحديث شبه اللحظي (/api/live): الواجهة بتسأل كل كام ثانية «فيه جديد؟» وبتعيد
-- تحميل الشاشة بس لو فيه. ده محتاج `leads.updated_at` يتحدّث مع **أي** تعديل —
-- كان بيتحدّث من بعض المسارات بس (التوزيع) — وفهرس عشان max() يبقى لحظي.
DO $$ BEGIN
    CREATE TRIGGER set_updated_at BEFORE UPDATE ON leads
        FOR EACH ROW EXECUTE FUNCTION set_updated_at();
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

CREATE INDEX IF NOT EXISTS idx_leads_updated_at ON leads (updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_lead_notes_created ON lead_notes (created_at DESC);
