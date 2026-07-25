-- ============================================================
-- أعمدة الليدز الإضافية (فلاتر Pixxi + أرشيف الليدز)
-- آمن لإعادة التشغيل (idempotent).
-- ============================================================

DO $$ BEGIN ALTER TABLE leads ADD COLUMN budget NUMERIC; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN preferred_location TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN property_type TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN bedrooms TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN nationality TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN utm_campaign TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN facebook_form_id TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

CREATE INDEX IF NOT EXISTS idx_leads_property_type ON leads(property_type);
CREATE INDEX IF NOT EXISTS idx_leads_nationality ON leads(nationality);
