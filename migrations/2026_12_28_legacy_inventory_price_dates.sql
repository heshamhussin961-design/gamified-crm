-- Preserve the source timestamp exactly, including NULL for undated historical prices.
-- This does not infer a price change from the import date or backfill existing data.
ALTER TABLE listings ADD COLUMN IF NOT EXISTS price_recorded_at timestamptz;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS price_recorded_at timestamptz;
