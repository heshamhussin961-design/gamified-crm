-- ============================================================
-- أرشيف الليدز المشترك (Lead Pool)
-- تتبّع مين رجّع الليد للأرشيف وإمتى.
-- آمن لإعادة التشغيل (idempotent).
-- ============================================================

DO $$ BEGIN ALTER TABLE leads ADD COLUMN assigned_at timestamptz; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN released_at timestamptz; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN released_by uuid REFERENCES employees(id) ON DELETE SET NULL; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- فهرس للأرشيف: الليدز غير المخصّصة والنشطة
CREATE INDEX IF NOT EXISTS idx_leads_pool ON leads(created_at DESC) WHERE assigned_to IS NULL AND is_active = true;
