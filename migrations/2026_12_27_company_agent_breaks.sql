-- Internal scheduling only. The UI sees durations, never who requested a break.
CREATE TABLE IF NOT EXISTS company_agent_breaks (
    organization_id uuid NOT NULL REFERENCES organizations(id),
    agent text NOT NULL CHECK (agent IN ('barq','salma','yusuf','mahmoud','layla','mirna','noor','hana','mustafa','dareen','farah')),
    minutes smallint NOT NULL CHECK (minutes IN (5,10,15,30)),
    requested_by uuid NOT NULL REFERENCES employees(id),
    requested_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    PRIMARY KEY (organization_id,agent)
);
ALTER TABLE company_agent_breaks ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON company_agent_breaks FROM PUBLIC;
-- Same service-only access as company_agent_workflows. No browser grants.
