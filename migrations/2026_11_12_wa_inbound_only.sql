-- Dedicated company number: durable inbound work and explicit handover state.
-- Private server tables; no PostgREST grants or client policies.
CREATE TABLE IF NOT EXISTS wa_inbound_states (
 organization_id uuid NOT NULL REFERENCES organizations(id),
 account_id uuid NOT NULL REFERENCES wa_accounts(id),
 chat_jid text NOT NULL,
 human_hold boolean NOT NULL DEFAULT false,
 opted_out boolean NOT NULL DEFAULT false,
 PRIMARY KEY(organization_id,account_id,chat_jid)
);
CREATE TABLE IF NOT EXISTS wa_inbound_jobs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 organization_id uuid NOT NULL REFERENCES organizations(id),
 account_id uuid NOT NULL REFERENCES wa_accounts(id),
 chat_id uuid NOT NULL REFERENCES wa_chats(id),
 lead_id uuid REFERENCES leads(id),
 chat_jid text NOT NULL,
 wa_msg_id text NOT NULL,
 status text NOT NULL,
 reply text,
 reply_message_id text,
 cost_usd numeric NOT NULL DEFAULT 0,
 error_code text,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(organization_id,account_id,wa_msg_id)
);
CREATE INDEX IF NOT EXISTS wa_inbound_pending ON wa_inbound_jobs(organization_id,account_id,created_at) WHERE status='queued';
ALTER TABLE wa_inbound_states ENABLE ROW LEVEL SECURITY;
ALTER TABLE wa_inbound_jobs ENABLE ROW LEVEL SECURITY;
