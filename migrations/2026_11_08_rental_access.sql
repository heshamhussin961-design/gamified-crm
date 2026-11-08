-- No existing company is enrolled automatically. Dedicated provisioner opts in.
CREATE TABLE IF NOT EXISTS crm_installation_access (
 organization_id uuid PRIMARY KEY REFERENCES organizations(id),
 mode text NOT NULL CHECK(mode IN ('owned','rental','evaluation')),
 evaluation_until timestamptz,
 suspended boolean NOT NULL DEFAULT false,
 reason text NOT NULL DEFAULT '' CHECK(length(reason)<=300),
 version integer NOT NULL DEFAULT 1,
 updated_by uuid,
 updated_at timestamptz NOT NULL DEFAULT now(),
 CHECK(mode<>'evaluation' OR evaluation_until IS NOT NULL)
);
