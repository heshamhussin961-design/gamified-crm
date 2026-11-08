-- A reviewed form in a private chat is an executable request, not model authority.
CREATE TABLE IF NOT EXISTS company_chat_actions (
 organization_id uuid NOT NULL REFERENCES organizations(id),
 actor_id uuid NOT NULL REFERENCES employees(id),
 id uuid NOT NULL,
 persona text NOT NULL,
 kind text NOT NULL CHECK(kind IN ('employee_create')),
 defaults jsonb NOT NULL DEFAULT '{}',
 status text NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','running','succeeded','failed','needs_review')),
 result jsonb,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(organization_id,actor_id,id)
);
ALTER TABLE company_chat_actions ENABLE ROW LEVEL SECURITY;

