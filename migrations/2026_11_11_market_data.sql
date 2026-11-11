-- Public market snapshots are separate from the company's own accounting transactions.
CREATE TABLE IF NOT EXISTS market_snapshots (
 id uuid PRIMARY KEY,
 organization_id uuid NOT NULL REFERENCES organizations(id),
 source text NOT NULL CHECK(source IN ('dari','dxbinteract')),
 captured_at timestamptz NOT NULL,
 imported_at timestamptz NOT NULL DEFAULT now(),
 source_url text NOT NULL,
 content_sha256 text NOT NULL,
 record_count integer NOT NULL CHECK(record_count >= 0),
 source_total integer,
 coverage text NOT NULL CHECK(coverage IN ('full_export','visible_sample')),
 summary jsonb NOT NULL DEFAULT '{}',
 UNIQUE(organization_id,source,content_sha256),
 UNIQUE(organization_id,id)
);
CREATE INDEX IF NOT EXISTS market_snapshots_latest ON market_snapshots(organization_id,source,captured_at DESC);
CREATE TABLE IF NOT EXISTS market_sales (
 organization_id uuid NOT NULL,
 snapshot_id uuid NOT NULL,
 row_no integer NOT NULL,
 sale_date date NOT NULL,
 emirate text NOT NULL CHECK(emirate IN ('Dubai','Abu Dhabi')),
 project text NOT NULL DEFAULT '',
 district text NOT NULL DEFAULT '',
 community text NOT NULL DEFAULT '',
 asset_class text NOT NULL DEFAULT '',
 property_type text NOT NULL DEFAULT '',
 layout text NOT NULL DEFAULT '',
 sale_type text NOT NULL DEFAULT '',
 sequence text NOT NULL DEFAULT '',
 price_aed numeric CHECK(price_aed >= 0),
 area_sqm numeric CHECK(area_sqm >= 0),
 plot_sqm numeric CHECK(plot_sqm >= 0),
 rate_sqm numeric CHECK(rate_sqm >= 0),
 share numeric CHECK(share >= 0 AND share <= 1),
 original jsonb NOT NULL,
 PRIMARY KEY(snapshot_id,row_no),
 FOREIGN KEY(organization_id,snapshot_id) REFERENCES market_snapshots(organization_id,id)
);
CREATE INDEX IF NOT EXISTS market_sales_dates ON market_sales(organization_id,snapshot_id,sale_date DESC,row_no);
CREATE INDEX IF NOT EXISTS market_sales_projects ON market_sales(organization_id,snapshot_id,project);
ALTER TABLE market_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE market_sales ENABLE ROW LEVEL SECURITY;
