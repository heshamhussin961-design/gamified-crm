-- Durable request identities and indefinite company-chat history, private to the actor.
CREATE TABLE IF NOT EXISTS company_chat_requests (
 organization_id uuid NOT NULL REFERENCES organizations(id),
 actor_id uuid NOT NULL REFERENCES employees(id),
 request_id uuid NOT NULL,
 persona text NOT NULL,
 fingerprint text NOT NULL,
 status text NOT NULL CHECK(status IN ('running','completed','failed','needs_review')),
 response jsonb,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(organization_id,actor_id,request_id)
);
CREATE TABLE IF NOT EXISTS company_chat_messages (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 organization_id uuid NOT NULL REFERENCES organizations(id),
 actor_id uuid NOT NULL REFERENCES employees(id),
 persona text NOT NULL,
 request_id uuid NOT NULL,
 message jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS company_chat_history_idx ON company_chat_messages(organization_id,actor_id,persona,id DESC);
ALTER TABLE company_chat_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE company_chat_messages ENABLE ROW LEVEL SECURITY;
-- Historical conversations keep their old identity for audit; new customer conversations use Yusuf.
ALTER TABLE bot_conversations ALTER COLUMN current_bot SET DEFAULT 'yusuf';
