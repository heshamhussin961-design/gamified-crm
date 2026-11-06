-- Additive catalogue import; existing projects, offers and ownership remain intact.
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS source text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS source_id text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS source_url text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS source_synced_at timestamptz;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS source_updated_at timestamptz;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS source_handover text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS source_sale_status text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS source_country text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS source_region text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS source_complete boolean NOT NULL DEFAULT true;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS translation_status text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS name_ar text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS description_ar text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS developer_ar text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS location_ar text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS city_ar text;
ALTER TABLE developers ADD COLUMN IF NOT EXISTS catalog_source_id text;
ALTER TABLE developers ADD COLUMN IF NOT EXISTS catalog_source_data jsonb;
ALTER TABLE developers ADD COLUMN IF NOT EXISTS catalog_source_ar jsonb;
ALTER TABLE developers ADD COLUMN IF NOT EXISTS catalog_synced_at timestamptz;
ALTER TABLE developers ADD COLUMN IF NOT EXISTS name_ar text;
CREATE UNIQUE INDEX IF NOT EXISTS developers_catalog_identity ON developers(organization_id,catalog_source_id) WHERE catalog_source_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS offplan_source_identity ON offplan_projects(organization_id,source,source_id) WHERE source_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS offplan_source_data (
 project_id uuid PRIMARY KEY REFERENCES offplan_projects(id) ON DELETE CASCADE,
 organization_id uuid NOT NULL REFERENCES organizations(id),
 original jsonb NOT NULL,
 arabic jsonb NOT NULL DEFAULT '{}',
 arabic_labels jsonb NOT NULL DEFAULT '{}',
 source_hash text NOT NULL,
 translation_source_hash text,
 captured_at timestamptz NOT NULL,
 translation_updated_at timestamptz
);
CREATE INDEX IF NOT EXISTS offplan_source_org ON offplan_source_data(organization_id);
ALTER TABLE offplan_source_data ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS offplan_sync_runs (
 id uuid PRIMARY KEY,
 organization_id uuid NOT NULL REFERENCES organizations(id),
 source text NOT NULL,
 started_at timestamptz NOT NULL,
 updated_at timestamptz NOT NULL DEFAULT now(),
 status text NOT NULL,
 summary jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS offplan_sync_org ON offplan_sync_runs(organization_id,started_at DESC);
ALTER TABLE offplan_sync_runs ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS offplan_catalog_assets (
 organization_id uuid NOT NULL REFERENCES organizations(id),
 asset_key text NOT NULL,
 source_url text NOT NULL,
 status text NOT NULL DEFAULT 'pending',
 mime text,
 bytes bigint,
 content_sha256 text,
 source_bytes bigint,
 source_sha256 text,
 image_optimized boolean NOT NULL DEFAULT false,
 compress_pdf boolean NOT NULL DEFAULT false,
 pdf_optimized boolean NOT NULL DEFAULT false,
 etag text,
 error text,
 saved_at timestamptz,
 checked_at timestamptz,
 original_text text,
 arabic_text text,
 text_status text,
 PRIMARY KEY(organization_id,asset_key)
);
ALTER TABLE offplan_catalog_assets ENABLE ROW LEVEL SECURITY;
CREATE INDEX IF NOT EXISTS offplan_assets_content ON offplan_catalog_assets(organization_id,content_sha256) WHERE status='ready';
CREATE TABLE IF NOT EXISTS offplan_translation_cache (
 organization_id uuid NOT NULL REFERENCES organizations(id),
 source_hash text NOT NULL,
 original text NOT NULL,
 arabic text NOT NULL,
 model text NOT NULL,
 translated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(organization_id,source_hash)
);
ALTER TABLE offplan_translation_cache ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS offplan_translation_batches (
 organization_id uuid NOT NULL REFERENCES organizations(id),
 batch_key text NOT NULL,
 status text NOT NULL,
 reserved_usd numeric NOT NULL,
 cost_usd numeric,
 response_id text,
 original jsonb,
 output text,
 error text,
 created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(organization_id,batch_key)
);
ALTER TABLE offplan_translation_batches ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS offplan_translation_budgets (
 organization_id uuid PRIMARY KEY REFERENCES organizations(id),
 approved_usd numeric NOT NULL DEFAULT 0 CHECK(approved_usd >= 0),
 spent_and_reserved_usd numeric NOT NULL DEFAULT 0 CHECK(spent_and_reserved_usd >= 0),
 approval_note text,
 updated_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE offplan_translation_budgets ENABLE ROW LEVEL SECURITY;
