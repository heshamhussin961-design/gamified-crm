-- Construction-only project ledger. No access from the anonymous REST role.
CREATE TABLE IF NOT EXISTS construction_sites (
    organization_id uuid NOT NULL REFERENCES organizations(id),
    id uuid NOT NULL, details jsonb NOT NULL,
    staff uuid REFERENCES employees(id), created_by uuid NOT NULL REFERENCES employees(id),
    revision bigint NOT NULL DEFAULT 1, updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(organization_id,id)
);
CREATE TABLE IF NOT EXISTS construction_records (
    organization_id uuid NOT NULL, site_id uuid NOT NULL, id uuid NOT NULL,
    kind text NOT NULL, details jsonb NOT NULL, attachment text,
    created_by uuid NOT NULL REFERENCES employees(id), updated_by uuid NOT NULL REFERENCES employees(id),
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(organization_id,site_id,id),
    FOREIGN KEY(organization_id,site_id) REFERENCES construction_sites(organization_id,id)
);
CREATE TABLE IF NOT EXISTS construction_log (
    organization_id uuid NOT NULL, site_id uuid NOT NULL, revision bigint NOT NULL,
    actor_id uuid NOT NULL REFERENCES employees(id), kind text NOT NULL, record_id uuid,
    entry jsonb NOT NULL, recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(organization_id,site_id,revision),
    FOREIGN KEY(organization_id,site_id) REFERENCES construction_sites(organization_id,id)
);
REVOKE ALL ON construction_sites,construction_records,construction_log FROM PUBLIC,alsaeb_api,anon,authenticated;
ALTER TABLE construction_sites ENABLE ROW LEVEL SECURITY;
ALTER TABLE construction_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE construction_log ENABLE ROW LEVEL SECURITY;
