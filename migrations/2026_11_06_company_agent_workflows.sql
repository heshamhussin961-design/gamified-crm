-- Durable, tenant-bound internal company work. No external action capability.
CREATE TABLE IF NOT EXISTS company_agent_workflows (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 organization_id uuid NOT NULL REFERENCES organizations(id),
 created_by uuid NOT NULL REFERENCES employees(id),
 request_id uuid NOT NULL,
 fingerprint text NOT NULL,
 instruction text NOT NULL,
 inputs jsonb NOT NULL DEFAULT '{}',
 status text NOT NULL DEFAULT 'queued' CHECK(status IN
   ('queued','planning','running','succeeded','failed','blocked','cancelled','needs_review')),
 plan jsonb,
 result jsonb,
 error text,
 budget_usd numeric(12,6) NOT NULL CHECK(budget_usd>0 AND budget_usd<=4),
 cost_usd numeric(12,6) NOT NULL DEFAULT 0 CHECK(cost_usd>=0),
 uncertain_reserved_usd numeric(12,6) NOT NULL DEFAULT 0 CHECK(uncertain_reserved_usd>=0),
 lease_token uuid,
 lease_until timestamptz,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(organization_id,created_by,request_id),
 UNIQUE(organization_id,id)
);
CREATE INDEX IF NOT EXISTS company_agent_queue_idx ON company_agent_workflows(status,created_at);
CREATE TABLE IF NOT EXISTS company_agent_steps (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 organization_id uuid NOT NULL,
 workflow_id uuid NOT NULL,
 step_key text NOT NULL,
 agent text NOT NULL,
 title text NOT NULL,
 instruction text NOT NULL,
 depends_on jsonb NOT NULL DEFAULT '[]',
 deliverable text NOT NULL DEFAULT 'text' CHECK(deliverable IN ('text','file','image','ticket')),
 status text NOT NULL DEFAULT 'waiting' CHECK(status IN
   ('waiting','running','succeeded','failed','blocked','needs_review','cancelled')),
 output jsonb,
 session jsonb,
 cost_usd numeric(12,6) NOT NULL DEFAULT 0,
 error text,
 started_at timestamptz,
 completed_at timestamptz,
 UNIQUE(workflow_id,step_key),
 FOREIGN KEY(organization_id,workflow_id) REFERENCES company_agent_workflows(organization_id,id)
);
CREATE TABLE IF NOT EXISTS company_agent_events (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 organization_id uuid NOT NULL,
 workflow_id uuid NOT NULL,
 kind text NOT NULL,
 details jsonb NOT NULL DEFAULT '{}',
 created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(organization_id,workflow_id) REFERENCES company_agent_workflows(organization_id,id)
);
ALTER TABLE company_agent_workflows ENABLE ROW LEVEL SECURITY;
ALTER TABLE company_agent_steps ENABLE ROW LEVEL SECURITY;
ALTER TABLE company_agent_events ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS company_support_tickets (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 organization_id uuid NOT NULL,
 workflow_id uuid NOT NULL,
 step_key text NOT NULL,
 created_by uuid NOT NULL REFERENCES employees(id),
 title text NOT NULL,
 description text NOT NULL,
 status text NOT NULL DEFAULT 'open' CHECK(status IN ('open','in_progress','resolved')),
 resolution text,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(workflow_id,step_key),
 FOREIGN KEY(organization_id,workflow_id) REFERENCES company_agent_workflows(organization_id,id)
);
ALTER TABLE company_support_tickets ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS company_agent_worker_state (
 worker_key text PRIMARY KEY,
 last_seen timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE company_agent_worker_state ENABLE ROW LEVEL SECURITY;
-- Routes and the worker use explicit organization checks. No anonymous grants.
