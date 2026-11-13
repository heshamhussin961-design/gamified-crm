-- Private, tenant-bound work queues. Completed queues never delete or reassign leads.
CREATE TABLE IF NOT EXISTS lead_work_batches (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 organization_id uuid NOT NULL REFERENCES organizations(id),
 employee_id uuid NOT NULL REFERENCES employees(id),
 status text NOT NULL DEFAULT 'active' CHECK(status IN ('active','completed')),
 created_at timestamptz NOT NULL DEFAULT now(), completed_at timestamptz,
 UNIQUE(organization_id,id)
);
CREATE UNIQUE INDEX IF NOT EXISTS lead_work_batch_one_active ON lead_work_batches(organization_id,employee_id) WHERE status='active';
CREATE TABLE IF NOT EXISTS lead_work_batch_items (
 organization_id uuid NOT NULL,
 batch_id uuid NOT NULL,
 lead_id uuid NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
 joined_at timestamptz NOT NULL DEFAULT now(),
 outcome text, outcome_at timestamptz, outcome_by uuid REFERENCES employees(id),
 withdrawn_at timestamptz,
 PRIMARY KEY(organization_id,batch_id,lead_id),
 FOREIGN KEY(organization_id,batch_id) REFERENCES lead_work_batches(organization_id,id)
);
CREATE INDEX IF NOT EXISTS lead_work_batch_lead ON lead_work_batch_items(organization_id,lead_id);
ALTER TABLE lead_work_batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE lead_work_batch_items ENABLE ROW LEVEL SECURITY;
-- No PostgREST grants: access only through authenticated, scoped application services.

ALTER TABLE leads ADD COLUMN IF NOT EXISTS work_batch_id uuid REFERENCES lead_work_batches(id);
CREATE INDEX IF NOT EXISTS leads_work_batch ON leads(organization_id,work_batch_id);
CREATE TABLE IF NOT EXISTS lead_batch_runtime (
 organization_id uuid PRIMARY KEY REFERENCES organizations(id), last_success_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE lead_batch_runtime ENABLE ROW LEVEL SECURITY;
