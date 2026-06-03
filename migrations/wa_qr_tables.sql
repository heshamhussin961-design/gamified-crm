-- ═══════════════════════════════════════════════════════════════
--  WhatsApp via QR (Baileys) — multi-account gateway tables
--  Apply once in Supabase SQL editor. Safe to re-run (IF NOT EXISTS).
-- ═══════════════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS wa_accounts (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    label       TEXT NOT NULL,
    phone       TEXT,
    status      TEXT NOT NULL DEFAULT 'connecting',  -- qr|connecting|connected|disconnected
    provider    TEXT NOT NULL DEFAULT 'baileys',     -- baileys|cloud_api
    team_id     UUID REFERENCES teams(id) ON DELETE SET NULL,
    session     JSONB,                               -- encrypted creds (set by gateway)
    last_seen   TIMESTAMPTZ,
    created_by  UUID REFERENCES employees(id) ON DELETE SET NULL,
    created_at  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_wa_accounts_team   ON wa_accounts(team_id);
CREATE INDEX IF NOT EXISTS idx_wa_accounts_status ON wa_accounts(status);

CREATE TABLE IF NOT EXISTS wa_chats (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id      UUID NOT NULL REFERENCES wa_accounts(id) ON DELETE CASCADE,
    chat_jid        TEXT NOT NULL,
    name            TEXT,
    phone           TEXT,
    is_group        BOOLEAN DEFAULT false,
    lead_id         UUID REFERENCES leads(id) ON DELETE SET NULL,
    ai_summary      TEXT,
    ai_score        INT,
    ai_status       TEXT,
    unread          INT DEFAULT 0,
    last_message_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT now(),
    UNIQUE (account_id, chat_jid)
);
CREATE INDEX IF NOT EXISTS idx_wa_chats_account ON wa_chats(account_id, last_message_at DESC);
CREATE INDEX IF NOT EXISTS idx_wa_chats_phone   ON wa_chats(phone);

CREATE TABLE IF NOT EXISTS wa_messages (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id  UUID NOT NULL REFERENCES wa_accounts(id) ON DELETE CASCADE,
    chat_id     UUID REFERENCES wa_chats(id) ON DELETE CASCADE,
    direction   TEXT NOT NULL,        -- inbound|outbound
    body        TEXT,
    type        TEXT DEFAULT 'text',
    media_url   TEXT,
    wa_msg_id   TEXT,
    ts          TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_wa_messages_chat ON wa_messages(chat_id, ts);

ALTER TABLE wa_accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE wa_chats    ENABLE ROW LEVEL SECURITY;
ALTER TABLE wa_messages ENABLE ROW LEVEL SECURITY;
DO $$ BEGIN
    CREATE POLICY wa_accounts_admin ON wa_accounts FOR ALL USING (
        EXISTS (SELECT 1 FROM employees WHERE id = auth.uid() AND role IN ('admin','manager'))
    );
    EXCEPTION WHEN duplicate_object THEN NULL;
END $$;
DO $$ BEGIN
    CREATE POLICY wa_chats_read ON wa_chats FOR SELECT USING (true);
    EXCEPTION WHEN duplicate_object THEN NULL;
END $$;
DO $$ BEGIN
    CREATE POLICY wa_messages_read ON wa_messages FOR SELECT USING (true);
    EXCEPTION WHEN duplicate_object THEN NULL;
END $$;
