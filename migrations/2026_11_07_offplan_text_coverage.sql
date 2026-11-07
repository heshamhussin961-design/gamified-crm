-- Preserve page-level extraction/OCR provenance separately from original PDF bytes.
ALTER TABLE offplan_catalog_assets ADD COLUMN IF NOT EXISTS text_details jsonb NOT NULL DEFAULT '{}'::jsonb;
