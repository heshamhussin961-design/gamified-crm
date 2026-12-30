-- =====================================================================
-- AlSaeb CRM — LOCAL PostgreSQL SCHEMA (VPS)
-- Adapted from schema_complete.sql — stripped of Supabase-specific:
--   - RLS policies (not needed: only Flask accesses this DB)
--   - auth.uid() references
--   - auth.users trigger
-- Safe to run multiple times (IF NOT EXISTS / OR REPLACE / EXCEPTION)
-- =====================================================================
-- Ensure pgcrypto for gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- =====================================================================
-- AlSaeb CRM — COMPLETE DATABASE SCHEMA
-- Consolidated from: schema.sql → v2 → v3 → v4 → v5 → v6 → v7
-- Safe to run multiple times (IF NOT EXISTS / OR REPLACE / EXCEPTION)
-- Run this ONCE in Supabase Dashboard → SQL Editor → paste → Run
-- =====================================================================

-- ==================== ENUMS ====================
DO $$ BEGIN CREATE TYPE user_role AS ENUM ('admin', 'manager', 'sales_agent'); EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN CREATE TYPE lead_status AS ENUM ('new', 'contacted', 'interested', 'meeting_set', 'negotiation', 'closed_won', 'closed_lost', 'rejected', 'no_answer', 'hot'); EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN CREATE TYPE action_type AS ENUM ('call_made', 'whatsapp_sent', 'deal_closed', 'note_added', 'whatsapp_received', 'call_received', 'meeting_booked', 'lead_upgraded', 'ai_hint_used', 'lead_locked', 'lead_unlocked', 'status_changed', 'quest_completed', 'item_purchased', 'check_in', 'check_out', 'lead_updated'); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- Extend enums (v2)
-- [Removed: service_all policy block — not needed for local DB]

DO $$ BEGIN BEGIN ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'manager'; EXCEPTION WHEN OTHERS THEN NULL; END; EXCEPTION WHEN OTHERS THEN NULL; END$$;
-- owner = أعلى من admin. بياخد كل صلاحيات الأدمن (عبر core.ROLE_ALIASES)
-- زائد الصلاحيات الحساسة اللي مش بتتدّي لكل أدمن (wa.investigate).
DO $$ BEGIN BEGIN ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'owner'; EXCEPTION WHEN OTHERS THEN NULL; END; EXCEPTION WHEN OTHERS THEN NULL; END$$;

-- =====================================================================
-- CORE TABLES
-- =====================================================================

-- 1. Employees (Players)
CREATE TABLE IF NOT EXISTS employees (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email         TEXT UNIQUE NOT NULL,
  full_name     TEXT NOT NULL,
  avatar_url    TEXT,
  role          user_role DEFAULT 'sales_agent',
  level         INT DEFAULT 1,
  title         TEXT DEFAULT 'Junior Scraper',
  total_xp      BIGINT DEFAULT 0,
  current_xp    BIGINT DEFAULT 0,
  syb_coins     BIGINT DEFAULT 0,
  total_deals   INT DEFAULT 0,
  total_leads   INT DEFAULT 0,
  is_active     BOOLEAN DEFAULT true,
  created_at    TIMESTAMPTZ DEFAULT now(),
  updated_at    TIMESTAMPTZ DEFAULT now()
);

-- Employees: additional columns
ALTER TABLE employees ADD COLUMN IF NOT EXISTS team_id         UUID;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS team            TEXT;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS total_messages  INT DEFAULT 0;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS total_calls     INT DEFAULT 0;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS last_action_at  TIMESTAMPTZ;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS daily_streak    INT DEFAULT 0;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS archived_at     TIMESTAMPTZ;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS gdpr_deleted_at TIMESTAMPTZ;
-- v7 antigravity columns
DO $$ BEGIN ALTER TABLE employees ADD COLUMN stamina INT DEFAULT 100; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE employees ADD COLUMN max_stamina INT DEFAULT 100; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE employees ADD COLUMN avatar_color TEXT DEFAULT '#3b82f6'; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
-- نسخة الواجهة اللي متصفح الموظف شغّال عليها فعليًا. بتتسجّل من هيدر
-- `X-App-Build` مع أي طلب — عشان نعرف مين شايف آخر نشر ومين لسه على
-- تبويب قديم مفتوح من الصبح.
DO $$ BEGIN ALTER TABLE employees ADD COLUMN client_build TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE employees ADD COLUMN client_build_at TIMESTAMPTZ; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
-- v8: Lock employee (block login)
DO $$ BEGIN ALTER TABLE employees ADD COLUMN is_locked BOOLEAN DEFAULT false; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE employees ADD COLUMN locked_at TIMESTAMPTZ; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE employees ADD COLUMN locked_reason TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE employees ADD COLUMN last_seen_at TIMESTAMPTZ; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- ═══════════════════════════════════════════════════════════════
-- v8: Document Archive System
-- ═══════════════════════════════════════════════════════════════
CREATE TABLE IF NOT EXISTS documents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title           TEXT NOT NULL,
    description     TEXT,
    file_url        TEXT NOT NULL,           -- Supabase Storage public URL
    file_name       TEXT NOT NULL,
    file_size       BIGINT,
    mime_type       TEXT,
    -- Entity binding (one of these will be set)
    entity_type     TEXT NOT NULL CHECK (entity_type IN ('employee', 'lead', 'transaction', 'property', 'contract', 'general')),
    entity_id       UUID,                    -- nullable for 'general'
    -- Tagging
    category        TEXT,                    -- 'photo', 'contract', 'id', 'invoice', 'other'
    tags            TEXT[],
    -- Audit
    uploaded_by     UUID REFERENCES employees(id) ON DELETE SET NULL,
    uploaded_at     TIMESTAMPTZ DEFAULT now(),
    deleted_at      TIMESTAMPTZ,
    metadata        JSONB DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_docs_entity ON documents(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_docs_category ON documents(category);
CREATE INDEX IF NOT EXISTS idx_docs_uploaded_at ON documents(uploaded_at DESC);
CREATE INDEX IF NOT EXISTS idx_docs_uploaded_by ON documents(uploaded_by);

-- ═══════════════════════════════════════════════════════════════
-- v9: AI Bot System (3 bots — Khaled / Yusuf / Sara)
-- ═══════════════════════════════════════════════════════════════
CREATE TABLE IF NOT EXISTS bot_conversations (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    whatsapp_number   TEXT NOT NULL,
    current_bot       TEXT NOT NULL DEFAULT 'khaled' CHECK (current_bot IN ('khaled', 'yusuf', 'sara')),
    state             TEXT DEFAULT 'active' CHECK (state IN ('active', 'handed_off', 'rejected', 'closed')),
    customer_name     TEXT,
    customer_data     JSONB DEFAULT '{}'::jsonb,   -- collected info: budget, location, type, etc.
    handed_off_to     UUID REFERENCES employees(id) ON DELETE SET NULL,
    handed_off_at     TIMESTAMPTZ,
    handoff_summary   TEXT,
    created_at        TIMESTAMPTZ DEFAULT now(),
    updated_at        TIMESTAMPTZ DEFAULT now(),
    last_message_at   TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_botconv_phone ON bot_conversations(whatsapp_number);
CREATE INDEX IF NOT EXISTS idx_botconv_state ON bot_conversations(state);
CREATE INDEX IF NOT EXISTS idx_botconv_last ON bot_conversations(last_message_at DESC);

CREATE TABLE IF NOT EXISTS bot_messages (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id   UUID REFERENCES bot_conversations(id) ON DELETE CASCADE,
    role              TEXT NOT NULL CHECK (role IN ('user', 'bot', 'system')),
    bot_name          TEXT,                          -- khaled/yusuf/sara if role='bot'
    content           TEXT NOT NULL,
    created_at        TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_botmsg_conv ON bot_messages(conversation_id, created_at);

-- Bulk outreach tracking (resumable mass-template campaigns)
CREATE TABLE IF NOT EXISTS bot_outreach (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    phone       TEXT NOT NULL,
    template    TEXT NOT NULL,
    status      TEXT DEFAULT 'sent' CHECK (status IN ('sent','failed')),
    sent_at     TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_outreach_tpl   ON bot_outreach(template);
CREATE INDEX IF NOT EXISTS idx_outreach_phone ON bot_outreach(phone);
CREATE UNIQUE INDEX IF NOT EXISTS uq_outreach_phone_tpl ON bot_outreach(phone, template);

-- رقم واتساب الموظف (عشان البوت يبعتله إشعارات العملاء المحوّلين)
ALTER TABLE employees ADD COLUMN IF NOT EXISTS whatsapp TEXT;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS phone TEXT;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS work_email TEXT;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS job_title TEXT;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS brn_number TEXT;


CREATE TABLE IF NOT EXISTS job_applications (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    whatsapp_number   TEXT,
    applicant_name    TEXT,
    cv_url            TEXT,
    position_applied  TEXT,
    experience_years  INT,
    expected_salary   NUMERIC(10,2),
    availability      TEXT,
    skills            TEXT,
    ai_evaluation     TEXT,
    ai_score          INT,                          -- 0..100
    is_qualified      BOOLEAN,
    status            TEXT DEFAULT 'pending' CHECK (status IN ('pending','screening','qualified','rejected','hired','archived')),
    forwarded_to      UUID REFERENCES employees(id) ON DELETE SET NULL,
    rejection_reason  TEXT,
    created_at        TIMESTAMPTZ DEFAULT now(),
    updated_at        TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON job_applications(status);
CREATE INDEX IF NOT EXISTS idx_jobs_phone ON job_applications(whatsapp_number);
DO $$ BEGIN ALTER TABLE employees ADD COLUMN status TEXT DEFAULT 'offline'; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE employees ADD COLUMN professional_mode BOOLEAN DEFAULT false; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- 2. Projects
CREATE TABLE IF NOT EXISTS projects (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name          TEXT NOT NULL,
  slug          TEXT UNIQUE NOT NULL,
  created_at    TIMESTAMPTZ DEFAULT now()
);

-- 3. Leads
CREATE TABLE IF NOT EXISTS leads (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  phone           TEXT NOT NULL,
  phone_clean     TEXT NOT NULL,
  name            TEXT,
  project_id      UUID REFERENCES projects(id),
  assigned_to     UUID REFERENCES employees(id),
  status          lead_status DEFAULT 'new',
  source          TEXT,
  imported_from   TEXT,
  country_code    TEXT,
  quality         TEXT DEFAULT 'unknown',
  last_contact_at TIMESTAMPTZ,
  is_active       BOOLEAN DEFAULT true,
  created_at      TIMESTAMPTZ DEFAULT now(),
  updated_at      TIMESTAMPTZ DEFAULT now()
);

-- ⚠️ الجدول ده كان **قبل** `leads` وهو بيراجعه (`REFERENCES leads(id)`).
-- على قاعدة جديدة كان بيرمي "relation leads does not exist" ٣ مرات
-- (الجدول + فهرسين)، فالجدول مايتعملش خالص. الإنتاج مش متأثر.
-- سجل تحويل العملاء للموظفين + التذكير لحد ما الموظف يستلم (visibility للمدير)
CREATE TABLE IF NOT EXISTS lead_handoffs (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id            UUID REFERENCES leads(id) ON DELETE SET NULL,
    employee_id        UUID REFERENCES employees(id) ON DELETE SET NULL,
    customer_phone     TEXT NOT NULL,
    customer_name      TEXT,
    summary            TEXT,                       -- مواصفات العميل المجمّعة
    recommended_action TEXT,                       -- call | whatsapp
    ai_score           INT,
    account_id         UUID,                       -- حساب الـ QR اللي يتبعت منه
    chat_jid           TEXT,                       -- محادثة العميل الأصلية
    status             TEXT DEFAULT 'pending' CHECK (status IN ('pending','acknowledged','expired','cancelled')),
    reminders_sent     INT DEFAULT 0,
    last_reminder_at   TIMESTAMPTZ,
    acknowledged_at    TIMESTAMPTZ,
    created_at         TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_handoff_status   ON lead_handoffs(status);
CREATE INDEX IF NOT EXISTS idx_handoff_employee ON lead_handoffs(employee_id);
CREATE INDEX IF NOT EXISTS idx_handoff_created  ON lead_handoffs(created_at DESC);

-- ⚠️ الأعمدة دي كانت **فوق** قبل `CREATE TABLE leads` بـ١٥٠ سطر.
-- `EXCEPTION WHEN duplicate_column` مابيمسكش `undefined_table`، فعلى
-- قاعدة جديدة السطور دي كانت بتقع في صمت والجدول يطلع ناقص ٧ أعمدة
-- (email, budget, notes, property_type...). الإنتاج مش متأثر لأن
-- قاعدته عندها الأعمدة — اللي كان بيتكسر **أي بيئة جديدة**.
DO $$ BEGIN ALTER TABLE leads ADD COLUMN email TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN budget NUMERIC; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN preferred_location TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN property_type TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN notes TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN followup_deadline TIMESTAMPTZ; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN followup_set_at TIMESTAMPTZ; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

ALTER TABLE leads ADD COLUMN IF NOT EXISTS contact_count INT DEFAULT 0;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS locked_by     UUID REFERENCES employees(id);
ALTER TABLE leads ADD COLUMN IF NOT EXISTS locked_at     TIMESTAMPTZ;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS lock_expires  TIMESTAMPTZ;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS notes_count   INT DEFAULT 0;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS last_status_change TIMESTAMPTZ;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS lead_score      INT;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS score_updated_at TIMESTAMPTZ;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS ai_summary       TEXT;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS archived_at      TIMESTAMPTZ;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS next_follow_up   TIMESTAMPTZ;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS email           TEXT;

CREATE INDEX IF NOT EXISTS idx_leads_assigned ON leads(assigned_to) WHERE is_active = true;
CREATE INDEX IF NOT EXISTS idx_leads_email    ON leads(email) WHERE email IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
CREATE INDEX IF NOT EXISTS idx_leads_phone ON leads(phone_clean);

-- ⚠️ فريد، مش عادي. الكود بيفحص قبل الإضافة، بس فحص بايثون بيعدّي
-- لما اتنين يضيفوا نفس الرقم في نفس اللحظة (٤ عمال × ٨ خيوط).
-- جزئي عشان الليد المعطّل مايمنعش رجوع رقمه.
CREATE UNIQUE INDEX IF NOT EXISTS uq_leads_phone_active
    ON leads (phone_clean)
    WHERE is_active AND phone_clean IS NOT NULL AND phone_clean <> '';
CREATE INDEX IF NOT EXISTS idx_leads_locked ON leads(locked_by) WHERE locked_by IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_leads_project ON leads(project_id);
CREATE INDEX IF NOT EXISTS idx_leads_created ON leads(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_leads_archived ON leads(archived_at) WHERE archived_at IS NULL;

-- 4. Actions Log
CREATE TABLE IF NOT EXISTS actions_log (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id     UUID NOT NULL REFERENCES employees(id),
  lead_id         UUID REFERENCES leads(id) ON DELETE CASCADE,
  action          action_type NOT NULL,
  xp_earned       INT DEFAULT 0,
  coins_earned    INT DEFAULT 0,
  created_at      TIMESTAMPTZ DEFAULT now()
);
ALTER TABLE actions_log ADD COLUMN IF NOT EXISTS details JSONB DEFAULT '{}'::jsonb;
ALTER TABLE actions_log ADD COLUMN IF NOT EXISTS ref_type TEXT;
ALTER TABLE actions_log ADD COLUMN IF NOT EXISTS ref_id   UUID;

CREATE INDEX IF NOT EXISTS idx_actions_employee ON actions_log(employee_id);
CREATE INDEX IF NOT EXISTS idx_actions_lead ON actions_log(lead_id);

-- 5. Leaderboard
CREATE TABLE IF NOT EXISTS leaderboard (
  employee_id     UUID REFERENCES employees(id),
  rank            INT,
  total_xp        BIGINT DEFAULT 0,
  deals_closed    INT DEFAULT 0,
  updated_at      TIMESTAMPTZ DEFAULT now()
);
ALTER TABLE leaderboard ADD COLUMN IF NOT EXISTS period         TEXT DEFAULT 'all_time';
ALTER TABLE leaderboard ADD COLUMN IF NOT EXISTS period_start   DATE;
ALTER TABLE leaderboard ADD COLUMN IF NOT EXISTS messages_sent  INT DEFAULT 0;
ALTER TABLE leaderboard ADD COLUMN IF NOT EXISTS calls_made     INT DEFAULT 0;
ALTER TABLE leaderboard ADD COLUMN IF NOT EXISTS coins_earned   INT DEFAULT 0;

-- [Removed: service_all policy block — not needed for local DB]

CREATE UNIQUE INDEX IF NOT EXISTS idx_leaderboard_unique ON leaderboard(employee_id, period);
CREATE INDEX IF NOT EXISTS idx_leaderboard_period_rank ON leaderboard(period, rank);

-- 6. Quests
CREATE TABLE IF NOT EXISTS quests (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id     UUID NOT NULL REFERENCES employees(id),
  lead_id         UUID REFERENCES leads(id) ON DELETE SET NULL,
  title           TEXT NOT NULL,
  description     TEXT,
  status          TEXT DEFAULT 'pending',
  xp_reward       INT DEFAULT 0,
  coin_reward     INT DEFAULT 0,
  due_at          TIMESTAMPTZ,
  created_at      TIMESTAMPTZ DEFAULT now()
);
ALTER TABLE quests ADD COLUMN IF NOT EXISTS quest_type       TEXT DEFAULT 'single';
ALTER TABLE quests ADD COLUMN IF NOT EXISTS priority         INT DEFAULT 1;
ALTER TABLE quests ADD COLUMN IF NOT EXISTS target_count     INT DEFAULT 1;
ALTER TABLE quests ADD COLUMN IF NOT EXISTS progress         INT DEFAULT 0;
ALTER TABLE quests ADD COLUMN IF NOT EXISTS bonus_multiplier NUMERIC(4,2) DEFAULT 1.0;
ALTER TABLE quests ADD COLUMN IF NOT EXISTS completed_at     TIMESTAMPTZ;
ALTER TABLE quests ADD COLUMN IF NOT EXISTS action_required  action_type;

CREATE INDEX IF NOT EXISTS idx_quests_employee ON quests(employee_id);

-- =====================================================================
-- ADDITIONAL TABLES
-- =====================================================================

-- Teams
CREATE TABLE IF NOT EXISTS teams (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT UNIQUE NOT NULL,
    slug        TEXT UNIQUE NOT NULL,
    manager_id  UUID REFERENCES employees(id),
    total_xp    BIGINT DEFAULT 0,
    total_deals INT DEFAULT 0,
    color       TEXT DEFAULT '#6366F1',
    is_active   BOOLEAN DEFAULT true,
    created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS team_members (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id     UUID REFERENCES teams(id) ON DELETE CASCADE,
    employee_id UUID REFERENCES employees(id) ON DELETE CASCADE,
    joined_at   TIMESTAMPTZ DEFAULT now(),
    UNIQUE(team_id, employee_id)
);

-- Lead Notes
CREATE TABLE IF NOT EXISTS lead_notes (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id     UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    employee_id UUID NOT NULL REFERENCES employees(id),
    note_text   TEXT NOT NULL,
    is_pinned   BOOLEAN DEFAULT false,
    created_at  TIMESTAMPTZ DEFAULT now(),
    updated_at  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_notes_lead ON lead_notes(lead_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notes_employee ON lead_notes(employee_id);

-- Lead Status History
CREATE TABLE IF NOT EXISTS lead_status_history (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id     UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    employee_id UUID REFERENCES employees(id),
    old_status  lead_status,
    new_status  lead_status NOT NULL,
    reason      TEXT,
    changed_at  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_status_history_lead ON lead_status_history(lead_id);

-- WhatsApp Messages
CREATE TABLE IF NOT EXISTS whatsapp_messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id         UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    employee_id     UUID REFERENCES employees(id),
    direction       TEXT NOT NULL CHECK (direction IN ('inbound', 'outbound')),
    message_text    TEXT,
    message_type    TEXT DEFAULT 'text',
    template_name   TEXT,
    wa_status       TEXT DEFAULT 'sent',
    wa_message_id   TEXT,
    media_url       TEXT,
    created_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_wa_lead ON whatsapp_messages(lead_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_wa_employee ON whatsapp_messages(employee_id);

-- Message Templates
CREATE TABLE IF NOT EXISTS message_templates (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    category        TEXT,
    language        TEXT DEFAULT 'ar',
    template_text   TEXT NOT NULL,
    variables       JSONB DEFAULT '[]'::jsonb,
    times_used      INT DEFAULT 0,
    is_active       BOOLEAN DEFAULT true,
    created_by      UUID REFERENCES employees(id),
    created_at      TIMESTAMPTZ DEFAULT now()
);

-- Store Items & Purchases
CREATE TABLE IF NOT EXISTS store_items (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    description     TEXT,
    item_type       TEXT NOT NULL,
    coin_price      INT NOT NULL CHECK (coin_price >= 0),
    level_required  INT DEFAULT 1,
    stock           INT DEFAULT -1,
    icon            TEXT,
    effect          JSONB DEFAULT '{}'::jsonb,
    is_available    BOOLEAN DEFAULT true,
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS employee_purchases (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id     UUID NOT NULL REFERENCES employees(id),
    item_id         UUID NOT NULL REFERENCES store_items(id),
    coins_spent     INT NOT NULL,
    is_active       BOOLEAN DEFAULT true,
    activated_at    TIMESTAMPTZ,
    expires_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_purchases_employee ON employee_purchases(employee_id, is_active);

-- Competitions
CREATE TABLE IF NOT EXISTS competitions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title           TEXT NOT NULL,
    description     TEXT,
    competition_type TEXT DEFAULT 'team_vs_team',
    metric          TEXT DEFAULT 'total_xp',
    starts_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    ends_at         TIMESTAMPTZ NOT NULL DEFAULT now() + interval '7 days',
    prize_xp        INT DEFAULT 0,
    prize_coins     INT DEFAULT 0,
    status          TEXT DEFAULT 'active',
    winner_team_id  UUID REFERENCES teams(id),
    winner_emp_id   UUID REFERENCES employees(id),
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS competition_participants (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    competition_id  UUID NOT NULL REFERENCES competitions(id) ON DELETE CASCADE,
    team_id         UUID REFERENCES teams(id),
    employee_id     UUID REFERENCES employees(id),
    score           BIGINT DEFAULT 0,
    rank            INT,
    joined_at       TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_comp_part ON competition_participants(competition_id, score DESC);

-- Activity Feed
CREATE TABLE IF NOT EXISTS activity_feed (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id UUID REFERENCES employees(id),
    event_type  TEXT NOT NULL,
    title       TEXT NOT NULL,
    message     TEXT,
    icon        TEXT,
    is_public   BOOLEAN DEFAULT true,
    metadata    JSONB DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_feed_created ON activity_feed(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_feed_employee ON activity_feed(employee_id);

-- Rate Limit Log
CREATE TABLE IF NOT EXISTS rate_limit_log (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id UUID REFERENCES employees(id),
    endpoint    TEXT NOT NULL,
    ip_address  TEXT,
    created_at  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_rl_employee_time ON rate_limit_log(employee_id, endpoint, created_at DESC);

-- Admin Audit Log
CREATE TABLE IF NOT EXISTS admin_audit_log (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    admin_id     UUID REFERENCES employees(id),
    action       TEXT NOT NULL,
    target_type  TEXT,
    target_id    UUID,
    ip_address   TEXT,
    user_agent   TEXT,
    details      JSONB DEFAULT '{}'::jsonb,
    created_at   TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_audit_admin  ON admin_audit_log(admin_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_action ON admin_audit_log(action, created_at DESC);

-- Push Notification Subscriptions (Web Push / VAPID / Mobile FCM)
CREATE TABLE IF NOT EXISTS push_subscriptions (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id   UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    subscription  JSONB, -- Nullable for native tokens
    platform      TEXT DEFAULT 'web',
    device_token  TEXT,
    created_at    TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_push_sub_emp ON push_subscriptions(employee_id);

-- Migration for existing push_subscriptions table
-- [Removed: service_all policy block — not needed for local DB]

-- =====================================================================
-- ORGANIZATIONS & MULTI-TENANCY (v4)
-- =====================================================================

CREATE TABLE IF NOT EXISTS organizations (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name          text NOT NULL,
  slug          text UNIQUE NOT NULL,
  plan          text DEFAULT 'free' CHECK (plan IN ('free','starter','pro','enterprise')),
  seats_limit   int  DEFAULT 5,
  leads_limit   int  DEFAULT 1000,
  is_active     boolean DEFAULT true,
  created_at    timestamptz DEFAULT now(),
  updated_at    timestamptz DEFAULT now()
);

INSERT INTO organizations (id, name, slug, plan)
VALUES ('00000000-0000-0000-0000-000000000001', 'Default', 'default', 'enterprise')
ON CONFLICT (slug) DO NOTHING;

-- Add org_id to tenant-scoped tables
DO $$
DECLARE t text;
BEGIN
  FOR t IN SELECT unnest(ARRAY[
    'employees','leads','projects','actions_log','whatsapp_messages',
    'lead_notes','lead_status_history','quests','store_items',
    'activity_feed','leaderboard'
  ]) LOOP
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = t) THEN
      EXECUTE format(
        'ALTER TABLE %I ADD COLUMN IF NOT EXISTS organization_id uuid
           REFERENCES organizations(id) ON DELETE CASCADE
           DEFAULT ''00000000-0000-0000-0000-000000000001''', t);
      EXECUTE format('CREATE INDEX IF NOT EXISTS idx_%s_org ON %I(organization_id)', t, t);
    END IF;
  END LOOP;
END $$;

-- Permissions
CREATE TABLE IF NOT EXISTS permissions (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code        text UNIQUE NOT NULL,
  description text
);

CREATE TABLE IF NOT EXISTS role_permissions (
  role         text NOT NULL,
  permission   text NOT NULL REFERENCES permissions(code) ON DELETE CASCADE,
  PRIMARY KEY (role, permission)
);

INSERT INTO permissions (code, description) VALUES
  ('leads.view',        'View leads'),
  ('leads.edit',        'Edit lead details'),
  ('leads.assign',      'Assign/reassign leads'),
  ('leads.archive',     'Archive old leads'),
  ('leads.delete',      'Hard delete a lead'),
  ('actions.log',       'Log actions (call, whatsapp, meeting)'),
  ('deals.close',       'Close a deal'),
  ('store.buy',         'Purchase from store'),
  ('store.manage',      'Add/edit store items'),
  ('quests.manage',     'Create/assign quests'),
  ('team.view',         'View team members'),
  ('team.manage',       'Add/remove team members'),
  ('billing.view',      'View subscription & invoices'),
  ('billing.manage',    'Change subscription plan'),
  ('audit.view',        'View admin audit log'),
  ('gdpr.delete',       'GDPR right-to-delete')
ON CONFLICT (code) DO NOTHING;

INSERT INTO role_permissions (role, permission) VALUES
  -- الاسم لازم يطابق VALID_ROLES في core.py. كان 'agent' والنظام
  -- بيستخدم 'sales_agent'، فكل مندوب كان بصفر صلاحيات (اتصلح في
  -- migrations/fix_sales_agent_permissions.sql).
  ('sales_agent', 'leads.view'), ('sales_agent', 'leads.edit'),
  ('sales_agent', 'actions.log'), ('sales_agent', 'deals.close'),
  ('sales_agent', 'store.buy'),   ('sales_agent', 'team.view'),
  ('manager', 'leads.view'),   ('manager', 'leads.edit'),
  ('manager', 'leads.assign'), ('manager', 'leads.archive'),
  ('manager', 'actions.log'),  ('manager', 'deals.close'),
  ('manager', 'store.buy'),    ('manager', 'team.view'),
  ('manager', 'team.manage'),  ('manager', 'quests.manage'),
  ('manager', 'audit.view'),
  ('admin', 'leads.view'),     ('admin', 'leads.edit'),
  ('admin', 'leads.assign'),   ('admin', 'leads.archive'),
  ('admin', 'leads.delete'),   ('admin', 'actions.log'),
  ('admin', 'deals.close'),    ('admin', 'store.buy'),
  ('admin', 'store.manage'),   ('admin', 'quests.manage'),
  ('admin', 'team.view'),      ('admin', 'team.manage'),
  ('admin', 'billing.view'),   ('admin', 'billing.manage'),
  ('admin', 'audit.view'),     ('admin', 'gdpr.delete')
ON CONFLICT DO NOTHING;

-- Billing
CREATE TABLE IF NOT EXISTS subscriptions (
  id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id        uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  stripe_customer_id     text,
  stripe_subscription_id text UNIQUE,
  plan                   text NOT NULL DEFAULT 'free',
  status                 text NOT NULL DEFAULT 'active'
                           CHECK (status IN ('trialing','active','past_due','canceled','incomplete')),
  current_period_end     timestamptz,
  cancel_at_period_end   boolean DEFAULT false,
  created_at             timestamptz DEFAULT now(),
  updated_at             timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_subs_org ON subscriptions(organization_id);

CREATE TABLE IF NOT EXISTS stripe_events (
  id           text PRIMARY KEY,
  type         text NOT NULL,
  payload      jsonb NOT NULL,
  received_at  timestamptz DEFAULT now(),
  processed_at timestamptz
);

-- MFA Audit
CREATE TABLE IF NOT EXISTS mfa_audit (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       uuid NOT NULL,
  event         text NOT NULL,
  factor_type   text,
  ip            inet,
  user_agent    text,
  created_at    timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_mfa_audit_user ON mfa_audit(user_id, created_at DESC);

-- =====================================================================
-- REAL ESTATE TABLES (v6)
-- =====================================================================

-- Owners
CREATE TABLE IF NOT EXISTS owners (
  id            uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at    timestamptz DEFAULT now(),
  updated_at    timestamptz DEFAULT now(),
  name          text NOT NULL,
  phone         text,
  email         text,
  type          text DEFAULT 'individual' CHECK (type IN ('individual', 'company')),
  nationality   text,
  passport_id   text,
  company_name  text,
  notes         text,
  agent_id      uuid REFERENCES employees(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_owners_phone ON owners(phone);

-- Listings
CREATE TABLE IF NOT EXISTS listings (
  id              uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at      timestamptz DEFAULT now(),
  updated_at      timestamptz DEFAULT now(),
  title           text NOT NULL,
  description     text,
  property_type   text DEFAULT 'apartment',
  listing_type    text DEFAULT 'sale' CHECK (listing_type IN ('sale', 'rent')),
  price           numeric(15,2),
  currency        text DEFAULT 'AED',
  area_sqft       numeric(10,2),
  bedrooms        int,
  bathrooms       int,
  location        text,
  city            text DEFAULT 'Dubai',
  district        text,
  building_name   text,
  lat             numeric(10,7),
  lng             numeric(10,7),
  status          text DEFAULT 'available' CHECK (status IN ('available','reserved','sold','rented','off_market')),
  owner_id        uuid REFERENCES owners(id) ON DELETE SET NULL,
  agent_id        uuid REFERENCES employees(id) ON DELETE SET NULL,
  project_id      uuid REFERENCES projects(id) ON DELETE SET NULL,
  images          jsonb DEFAULT '[]',
  features        jsonb DEFAULT '{}',
  permit_number   text,
  reference_number text,
  floor_number    int,
  parking_spots   int DEFAULT 0,
  furnished       text DEFAULT 'unfurnished',
  view_type       text
);
CREATE INDEX IF NOT EXISTS idx_listings_status ON listings(status);
CREATE INDEX IF NOT EXISTS idx_listings_type ON listings(listing_type);
CREATE INDEX IF NOT EXISTS idx_listings_owner ON listings(owner_id);
CREATE INDEX IF NOT EXISTS idx_listings_agent ON listings(agent_id);

-- Off-Plan Projects
CREATE TABLE IF NOT EXISTS offplan_projects (
  id            uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at    timestamptz DEFAULT now(),
  updated_at    timestamptz DEFAULT now(),
  name          text NOT NULL,
  developer     text,
  location      text,
  city          text DEFAULT 'Dubai',
  handover_date date,
  total_units   int DEFAULT 0,
  sold_units    int DEFAULT 0,
  price_from    numeric(15,2),
  price_to      numeric(15,2),
  status        text DEFAULT 'upcoming' CHECK (status IN ('upcoming','active','sold_out','handed_over')),
  description   text,
  images        jsonb DEFAULT '[]',
  brochure_url  text,
  payment_plan  jsonb DEFAULT '{}',
  amenities     jsonb DEFAULT '[]'
);

-- Transactions
CREATE TABLE IF NOT EXISTS transactions (
  id                uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at        timestamptz DEFAULT now(),
  updated_at        timestamptz DEFAULT now(),
  listing_id        uuid REFERENCES listings(id) ON DELETE SET NULL,
  lead_id           uuid REFERENCES leads(id) ON DELETE SET NULL,
  owner_id          uuid REFERENCES owners(id) ON DELETE SET NULL,
  agent_id          uuid REFERENCES employees(id) ON DELETE SET NULL,
  type              text DEFAULT 'sale' CHECK (type IN ('sale', 'rent')),
  amount            numeric(15,2) NOT NULL DEFAULT 0,
  currency          text DEFAULT 'AED',
  commission_rate   numeric(5,2) DEFAULT 2.00,
  commission_amount numeric(15,2) DEFAULT 0,
  status            text DEFAULT 'pending' CHECK (status IN ('pending','approved','completed','cancelled')),
  contract_date     date,
  completion_date   date,
  approved_by       uuid REFERENCES employees(id) ON DELETE SET NULL,
  approved_at       timestamptz,
  notes             text
);
CREATE INDEX IF NOT EXISTS idx_transactions_status ON transactions(status);
CREATE INDEX IF NOT EXISTS idx_transactions_agent ON transactions(agent_id);
CREATE INDEX IF NOT EXISTS idx_transactions_listing ON transactions(listing_id);

-- ═══════════════════════════════════════════════════════════════
-- v8: Transactions extended details (property + person + broker)
-- ═══════════════════════════════════════════════════════════════

-- Property details (extra fields on transactions for the specific property in this deal)
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN property_type TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN property_title TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN property_address TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN property_size NUMERIC(10,2); EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN property_bedrooms INT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN property_bathrooms INT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN property_furnished BOOLEAN; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN property_emirate TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- Collection / payment tracking (نظام التحصيل)
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN payment_status text DEFAULT 'due'; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN due_date date; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN collected_amount numeric(15,2) DEFAULT 0; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN collected_date date; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN payment_method text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- Expenses (المصروفات) — لحساب صافي الربح
CREATE TABLE IF NOT EXISTS expenses (
  id            uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at    timestamptz DEFAULT now(),
  label         text,
  category      text NOT NULL DEFAULT 'other',
  amount        numeric(15,2) NOT NULL DEFAULT 0,
  currency      text DEFAULT 'AED',
  expense_date  date DEFAULT CURRENT_DATE,
  payment_method text,
  status        text DEFAULT 'paid',
  note          text,
  created_by    uuid REFERENCES employees(id) ON DELETE SET NULL
);
DO $$ BEGIN ALTER TABLE expenses ADD COLUMN label text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE expenses ADD COLUMN payment_method text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE expenses ADD COLUMN status text DEFAULT 'paid'; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
-- ⚠️ الرابط اللي بيخلّي مصروف رواتب يبقى معروف مين صاحبه. من غيره
-- الموظف مالوش طريقة يعرف "راتبي اتحصّل ولا لأ" — المصروف مسجّل
-- بس مربوط بمين كتبه (created_by)، مش بمين مستحقه.
DO $$ BEGIN ALTER TABLE expenses ADD COLUMN employee_id uuid REFERENCES employees(id) ON DELETE SET NULL; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
CREATE INDEX IF NOT EXISTS idx_expenses_employee ON expenses(employee_id) WHERE employee_id IS NOT NULL;

-- Revenues (الإيرادات) — دفتر الإيرادات
CREATE TABLE IF NOT EXISTS revenues (
  id            uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at    timestamptz DEFAULT now(),
  label         text,
  category      text NOT NULL DEFAULT 'other',
  amount        numeric(15,2) NOT NULL DEFAULT 0,
  currency      text DEFAULT 'AED',
  entry_date    date DEFAULT CURRENT_DATE,
  payment_method text,
  status        text DEFAULT 'paid',
  note          text,
  lead_id       uuid REFERENCES leads(id) ON DELETE SET NULL,
  transaction_id uuid REFERENCES transactions(id) ON DELETE SET NULL,
  created_by    uuid REFERENCES employees(id) ON DELETE SET NULL
);
-- ⚠️ صفقة واحدة = قيد إيراد واحد. من غير القيد ده، أي استدعاء
-- تاني لـ_sync_revenue_from_transaction (approve بعد تعديل، أو
-- collect جزئي بعد collect كامل) هيولّد قيد جديد بدل ما يحدّث
-- الموجود، والإيرادات تتضاعف.
-- ⚠️ فهرس عادي مش جزئي — PostgREST بيولّد `ON CONFLICT(transaction_id)`
-- من غير شرط WHERE، وبوستجريس مايقدرش يطابقه بفهرس جزئي (خطأ 42P10).
-- فهرس UNIQUE عادي شغّال مع NULL عادي (NULL ≠ NULL في يونيك بوستجريس)
-- فالقيود اليدوية (transaction_id فاضي) تفضل حرة تتكرر زي ما هي.
CREATE UNIQUE INDEX IF NOT EXISTS idx_revenues_transaction_unique
  ON revenues(transaction_id);

-- شات مباشر بين كل الموظفين — بلا أرشيف. رسالة عمرها ٢٤ ساعة بالظبط
-- (`chat_messages/purge` cron)، مفيش نسخة احتياطية ولا سجل دائم بقرار
-- صريح من حسين.
CREATE TABLE IF NOT EXISTS chat_messages (
  id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  sender_id uuid NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
  receiver_id uuid NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
  content text,
  voice_url text,
  voice_duration_sec int,
  created_at timestamptz DEFAULT now(),
  read_at timestamptz
);
DO $$ BEGIN ALTER TABLE chat_messages ADD COLUMN read_at timestamptz; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
-- ✓ اتبعتت · ✓✓ رمادي وصلت لجهازه · ✓✓ أزرق فتحها — زي واتساب.
-- الوصول بيتعلّم لما المستلم ينبض على قايمة المحادثات (يعني التطبيق
-- مفتوح عنده)، والقراءة لما يفتح المحادثة نفسها.
DO $$ BEGIN ALTER TABLE chat_messages ADD COLUMN delivered_at timestamptz; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
CREATE INDEX IF NOT EXISTS idx_chat_undelivered ON chat_messages (receiver_id) WHERE delivered_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_chat_pair ON chat_messages (least(sender_id, receiver_id), greatest(sender_id, receiver_id), created_at);
CREATE INDEX IF NOT EXISTS idx_chat_receiver ON chat_messages (receiver_id, created_at);
CREATE INDEX IF NOT EXISTS idx_chat_created ON chat_messages (created_at);

-- مرفقات (صور/ملفات) — نفس فكرة voice_url، بس عامة لأي نوع ملف.
-- الصور بتتعرض inline، الباقي بيبان كشريحة اسم+حجم قابلة للتحميل.
DO $$ BEGIN ALTER TABLE chat_messages ADD COLUMN file_url text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE chat_messages ADD COLUMN file_name text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE chat_messages ADD COLUMN file_type text; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE chat_messages ADD COLUMN file_size int; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- الرد على رسالة بعينها (reply/quote). SET NULL لو الأصلية اتمسحت —
-- الرد بيفضل موجود، بس بيبان "رسالة محذوفة" بدل ما يختفي هو كمان.
DO $$ BEGIN ALTER TABLE chat_messages ADD COLUMN reply_to_id uuid REFERENCES chat_messages(id) ON DELETE SET NULL; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- ⚠️ جدول منفصل مش عمود — «بيكتب دلوقتي» حالة لحظية عمرها ثواني،
-- مالهاش لازمة تتلوّث بيها chat_messages (الجدول ده مالوش استعلامات
-- تاريخية أصلاً، صف واحد بيتحدّث فوق نفسه لكل زوج مرسل/مستقبل).
-- عمر الصف بيتحسب وقت القراءة (updated_at أحدث من ٦ ثواني) —
-- مفيش كرون تنظيف لازم، الصفوف القديمة بتتجاهل مش بتتمسح.
CREATE TABLE IF NOT EXISTS chat_typing (
  sender_id uuid NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
  receiver_id uuid NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (sender_id, receiver_id)
);

-- Person/Party details (who is the other party — owner/buyer/tenant)
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN party_role TEXT CHECK (party_role IN ('owner', 'buyer', 'tenant', 'seller', 'landlord')); EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN party_name TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN party_phone TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN party_email TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN party_id_number TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN party_nationality TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- Broker / counter-party company details
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN broker_company TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN broker_agent_name TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN broker_phone TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN broker_email TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN broker_license TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE transactions ADD COLUMN broker_commission_split NUMERIC(5,2); EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- Workflows
CREATE TABLE IF NOT EXISTS workflows (
  id            uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at    timestamptz DEFAULT now(),
  updated_at    timestamptz DEFAULT now(),
  type          text DEFAULT 'general',
  entity_id     uuid,
  entity_type   text,
  requested_by  uuid REFERENCES employees(id) ON DELETE SET NULL,
  approved_by   uuid REFERENCES employees(id) ON DELETE SET NULL,
  status        text DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
  notes         text,
  response_notes text,
  responded_at  timestamptz
);
CREATE INDEX IF NOT EXISTS idx_workflows_status ON workflows(status);

-- Lead Rotation Rules
CREATE TABLE IF NOT EXISTS lead_rotation_rules (
  id            uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at    timestamptz DEFAULT now(),
  name          text NOT NULL,
  active        boolean DEFAULT true,
  source_filter jsonb DEFAULT '{}',
  agents        jsonb DEFAULT '[]',
  method        text DEFAULT 'round_robin' CHECK (method IN ('round_robin','weighted','random')),
  current_index int DEFAULT 0
);

-- Custom Fields
CREATE TABLE IF NOT EXISTS custom_fields (
  id            uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at    timestamptz DEFAULT now(),
  entity_type   text NOT NULL CHECK (entity_type IN ('lead','listing','owner','transaction')),
  field_name    text NOT NULL,
  field_label   text NOT NULL,
  field_type    text DEFAULT 'text' CHECK (field_type IN ('text','number','date','select','checkbox','textarea')),
  options       jsonb DEFAULT '[]',
  required      boolean DEFAULT false,
  active        boolean DEFAULT true,
  sort_order    int DEFAULT 0,
  UNIQUE(entity_type, field_name)
);

CREATE TABLE IF NOT EXISTS custom_field_values (
  id        uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  field_id  uuid REFERENCES custom_fields(id) ON DELETE CASCADE,
  entity_id uuid NOT NULL,
  value     text,
  UNIQUE(field_id, entity_id)
);
CREATE INDEX IF NOT EXISTS idx_cfv_entity ON custom_field_values(entity_id);
CREATE INDEX IF NOT EXISTS idx_cfv_field ON custom_field_values(field_id);

-- KPI Targets
CREATE TABLE IF NOT EXISTS kpi_targets (
  id            uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at    timestamptz DEFAULT now(),
  agent_id      uuid REFERENCES employees(id) ON DELETE CASCADE,
  metric        text NOT NULL,
  target_value  numeric(12,2) DEFAULT 0,
  current_value numeric(12,2) DEFAULT 0,
  period        text DEFAULT 'monthly' CHECK (period IN ('daily','weekly','monthly','quarterly')),
  start_date    date DEFAULT CURRENT_DATE,
  end_date      date
);

-- =====================================================================
-- GAME TABLES (v7 — Antigravity)
-- =====================================================================

-- Positions (multiplayer)
CREATE TABLE IF NOT EXISTS positions (
  user_id    UUID PRIMARY KEY REFERENCES employees(id) ON DELETE CASCADE,
  x          INT NOT NULL DEFAULT 640,
  y          INT NOT NULL DEFAULT 860,
  direction  TEXT DEFAULT 'down',
  scene      TEXT DEFAULT 'office',
  updated_at TIMESTAMPTZ DEFAULT now()
);

-- Badges
CREATE TABLE IF NOT EXISTS badges (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name        TEXT UNIQUE NOT NULL,
  description TEXT NOT NULL,
  icon        TEXT NOT NULL,
  criteria    JSONB NOT NULL DEFAULT '{}',
  rarity      TEXT DEFAULT 'common',
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS user_badges (
  user_id   UUID REFERENCES employees(id) ON DELETE CASCADE,
  badge_id  UUID REFERENCES badges(id) ON DELETE CASCADE,
  earned_at TIMESTAMPTZ DEFAULT now(),
  PRIMARY KEY (user_id, badge_id)
);

-- Hot Lead Events (random golden leads that spawn on desks)
CREATE TABLE IF NOT EXISTS hot_lead_events (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  desk_index  INT NOT NULL,
  xp_reward   INT NOT NULL DEFAULT 100,
  spawned_by  UUID REFERENCES employees(id),
  claimed_by  UUID REFERENCES employees(id),
  claimed_at  TIMESTAMPTZ,
  expires_at  TIMESTAMPTZ NOT NULL,
  created_at  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_hot_lead_events_active ON hot_lead_events (expires_at) WHERE claimed_by IS NULL;

-- High Fives (social interactions between players)
CREATE TABLE IF NOT EXISTS high_fives (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  from_user   UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
  to_user     UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
  created_at  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_high_fives_pair ON high_fives (from_user, to_user, created_at);

-- Power Hours (manager-triggered XP boost events)
CREATE TABLE IF NOT EXISTS power_hours (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  type        TEXT NOT NULL CHECK (type IN ('happy_hour', 'lightning_round', 'sniper_mode')),
  multiplier  NUMERIC DEFAULT 2,
  duration    INT NOT NULL DEFAULT 60,
  started_by  UUID REFERENCES employees(id),
  started_at  TIMESTAMPTZ DEFAULT now(),
  ends_at     TIMESTAMPTZ NOT NULL,
  is_active   BOOLEAN DEFAULT true,
  created_at  TIMESTAMPTZ DEFAULT now()
);

-- Daily Highlights (end-of-day cinematic records)
CREATE TABLE IF NOT EXISTS daily_highlights (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  highlight_date  DATE NOT NULL DEFAULT CURRENT_DATE,
  best_dealer     JSONB DEFAULT '{}',
  most_calls      JSONB DEFAULT '{}',
  most_improved   JSONB DEFAULT '{}',
  daily_mvp       JSONB DEFAULT '{}',
  team_stats      JSONB DEFAULT '{}',
  generated_by    UUID REFERENCES employees(id),
  created_at      TIMESTAMPTZ DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_daily_highlights_date ON daily_highlights (highlight_date);

-- =====================================================================
-- FUNCTIONS / RPCs
-- =====================================================================

-- XP & Coins (the only path that mutates XP/coins/level)
DROP FUNCTION IF EXISTS award_xp_and_coins(UUID, INT, INT, action_type, UUID);
DROP FUNCTION IF EXISTS award_xp_and_coins(UUID, INT, INT, TEXT, TEXT, UUID);

CREATE OR REPLACE FUNCTION award_xp_and_coins(
    p_employee_id UUID,
    p_xp          INT,
    p_coins       INT,
    p_reason      TEXT DEFAULT NULL,
    p_ref_type    TEXT DEFAULT NULL,
    p_ref_id      UUID DEFAULT NULL
) RETURNS JSONB AS $$
DECLARE
    v_rec         RECORD;
    v_new_xp      BIGINT;
    v_new_level   INT;
    v_leveled_up  BOOLEAN := false;
    v_new_title   TEXT;
BEGIN
    SELECT level, total_xp, title INTO v_rec
    FROM employees WHERE id = p_employee_id FOR UPDATE;

    IF NOT FOUND THEN
        RETURN jsonb_build_object('error', 'employee_not_found');
    END IF;

    UPDATE employees SET
        total_xp       = total_xp + p_xp,
        current_xp     = current_xp + p_xp,
        syb_coins      = syb_coins + p_coins,
        last_action_at = now(),
        updated_at     = now()
    WHERE id = p_employee_id
    RETURNING total_xp INTO v_new_xp;

    IF v_new_xp < 15000 THEN
        v_new_level := (v_new_xp / 1000) + 1;
    ELSE
        v_new_level := 15 + FLOOR(SQRT((v_new_xp - 15000) / 1500.0))::INT;
    END IF;

    IF v_new_level > v_rec.level THEN
        v_leveled_up := true;
        v_new_title := CASE
            WHEN v_new_level < 5  THEN 'Junior Scraper'
            WHEN v_new_level < 10 THEN 'Lead Hunter'
            WHEN v_new_level < 15 THEN 'Elite Hunter'
            WHEN v_new_level < 25 THEN 'Sales Boss'
            ELSE 'Legend'
        END;

        UPDATE employees SET level = v_new_level, title = v_new_title
        WHERE id = p_employee_id;

        INSERT INTO activity_feed (employee_id, event_type, title, message, icon, metadata)
        VALUES (p_employee_id, 'level_up', 'Level ' || v_new_level || ' reached!',
                'صعد لمستوى جديد: ' || v_new_title, '🎉',
                jsonb_build_object('new_level', v_new_level, 'new_title', v_new_title));
    END IF;

    BEGIN
        PERFORM add_season_xp(p_employee_id, p_xp::BIGINT, p_coins);
    EXCEPTION WHEN undefined_function THEN NULL;
    END;

    RETURN jsonb_build_object(
        'success', true, 'xp_added', p_xp, 'coins_added', p_coins,
        'total_xp', v_new_xp, 'new_level', v_new_level,
        'leveled_up', v_leveled_up, 'new_title', COALESCE(v_new_title, v_rec.title)
    );
END;
$$ LANGUAGE plpgsql;

-- Atomic counter increment
CREATE OR REPLACE FUNCTION increment_employee_counter(
  p_employee_id uuid, p_counter text, p_delta int DEFAULT 1
) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  IF p_counter = 'total_messages' THEN
    UPDATE employees SET total_messages = COALESCE(total_messages,0) + p_delta WHERE id = p_employee_id;
  ELSIF p_counter = 'total_deals' THEN
    UPDATE employees SET total_deals = COALESCE(total_deals,0) + p_delta WHERE id = p_employee_id;
  ELSIF p_counter = 'total_calls' THEN
    UPDATE employees SET total_calls = COALESCE(total_calls,0) + p_delta WHERE id = p_employee_id;
  ELSE
    RAISE EXCEPTION 'unknown counter: %', p_counter;
  END IF;
END $$;

-- Lead locking
CREATE OR REPLACE FUNCTION acquire_lead_lock(
    p_lead_id UUID, p_employee_id UUID, p_duration_minutes INT DEFAULT 15
) RETURNS JSONB AS $$
DECLARE v_lead RECORD;
BEGIN
    SELECT id, assigned_to, locked_by, lock_expires INTO v_lead FROM leads WHERE id = p_lead_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'lead_not_found'); END IF;
    IF v_lead.assigned_to IS DISTINCT FROM p_employee_id THEN
        RETURN jsonb_build_object('error', 'not_assigned_to_you');
    END IF;
    IF v_lead.locked_by IS NOT NULL AND v_lead.locked_by <> p_employee_id AND v_lead.lock_expires > now() THEN
        RETURN jsonb_build_object('error', 'already_locked', 'locked_by', v_lead.locked_by, 'expires_at', v_lead.lock_expires);
    END IF;
    UPDATE leads SET locked_by = p_employee_id, locked_at = now(),
        lock_expires = now() + (p_duration_minutes || ' minutes')::interval WHERE id = p_lead_id;
    RETURN jsonb_build_object('success', true, 'lead_id', p_lead_id,
        'expires_at', now() + (p_duration_minutes || ' minutes')::interval);
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION release_lead_lock(p_lead_id UUID, p_employee_id UUID)
RETURNS JSONB AS $$
BEGIN
    UPDATE leads SET locked_by = NULL, locked_at = NULL, lock_expires = NULL
    WHERE id = p_lead_id AND locked_by = p_employee_id;
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'not_lock_holder'); END IF;
    RETURN jsonb_build_object('success', true);
END;
$$ LANGUAGE plpgsql;

-- ترقيات الـ ENUM للقيم الجديدة (آمنة على الداتابيز الموجودة)
DO $$ BEGIN ALTER TYPE lead_status ADD VALUE IF NOT EXISTS 'rejected'; EXCEPTION WHEN others THEN NULL; END $$;
DO $$ BEGIN ALTER TYPE action_type ADD VALUE IF NOT EXISTS 'lead_updated'; EXCEPTION WHEN others THEN NULL; END $$;

-- Lead status transition validator
CREATE OR REPLACE FUNCTION change_lead_status(
    p_lead_id UUID, p_employee_id UUID, p_new_status lead_status, p_reason TEXT DEFAULT NULL
) RETURNS JSONB AS $$
DECLARE v_old lead_status; v_valid BOOLEAN := false;
BEGIN
    SELECT status INTO v_old FROM leads WHERE id = p_lead_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'lead_not_found'); END IF;
    -- تغيير حر: أي حالة لأي حالة مسموح، الشرط الوحيد إنها تكون مختلفة عن الحالية.
    v_valid := (v_old IS DISTINCT FROM p_new_status);
    IF NOT v_valid THEN
        RETURN jsonb_build_object('error', 'invalid_transition', 'from', v_old, 'to', p_new_status);
    END IF;
    UPDATE leads SET status = p_new_status, last_status_change = now(), updated_at = now() WHERE id = p_lead_id;
    INSERT INTO lead_status_history (lead_id, employee_id, old_status, new_status, reason)
    VALUES (p_lead_id, p_employee_id, v_old, p_new_status, p_reason);
    RETURN jsonb_build_object('success', true, 'from', v_old, 'to', p_new_status);
END;
$$ LANGUAGE plpgsql;

-- Store purchase
CREATE OR REPLACE FUNCTION purchase_store_item(p_employee_id UUID, p_item_id UUID)
RETURNS JSONB AS $$
DECLARE v_item RECORD; v_emp RECORD; v_purchase_id UUID; v_expires TIMESTAMPTZ;
BEGIN
    SELECT * INTO v_item FROM store_items WHERE id = p_item_id AND is_available = true;
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'item_unavailable'); END IF;
    SELECT level, syb_coins INTO v_emp FROM employees WHERE id = p_employee_id FOR UPDATE;
    IF v_emp.level < v_item.level_required THEN
        RETURN jsonb_build_object('error', 'level_too_low', 'required', v_item.level_required, 'your_level', v_emp.level);
    END IF;
    IF v_emp.syb_coins < v_item.coin_price THEN
        RETURN jsonb_build_object('error', 'insufficient_coins', 'need', v_item.coin_price, 'you_have', v_emp.syb_coins);
    END IF;
    IF v_item.stock = 0 THEN RETURN jsonb_build_object('error', 'out_of_stock'); END IF;
    UPDATE employees SET syb_coins = syb_coins - v_item.coin_price WHERE id = p_employee_id;
    IF v_item.stock > 0 THEN UPDATE store_items SET stock = stock - 1 WHERE id = p_item_id; END IF;
    IF (v_item.effect->>'duration_hours') IS NOT NULL THEN
        v_expires := now() + ((v_item.effect->>'duration_hours')::INT || ' hours')::interval;
    END IF;
    INSERT INTO employee_purchases (employee_id, item_id, coins_spent, activated_at, expires_at)
    VALUES (p_employee_id, p_item_id, v_item.coin_price, now(), v_expires)
    RETURNING id INTO v_purchase_id;
    INSERT INTO activity_feed (employee_id, event_type, title, message, icon, metadata)
    VALUES (p_employee_id, 'item_purchased', 'اشترى: ' || v_item.name,
            'صرف ' || v_item.coin_price || ' عملة', v_item.icon,
            jsonb_build_object('item_id', p_item_id, 'purchase_id', v_purchase_id));
    RETURN jsonb_build_object('success', true, 'purchase_id', v_purchase_id,
        'coins_spent', v_item.coin_price, 'expires_at', v_expires);
END;
$$ LANGUAGE plpgsql;

-- Lead distribution (round-robin)
CREATE OR REPLACE FUNCTION distribute_leads_to_agents(p_project_id UUID DEFAULT NULL, p_limit INT DEFAULT 1000)
RETURNS JSONB AS $$
DECLARE v_agent_ids UUID[]; v_num_agents INT; v_updated_count INT := 0;
BEGIN
    SELECT ARRAY_AGG(id) INTO v_agent_ids FROM employees WHERE role = 'sales_agent' AND is_active = true;
    v_num_agents := array_length(v_agent_ids, 1);
    IF v_num_agents IS NULL OR v_num_agents = 0 THEN
        RETURN jsonb_build_object('error', 'No active agents found');
    END IF;
    WITH leads_to_assign AS (
        SELECT id, ROW_NUMBER() OVER (ORDER BY created_at) as row_num
        FROM leads WHERE assigned_to IS NULL AND is_active = true
        AND (p_project_id IS NULL OR project_id = p_project_id) LIMIT p_limit
    )
    UPDATE leads l SET assigned_to = v_agent_ids[((sub.row_num - 1) % v_num_agents) + 1], updated_at = now()
    FROM leads_to_assign sub WHERE l.id = sub.id;
    GET DIAGNOSTICS v_updated_count = ROW_COUNT;
    RETURN jsonb_build_object('success', true, 'leads_assigned', v_updated_count, 'agents_involved', v_num_agents);
END;
$$ LANGUAGE plpgsql;

-- Lead assign (admin)
CREATE OR REPLACE FUNCTION assign_lead_to(p_lead_id UUID, p_employee_id UUID, p_admin_id UUID)
RETURNS JSONB AS $$
DECLARE v_old UUID;
BEGIN
    SELECT assigned_to INTO v_old FROM leads WHERE id = p_lead_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'lead_not_found'); END IF;
    UPDATE leads SET assigned_to = p_employee_id, locked_by = NULL, locked_at = NULL,
        lock_expires = NULL, updated_at = now() WHERE id = p_lead_id;
    INSERT INTO admin_audit_log (admin_id, action, target_type, target_id, details)
    VALUES (p_admin_id, 'lead_reassign', 'lead', p_lead_id, jsonb_build_object('from', v_old, 'to', p_employee_id));
    RETURN jsonb_build_object('success', true, 'lead_id', p_lead_id, 'from', v_old, 'to', p_employee_id);
END;
$$ LANGUAGE plpgsql;

-- Leaderboard refresh
CREATE OR REPLACE FUNCTION refresh_leaderboard(p_period TEXT DEFAULT 'weekly')
RETURNS INT AS $$
DECLARE v_start TIMESTAMPTZ; v_count INT;
BEGIN
    v_start := CASE p_period
        WHEN 'daily' THEN date_trunc('day', now())
        WHEN 'weekly' THEN date_trunc('week', now())
        WHEN 'monthly' THEN date_trunc('month', now())
        ELSE '1970-01-01'::TIMESTAMPTZ
    END;
    DELETE FROM leaderboard WHERE period = p_period;
    INSERT INTO leaderboard (employee_id, period, period_start, total_xp, deals_closed,
         messages_sent, calls_made, coins_earned, rank, updated_at)
    SELECT a.employee_id, p_period, v_start::DATE, COALESCE(SUM(a.xp_earned), 0),
        COUNT(*) FILTER (WHERE a.action = 'deal_closed'),
        COUNT(*) FILTER (WHERE a.action = 'whatsapp_sent'),
        COUNT(*) FILTER (WHERE a.action = 'call_made'),
        COALESCE(SUM(a.coins_earned), 0),
        RANK() OVER (ORDER BY COALESCE(SUM(a.xp_earned), 0) DESC), now()
    FROM actions_log a WHERE a.created_at >= v_start GROUP BY a.employee_id;
    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN v_count;
END;
$$ LANGUAGE plpgsql;

-- Daily quests generator
CREATE OR REPLACE FUNCTION generate_daily_quests() RETURNS INT AS $$
DECLARE v_agent RECORD; v_created INT := 0;
BEGIN
    FOR v_agent IN SELECT id FROM employees WHERE role = 'sales_agent' AND is_active = true LOOP
        IF EXISTS (SELECT 1 FROM quests WHERE employee_id = v_agent.id
            AND created_at >= date_trunc('day', now()) AND quest_type = 'daily') THEN CONTINUE; END IF;
        INSERT INTO quests (employee_id, title, description, quest_type, target_count, xp_reward, coin_reward, priority, action_required, due_at) VALUES
        (v_agent.id, 'The Morning Rush', 'ابعت 20 رسالة قبل الساعة 12 ظهراً', 'daily', 20, 150, 15, 3, 'whatsapp_sent', date_trunc('day', now()) + interval '12 hours'),
        (v_agent.id, 'Phone Warrior', 'اعمل 10 مكالمات النهاردة', 'daily', 10, 200, 20, 2, 'call_made', date_trunc('day', now()) + interval '23 hours'),
        (v_agent.id, 'Deal Chaser', 'اقفل صفقة واحدة على الأقل', 'daily', 1, 500, 50, 3, 'deal_closed', date_trunc('day', now()) + interval '23 hours');
        v_created := v_created + 3;
    END LOOP;
    RETURN v_created;
END;
$$ LANGUAGE plpgsql;

-- Quest auto-progress trigger
CREATE OR REPLACE FUNCTION progress_matching_quests() RETURNS TRIGGER AS $$
DECLARE v_q RECORD;
BEGIN
    FOR v_q IN SELECT * FROM quests WHERE employee_id = NEW.employee_id AND status = 'pending'
        AND action_required = NEW.action AND (due_at IS NULL OR due_at > now()) LOOP
        UPDATE quests SET progress = progress + 1,
            status = CASE WHEN progress + 1 >= target_count THEN 'completed' ELSE 'pending' END,
            completed_at = CASE WHEN progress + 1 >= target_count THEN now() ELSE completed_at END
        WHERE id = v_q.id;
    END LOOP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_progress_quests ON actions_log;
CREATE TRIGGER trg_progress_quests AFTER INSERT ON actions_log FOR EACH ROW EXECUTE FUNCTION progress_matching_quests();

-- Big deal feed trigger
CREATE OR REPLACE FUNCTION feed_on_big_deal() RETURNS TRIGGER AS $$
DECLARE v_deal_value NUMERIC; v_emp RECORD;
BEGIN
    IF NEW.action = 'deal_closed' THEN
        v_deal_value := COALESCE((NEW.details->>'deal_value')::NUMERIC, 0);
        SELECT full_name INTO v_emp FROM employees WHERE id = NEW.employee_id;
        INSERT INTO activity_feed (employee_id, event_type, title, message, icon, metadata)
        VALUES (NEW.employee_id, 'deal_closed', (v_emp.full_name || ' قفل صفقة! 🎯'),
            'قيمة الصفقة: ' || v_deal_value || ' - XP: ' || NEW.xp_earned,
            CASE WHEN v_deal_value > 500000 THEN '🚀' WHEN v_deal_value > 100000 THEN '🔥' ELSE '💰' END, NEW.details);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_feed_big_deal ON actions_log;
CREATE TRIGGER trg_feed_big_deal AFTER INSERT ON actions_log FOR EACH ROW EXECUTE FUNCTION feed_on_big_deal();

-- Team XP sync trigger
CREATE OR REPLACE FUNCTION sync_team_xp() RETURNS TRIGGER AS $$
BEGIN
    IF NEW.team_id IS NOT NULL AND NEW.total_xp IS DISTINCT FROM OLD.total_xp THEN
        UPDATE teams SET total_xp = total_xp + (NEW.total_xp - OLD.total_xp) WHERE id = NEW.team_id;
    END IF;
    IF NEW.team_id IS NOT NULL AND NEW.total_deals IS DISTINCT FROM OLD.total_deals THEN
        UPDATE teams SET total_deals = total_deals + (NEW.total_deals - OLD.total_deals) WHERE id = NEW.team_id;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_sync_team_xp ON employees;
CREATE TRIGGER trg_sync_team_xp AFTER UPDATE ON employees FOR EACH ROW EXECUTE FUNCTION sync_team_xp();

-- Rate limit check
CREATE OR REPLACE FUNCTION check_rate_limit(p_employee_id UUID, p_endpoint TEXT, p_max_per_min INT DEFAULT 60)
RETURNS BOOLEAN AS $$
DECLARE v_count INT;
BEGIN
    SELECT COUNT(*) INTO v_count FROM rate_limit_log
    WHERE employee_id = p_employee_id AND endpoint = p_endpoint AND created_at > now() - interval '1 minute';
    INSERT INTO rate_limit_log (employee_id, endpoint) VALUES (p_employee_id, p_endpoint);
    RETURN v_count < p_max_per_min;
END;
$$ LANGUAGE plpgsql;

-- Rate-limit log GC. Call from a cron or run periodically — keeps the table from growing forever.
CREATE OR REPLACE FUNCTION cleanup_rate_limit_log(p_keep_seconds INT DEFAULT 300)
RETURNS INT AS $$
DECLARE v_count INT;
BEGIN
    DELETE FROM rate_limit_log WHERE created_at < now() - (p_keep_seconds || ' seconds')::interval;
    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN v_count;
END;
$$ LANGUAGE plpgsql;

-- Competition scoring
CREATE OR REPLACE FUNCTION refresh_competition_scores(p_comp_id UUID) RETURNS JSONB AS $$
DECLARE v_comp RECORD;
BEGIN
    SELECT * INTO v_comp FROM competitions WHERE id = p_comp_id;
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'competition_not_found'); END IF;
    UPDATE competition_participants cp SET score = COALESCE((
        SELECT SUM(CASE v_comp.metric
            WHEN 'total_xp' THEN a.xp_earned
            WHEN 'deals_closed' THEN CASE WHEN a.action='deal_closed' THEN 1 ELSE 0 END
            WHEN 'messages_sent' THEN CASE WHEN a.action='whatsapp_sent' THEN 1 ELSE 0 END ELSE 0 END)
        FROM actions_log a WHERE a.employee_id = cp.employee_id
        AND a.created_at BETWEEN v_comp.starts_at AND LEAST(v_comp.ends_at, now())), 0)
    WHERE cp.competition_id = p_comp_id AND cp.employee_id IS NOT NULL;
    UPDATE competition_participants cp SET score = COALESCE((
        SELECT SUM(CASE v_comp.metric
            WHEN 'total_xp' THEN a.xp_earned
            WHEN 'deals_closed' THEN CASE WHEN a.action='deal_closed' THEN 1 ELSE 0 END
            WHEN 'messages_sent' THEN CASE WHEN a.action='whatsapp_sent' THEN 1 ELSE 0 END ELSE 0 END)
        FROM actions_log a JOIN employees e ON e.id = a.employee_id
        WHERE e.team_id = cp.team_id
        AND a.created_at BETWEEN v_comp.starts_at AND LEAST(v_comp.ends_at, now())), 0)
    WHERE cp.competition_id = p_comp_id AND cp.team_id IS NOT NULL;
    WITH ranked AS (SELECT id, RANK() OVER (ORDER BY score DESC) AS r FROM competition_participants WHERE competition_id = p_comp_id)
    UPDATE competition_participants cp SET rank = ranked.r FROM ranked WHERE cp.id = ranked.id;
    RETURN jsonb_build_object('success', true, 'competition_id', p_comp_id);
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION finalize_competition(p_comp_id UUID) RETURNS JSONB AS $$
DECLARE v_comp RECORD; v_winner RECORD;
BEGIN
    SELECT * INTO v_comp FROM competitions WHERE id = p_comp_id FOR UPDATE;
    IF NOT FOUND OR v_comp.status <> 'active' THEN
        RETURN jsonb_build_object('error', 'competition_not_active');
    END IF;
    PERFORM refresh_competition_scores(p_comp_id);
    SELECT * INTO v_winner FROM competition_participants WHERE competition_id = p_comp_id ORDER BY score DESC LIMIT 1;
    IF v_winner.employee_id IS NOT NULL THEN
        PERFORM award_xp_and_coins(v_winner.employee_id, v_comp.prize_xp, v_comp.prize_coins, 'فوز في ' || v_comp.title, 'competition', p_comp_id);
    ELSIF v_winner.team_id IS NOT NULL THEN
        PERFORM award_xp_and_coins(e.id,
            v_comp.prize_xp / GREATEST((SELECT COUNT(*) FROM employees WHERE team_id = v_winner.team_id),1),
            v_comp.prize_coins / GREATEST((SELECT COUNT(*) FROM employees WHERE team_id = v_winner.team_id),1),
            'فوز الفريق في ' || v_comp.title, 'competition', p_comp_id)
        FROM employees e WHERE e.team_id = v_winner.team_id;
    END IF;
    UPDATE competitions SET status = 'finished', winner_team_id = v_winner.team_id, winner_emp_id = v_winner.employee_id WHERE id = p_comp_id;
    RETURN jsonb_build_object('success', true, 'winner_employee', v_winner.employee_id, 'winner_team', v_winner.team_id, 'score', v_winner.score);
END;
$$ LANGUAGE plpgsql;

-- Expired locks cleanup
CREATE OR REPLACE FUNCTION release_expired_locks() RETURNS INT AS $$
DECLARE v_count INT;
BEGIN
    UPDATE leads SET locked_by = NULL, locked_at = NULL, lock_expires = NULL
    WHERE lock_expires < now() AND locked_by IS NOT NULL;
    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN v_count;
END;
$$ LANGUAGE plpgsql;

-- Permission check
CREATE OR REPLACE FUNCTION has_permission(p_role text, p_permission text)
RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM role_permissions WHERE role = p_role AND permission = p_permission);
$$;

-- GDPR delete
CREATE OR REPLACE FUNCTION gdpr_delete_employee(p_user_id uuid) RETURNS json LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE v_exists boolean;
BEGIN
  SELECT EXISTS (SELECT 1 FROM employees WHERE id = p_user_id) INTO v_exists;
  IF NOT v_exists THEN RETURN json_build_object('success', false, 'error', 'employee_not_found'); END IF;
  UPDATE employees SET full_name = '[deleted]', email = concat('deleted+', id::text, '@gdpr.local'),
    avatar_url = NULL, is_active = false, archived_at = now(), gdpr_deleted_at = now() WHERE id = p_user_id;
  RETURN json_build_object('success', true, 'deleted_at', now());
END $$;

-- Auto-archive stale leads
CREATE OR REPLACE FUNCTION auto_archive_stale_leads(p_days int DEFAULT 365) RETURNS int LANGUAGE plpgsql AS $$
DECLARE v_count int;
BEGIN
  WITH u AS (UPDATE leads SET archived_at = now(), is_active = false
     WHERE archived_at IS NULL AND status IN ('closed_won','closed_lost')
     AND updated_at < now() - make_interval(days => p_days) RETURNING 1)
  SELECT count(*) INTO v_count FROM u;
  RETURN v_count;
END $$;

-- Org-scoped helper
CREATE OR REPLACE FUNCTION current_user_org() RETURNS uuid LANGUAGE sql STABLE AS $$
  SELECT organization_id FROM employees WHERE id = current_setting('app.user_id')::uuid LIMIT 1
$$;

-- Pipeline stats (DROP first — return type changed from JSONB to TABLE)
DROP FUNCTION IF EXISTS get_pipeline_stats();
CREATE OR REPLACE FUNCTION get_pipeline_stats()
RETURNS TABLE(status TEXT, count BIGINT) LANGUAGE sql STABLE AS $$
  -- لوحة التحكم بتعرض **الكل** — ده سؤال مختلف عن صفحة الليدز.
  -- الفلتر الوحيد `is_active`، وده مش الأرشيف: ده النسخ المكررة
  -- اللي اندمجت. عدّها معناه إن اللوحة بتقول عملاء أكتر من الواقع.
  SELECT leads.status, count(*)::BIGINT
    FROM leads
   WHERE leads.is_active
   GROUP BY leads.status;
$$;

CREATE OR REPLACE FUNCTION get_assigned_count()
RETURNS BIGINT LANGUAGE sql STABLE AS $$
  SELECT count(*)::BIGINT FROM leads
   WHERE leads.is_active AND leads.assigned_to IS NOT NULL;
$$;

-- عدد الأرشيف لوحده — بيتعرض جنب رقم المسار بدل ما يختفي
CREATE OR REPLACE FUNCTION get_pool_count()
RETURNS BIGINT LANGUAGE sql STABLE AS $$
  SELECT count(*)::BIGINT FROM leads
   WHERE leads.is_active AND leads.assigned_to IS NULL;
$$;

-- DB table counts
CREATE OR REPLACE FUNCTION get_table_counts()
RETURNS TABLE(table_name TEXT, row_count BIGINT) LANGUAGE plpgsql AS $$
BEGIN
  RETURN QUERY
  SELECT t.tablename::TEXT, (xpath('/row/cnt/text()',
    query_to_xml(format('SELECT count(*) AS cnt FROM %I.%I', t.schemaname, t.tablename), false, true, ''))
  )[1]::TEXT::BIGINT FROM pg_tables t WHERE t.schemaname = 'public' ORDER BY t.tablename;
END $$;

-- Listing reference number
CREATE OR REPLACE FUNCTION generate_listing_ref() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.reference_number IS NULL THEN
    NEW.reference_number := 'SYB-' || to_char(now(), 'YYMMDD') || '-' || substring(NEW.id::text, 1, 4);
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_listing_ref ON listings;
CREATE TRIGGER trg_listing_ref BEFORE INSERT ON listings FOR EACH ROW EXECUTE FUNCTION generate_listing_ref();

-- Updated_at trigger
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = now(); RETURN NEW; END $$;

DO $$ BEGIN CREATE TRIGGER set_updated_at BEFORE UPDATE ON listings FOR EACH ROW EXECUTE FUNCTION set_updated_at(); EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN CREATE TRIGGER set_updated_at BEFORE UPDATE ON owners FOR EACH ROW EXECUTE FUNCTION set_updated_at(); EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN CREATE TRIGGER set_updated_at BEFORE UPDATE ON transactions FOR EACH ROW EXECUTE FUNCTION set_updated_at(); EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN CREATE TRIGGER set_updated_at BEFORE UPDATE ON offplan_projects FOR EACH ROW EXECUTE FUNCTION set_updated_at(); EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN CREATE TRIGGER set_updated_at BEFORE UPDATE ON workflows FOR EACH ROW EXECUTE FUNCTION set_updated_at(); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- Stamina RPCs (v7)
CREATE OR REPLACE FUNCTION drain_stamina(p_employee_id UUID, p_amount INT)
RETURNS JSONB LANGUAGE plpgsql AS $$
DECLARE v_current INT; v_new INT;
BEGIN
  SELECT stamina INTO v_current FROM employees WHERE id = p_employee_id;
  IF v_current IS NULL THEN RETURN jsonb_build_object('ok', false, 'error', 'employee not found'); END IF;
  IF v_current < p_amount THEN RETURN jsonb_build_object('ok', false, 'error', 'not enough stamina', 'stamina', v_current); END IF;
  v_new := GREATEST(0, v_current - p_amount);
  UPDATE employees SET stamina = v_new, updated_at = now() WHERE id = p_employee_id;
  RETURN jsonb_build_object('ok', true, 'stamina', v_new, 'drained', p_amount);
END; $$;

CREATE OR REPLACE FUNCTION regen_stamina(p_employee_id UUID, p_amount INT)
RETURNS JSONB LANGUAGE plpgsql AS $$
DECLARE v_current INT; v_max INT; v_new INT;
BEGIN
  SELECT stamina, max_stamina INTO v_current, v_max FROM employees WHERE id = p_employee_id;
  IF v_current IS NULL THEN RETURN jsonb_build_object('ok', false, 'error', 'employee not found'); END IF;
  v_new := LEAST(COALESCE(v_max, 100), v_current + p_amount);
  UPDATE employees SET stamina = v_new, updated_at = now() WHERE id = p_employee_id;
  RETURN jsonb_build_object('ok', true, 'stamina', v_new, 'regen', p_amount);
END; $$;

-- Position update (multiplayer)
CREATE OR REPLACE FUNCTION update_position(p_user_id UUID, p_x INT, p_y INT, p_direction TEXT DEFAULT 'down')
RETURNS VOID LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO positions (user_id, x, y, direction, updated_at)
  VALUES (p_user_id, p_x, p_y, p_direction, now())
  ON CONFLICT (user_id) DO UPDATE SET x = p_x, y = p_y, direction = p_direction, updated_at = now();
END; $$;

-- Badge award
CREATE OR REPLACE FUNCTION award_badge(p_user_id UUID, p_badge_name TEXT)
RETURNS JSONB LANGUAGE plpgsql AS $$
DECLARE v_badge_id UUID;
BEGIN
  SELECT id INTO v_badge_id FROM badges WHERE name = p_badge_name;
  IF v_badge_id IS NULL THEN RETURN jsonb_build_object('ok', false, 'error', 'badge not found'); END IF;
  INSERT INTO user_badges (user_id, badge_id) VALUES (p_user_id, v_badge_id) ON CONFLICT DO NOTHING;
  RETURN jsonb_build_object('ok', true, 'badge', p_badge_name);
END; $$;

-- Claim Hot Lead (race-condition safe — first claim wins)
CREATE OR REPLACE FUNCTION claim_hot_lead(p_user_id UUID, p_event_id UUID)
RETURNS JSONB LANGUAGE plpgsql AS $$
DECLARE v_row hot_lead_events%ROWTYPE;
BEGIN
  -- Atomic update: only succeeds if unclaimed and not expired
  UPDATE hot_lead_events
     SET claimed_by = p_user_id, claimed_at = now()
   WHERE id = p_event_id AND claimed_by IS NULL AND expires_at > now()
  RETURNING * INTO v_row;

  IF v_row.id IS NULL THEN
    RETURN jsonb_build_object('ok', false, 'reason', 'already_claimed_or_expired');
  END IF;

  RETURN jsonb_build_object('ok', true, 'xp_reward', v_row.xp_reward, 'desk_index', v_row.desk_index);
END; $$;

-- Send High Five (with 5-minute cooldown per pair)
CREATE OR REPLACE FUNCTION send_high_five(p_from UUID, p_to UUID)
RETURNS JSONB LANGUAGE plpgsql AS $$
DECLARE v_last TIMESTAMPTZ;
BEGIN
  IF p_from = p_to THEN
    RETURN jsonb_build_object('ok', false, 'reason', 'cannot_high_five_self');
  END IF;

  -- Check cooldown (5 min between same pair in either direction)
  SELECT MAX(created_at) INTO v_last
    FROM high_fives
   WHERE (from_user = p_from AND to_user = p_to)
      OR (from_user = p_to AND to_user = p_from);

  IF v_last IS NOT NULL AND v_last > now() - INTERVAL '5 minutes' THEN
    RETURN jsonb_build_object('ok', false, 'reason', 'cooldown', 'retry_after', EXTRACT(EPOCH FROM (v_last + INTERVAL '5 minutes' - now()))::INT);
  END IF;

  INSERT INTO high_fives (from_user, to_user) VALUES (p_from, p_to);
  RETURN jsonb_build_object('ok', true);
END; $$;

-- Generate Daily Highlights snapshot
CREATE OR REPLACE FUNCTION generate_daily_highlights(p_admin_id UUID)
RETURNS JSONB LANGUAGE plpgsql AS $$
DECLARE
  v_best_dealer   JSONB;
  v_most_calls    JSONB;
  v_most_improved JSONB;
  v_mvp           JSONB;
  v_team          JSONB;
  v_today         DATE := CURRENT_DATE;
BEGIN
  -- Best dealer: highest deal value today
  SELECT jsonb_build_object('employee_id', e.id, 'name', e.full_name, 'value',
         COALESCE(SUM((a.details->>'deal_value')::NUMERIC), 0))
    INTO v_best_dealer
    FROM actions_log a JOIN employees e ON a.employee_id = e.id
   WHERE a.created_at::DATE = v_today AND a.action = 'deal_closed'
   GROUP BY e.id, e.full_name
   ORDER BY COALESCE(SUM((a.details->>'deal_value')::NUMERIC), 0) DESC LIMIT 1;

  -- Most calls today
  SELECT jsonb_build_object('employee_id', e.id, 'name', e.full_name, 'count', COUNT(*))
    INTO v_most_calls
    FROM actions_log a JOIN employees e ON a.employee_id = e.id
   WHERE a.created_at::DATE = v_today AND a.action = 'call_made'
   GROUP BY e.id, e.full_name
   ORDER BY COUNT(*) DESC LIMIT 1;

  -- Most improved: biggest XP gain today
  SELECT jsonb_build_object('employee_id', e.id, 'name', e.full_name, 'xp_gained', COALESCE(SUM(a.xp_earned), 0))
    INTO v_most_improved
    FROM actions_log a JOIN employees e ON a.employee_id = e.id
   WHERE a.created_at::DATE = v_today
   GROUP BY e.id, e.full_name
   ORDER BY COALESCE(SUM(a.xp_earned), 0) DESC LIMIT 1;

  -- MVP: highest combined score (XP + coins)
  SELECT jsonb_build_object('employee_id', e.id, 'name', e.full_name,
         'xp', COALESCE(SUM(a.xp_earned), 0), 'coins', COALESCE(SUM(a.coins_earned), 0))
    INTO v_mvp
    FROM actions_log a JOIN employees e ON a.employee_id = e.id
   WHERE a.created_at::DATE = v_today
   GROUP BY e.id, e.full_name
   ORDER BY (COALESCE(SUM(a.xp_earned), 0) + COALESCE(SUM(a.coins_earned), 0)) DESC LIMIT 1;

  -- Team totals
  SELECT jsonb_build_object(
    'total_calls', COUNT(*) FILTER (WHERE action = 'call_made'),
    'total_deals', COUNT(*) FILTER (WHERE action = 'deal_closed'),
    'total_xp', COALESCE(SUM(xp_earned), 0),
    'total_coins', COALESCE(SUM(coins_earned), 0))
    INTO v_team
    FROM actions_log WHERE created_at::DATE = v_today;

  INSERT INTO daily_highlights (highlight_date, best_dealer, most_calls, most_improved, daily_mvp, team_stats, generated_by)
  VALUES (v_today,
    COALESCE(v_best_dealer, '{}'), COALESCE(v_most_calls, '{}'),
    COALESCE(v_most_improved, '{}'), COALESCE(v_mvp, '{}'),
    COALESCE(v_team, '{}'), p_admin_id)
  ON CONFLICT (highlight_date) DO UPDATE SET
    best_dealer = EXCLUDED.best_dealer, most_calls = EXCLUDED.most_calls,
    most_improved = EXCLUDED.most_improved, daily_mvp = EXCLUDED.daily_mvp,
    team_stats = EXCLUDED.team_stats, generated_by = EXCLUDED.generated_by;

  RETURN jsonb_build_object('ok', true, 'best_dealer', COALESCE(v_best_dealer, '{}'),
    'most_calls', COALESCE(v_most_calls, '{}'), 'most_improved', COALESCE(v_most_improved, '{}'),
    'daily_mvp', COALESCE(v_mvp, '{}'), 'team_stats', COALESCE(v_team, '{}'));
END; $$;

-- =====================================================================
-- ROW LEVEL SECURITY
-- =====================================================================

DROP POLICY IF EXISTS agent_own_leads ON leads;
DROP POLICY IF EXISTS agent_own_notes ON lead_notes;
DROP POLICY IF EXISTS agent_own_msgs ON whatsapp_messages;
DROP POLICY IF EXISTS agent_own_quests ON quests;
DROP POLICY IF EXISTS agent_own_purchases ON employee_purchases;

-- Enable RLS on all tables
-- [Removed: service_all policy block — not needed for local DB]

-- Service role bypass policies
DO $$
DECLARE t TEXT;
BEGIN
  FOR t IN SELECT unnest(ARRAY[
    'activity_feed','admin_audit_log','listings','owners','transactions',
    'offplan_projects','workflows','lead_rotation_rules','custom_fields',
    'custom_field_values','kpi_targets','store_items','employee_purchases',
    'teams','team_members','competitions','lead_notes','lead_status_history',
    'whatsapp_messages','message_templates','rate_limit_log','competition_participants',
    'hot_lead_events','high_fives','power_hours','daily_highlights'
  ]) LOOP
    BEGIN
    EXCEPTION WHEN duplicate_object THEN NULL;
    END;
  END LOOP;
END $$;

-- =====================================================================
-- SEED DATA
-- =====================================================================

-- Store items
INSERT INTO store_items (name, description, item_type, coin_price, level_required, icon, effect) VALUES
 ('XP Booster x2 (1h)',  'ضاعف الـ XP لمدة ساعة',     'boost',  50,  2, '⚡',  '{"xp_multiplier":2,  "duration_hours":1}'),
 ('XP Booster x3 (30m)', 'ضاعف الـ XP x3 لنصف ساعة', 'boost',  120, 5, '🔥', '{"xp_multiplier":3,  "duration_hours":0.5}'),
 ('Golden Badge',        'شارة ذهبية دائمة',         'badge',  500, 10,'🏆', '{"permanent":true}'),
 ('Premium Avatar',      'افاتار بريميوم',           'avatar', 300, 5, '👑', '{"permanent":true}'),
 ('Day Off Voucher',     'يوم إجازة مدفوع',          'real_reward', 2000, 15, '🎫', '{}')
ON CONFLICT DO NOTHING;

-- Garage vehicles (item_type 'vehicle'): effect carries the GLB model + paint
-- colour the 3D world reads when the player selects/drives the car.
-- Guarded by NOT EXISTS so re-running the schema never duplicates rows.
ALTER TABLE employees ADD COLUMN IF NOT EXISTS selected_vehicle TEXT;
INSERT INTO store_items (name, description, item_type, coin_price, level_required, icon, effect)
SELECT v.name, v.description, v.item_type, v.coin_price, v.level_required, v.icon, v.effect
FROM (VALUES
  ('عربية المبتدئ', 'سيارتك الأولى — مجانية',  'vehicle', 0,    1,  '🚗',  '{"model":"vehicles/car1.glb","color":"0xe63946","starter":true}'::jsonb),
  ('سيدان أزرق',   'سيدان أنيق للتنقل اليومي', 'vehicle', 400,  2,  '🚙',  '{"model":"vehicles/car2.glb","color":"0x457b9d"}'::jsonb),
  ('كوبيه رياضي',  'سرعة وأناقة على الطريق',   'vehicle', 900,  4,  '🏎️', '{"model":"vehicles/car3.glb","color":"0xf4a261"}'::jsonb),
  ('وحش أسود',     'موديل فاخر باللون الأسود', 'vehicle', 1600, 7,  '🚘',  '{"model":"vehicles/car1.glb","color":"0x222831"}'::jsonb),
  ('ذهبي VIP',     'للمتصدرين فقط 👑',         'vehicle', 3000, 12, '👑',  '{"model":"vehicles/car3.glb","color":"0xd4a847"}'::jsonb)
) AS v(name, description, item_type, coin_price, level_required, icon, effect)
WHERE NOT EXISTS (SELECT 1 FROM store_items s WHERE s.name = v.name);

-- Badges
INSERT INTO badges (name, description, icon, criteria, rarity) VALUES
  ('first_blood',  'First closed deal',              '🏆', '{"type":"deals_closed","count":1}',    'common'),
  ('centurion',    '100 calls in one day',            '📞', '{"type":"daily_calls","count":100}',   'rare'),
  ('whale_hunter', 'Closed deal worth 100k+',         '🐋', '{"type":"deal_value","min":100000}',   'legendary'),
  ('marathon',     'Worked 8 hours straight',          '🏃', '{"type":"work_hours","count":8}',      'rare'),
  ('team_player',  'Helped close team target',         '🤝', '{"type":"team_target","count":1}',     'uncommon'),
  ('speed_demon',  '10 calls in 30 minutes',           '⚡', '{"type":"speed_calls","count":10}',    'rare'),
  ('perfectionist','100% conversion in a day',         '💎', '{"type":"daily_conversion","pct":100}','legendary'),
  ('early_bird',   'Logged in before 7am',             '🌅', '{"type":"early_login","hour":7}',      'uncommon'),
  ('night_owl',    'Worked past 10pm',                 '🦉', '{"type":"late_work","hour":22}',       'uncommon'),
  ('streak_7',     'Met daily target 7 days in a row', '🔥', '{"type":"streak","days":7}',           'rare'),
  ('hot_hands',    'Claimed 5 Hot Leads',              '🔥', '{"type":"hot_leads_claimed","count":5}','uncommon'),
  ('social_star',  'Gave 50 High Fives',               '🙌', '{"type":"high_fives_given","count":50}','rare'),
  ('power_player', 'Closed deal during Power Hour',    '⚡', '{"type":"power_hour_deal","count":1}', 'uncommon')
ON CONFLICT (name) DO NOTHING;

-- ==================== ATTENDANCE (Check-in / Check-out) ====================

CREATE TABLE IF NOT EXISTS attendance (
    id              UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    employee_id     UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    date            DATE NOT NULL DEFAULT CURRENT_DATE,
    check_in        TIMESTAMPTZ,
    check_out       TIMESTAMPTZ,
    hours_worked    NUMERIC(5,2),
    status          TEXT DEFAULT 'present' CHECK (status IN ('present','late','absent','half_day','remote')),
    notes           TEXT,
    -- GPS fields
    latitude        NUMERIC(10,7),
    longitude       NUMERIC(10,7),
    gps_verified    BOOLEAN DEFAULT false,
    gps_distance_m  NUMERIC(8,1),
    gps_accuracy_m  NUMERIC(8,1),
    location_status TEXT,   -- in_office | outside_office | no_gps | gps_weak
    created_at      TIMESTAMPTZ DEFAULT now(),
    UNIQUE(employee_id, date)
);
-- Safe ALTER for GPS columns (in case table was created without them)
DO $$ BEGIN ALTER TABLE attendance ADD COLUMN latitude       NUMERIC(10,7);       EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE attendance ADD COLUMN longitude      NUMERIC(10,7);       EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE attendance ADD COLUMN gps_verified   BOOLEAN DEFAULT false; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE attendance ADD COLUMN gps_distance_m NUMERIC(8,1);        EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE attendance ADD COLUMN gps_accuracy_m NUMERIC(8,1);        EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE attendance ADD COLUMN location_status TEXT;               EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- Outbound webhooks table
CREATE TABLE IF NOT EXISTS webhooks (
    id         UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    url        TEXT NOT NULL,
    events     TEXT[] NOT NULL DEFAULT ARRAY['*'],
    secret     TEXT DEFAULT '',
    is_active  BOOLEAN DEFAULT true,
    created_at TIMESTAMPTZ DEFAULT now()
);
-- [Removed: service_all policy block — not needed for local DB]

CREATE INDEX IF NOT EXISTS idx_attendance_employee ON attendance(employee_id);
CREATE INDEX IF NOT EXISTS idx_attendance_date     ON attendance(date);

-- [Removed: service_all policy block — not needed for local DB]
-- [Removed: service_all policy block — not needed for local DB]
-- [Removed: service_all policy block — not needed for local DB]

-- Extend action_type enum for attendance
-- [Removed: service_all policy block — not needed for local DB]

-- =====================================================================
-- AD CAMPAIGNS (الإعلانات)
-- =====================================================================

CREATE TABLE IF NOT EXISTS ad_campaigns (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id          UUID REFERENCES projects(id),
    name                TEXT NOT NULL,
    platform            TEXT NOT NULL CHECK (platform IN (
        'facebook','google','instagram','tiktok','snapchat',
        'twitter','linkedin','youtube','sms','email','other'
    )),
    platform_campaign_id TEXT,          -- ID من منصة الإعلان
    status              TEXT DEFAULT 'active' CHECK (status IN ('draft','active','paused','ended')),
    budget              NUMERIC(12,2) DEFAULT 0,
    spent               NUMERIC(12,2) DEFAULT 0,
    currency            TEXT DEFAULT 'AED',
    start_date          DATE,
    end_date            DATE,
    target_audience     TEXT,
    ad_content          JSONB DEFAULT '{}',  -- العنوان + الوصف + رابط الصورة
    impressions         INT DEFAULT 0,
    clicks              INT DEFAULT 0,
    utm_source          TEXT,
    utm_medium          TEXT,
    utm_campaign        TEXT,
    notes               TEXT,
    created_by          UUID REFERENCES employees(id),
    created_at          TIMESTAMPTZ DEFAULT now(),
    updated_at          TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ad_campaigns_project  ON ad_campaigns(project_id);
CREATE INDEX IF NOT EXISTS idx_ad_campaigns_platform ON ad_campaigns(platform);
CREATE INDEX IF NOT EXISTS idx_ad_campaigns_status   ON ad_campaigns(status);

-- [Removed: service_all policy block — not needed for local DB]
-- [Removed: service_all policy block — not needed for local DB]

-- ربط الليدز بالإعلانات + UTM tracking
ALTER TABLE leads ADD COLUMN IF NOT EXISTS ad_campaign_id UUID REFERENCES ad_campaigns(id);
ALTER TABLE leads ADD COLUMN IF NOT EXISTS utm_source     TEXT;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS utm_medium     TEXT;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS utm_campaign   TEXT;
CREATE INDEX IF NOT EXISTS idx_leads_ad_campaign ON leads(ad_campaign_id) WHERE ad_campaign_id IS NOT NULL;

-- ==================== AD CAMPAIGN WEBHOOK COLUMNS ====================
-- webhook_key: API key for generic webhook lead ingestion
-- facebook_page_id / facebook_form_id: match incoming Facebook leadgen events
-- auto_assign: round-robin assign incoming webhook leads to agents
DO $$ BEGIN ALTER TABLE ad_campaigns ADD COLUMN webhook_key        TEXT UNIQUE;          EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE ad_campaigns ADD COLUMN facebook_page_id   TEXT;                 EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE ad_campaigns ADD COLUMN facebook_form_id   TEXT;                 EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE ad_campaigns ADD COLUMN auto_assign        BOOLEAN DEFAULT false; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE ad_campaigns ADD COLUMN webhook_leads_count INT DEFAULT 0;       EXCEPTION WHEN duplicate_column THEN NULL; END $$;
CREATE INDEX IF NOT EXISTS idx_ad_campaigns_webhook_key ON ad_campaigns(webhook_key) WHERE webhook_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_ad_campaigns_fb_page     ON ad_campaigns(facebook_page_id) WHERE facebook_page_id IS NOT NULL;

-- =====================================================================
-- MAP REWARDS ENGINE (Phase 1) — AL SAEB Tower milestone + skill branches
-- Server-authoritative rewards for the journey map (/map).
-- =====================================================================

-- Each employee can claim a given milestone (0..9) exactly once.
CREATE TABLE IF NOT EXISTS milestone_claims (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id   UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    milestone_idx INT  NOT NULL,                    -- 0..9 (Deira..Burj Khalifa)
    milestone_key TEXT NOT NULL,
    xp_awarded    INT  NOT NULL DEFAULT 0,
    coins_awarded INT  NOT NULL DEFAULT 0,
    claimed_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (employee_id, milestone_idx)
);
CREATE INDEX IF NOT EXISTS idx_milestone_claims_employee ON milestone_claims(employee_id);

-- Four skill branches (calls / whatsapp / meetings / big_deals).
-- Progress auto-increments via the trg_progress_branches trigger below.
CREATE TABLE IF NOT EXISTS branch_progress (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id     UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    branch_key      TEXT NOT NULL CHECK (branch_key IN ('calls','whatsapp','meetings','big_deals')),
    current_count   INT  NOT NULL DEFAULT 0,
    target_count    INT  NOT NULL,
    claimed_at      TIMESTAMPTZ,                    -- NULL = reward not claimed yet
    xp_reward       INT  NOT NULL DEFAULT 0,
    coin_reward     INT  NOT NULL DEFAULT 0,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (employee_id, branch_key)
);
CREATE INDEX IF NOT EXISTS idx_branch_progress_employee ON branch_progress(employee_id);

-- Idempotent row ensurer with default targets/rewards (matches templates/map.html)
CREATE OR REPLACE FUNCTION ensure_branch_row(
    p_employee_id UUID,
    p_branch_key  TEXT
) RETURNS branch_progress AS $$
DECLARE
    v_row    branch_progress;
    v_target INT;
    v_xp     INT;
    v_coins  INT;
BEGIN
    SELECT * INTO v_row FROM branch_progress
     WHERE employee_id = p_employee_id AND branch_key = p_branch_key;
    IF FOUND THEN RETURN v_row; END IF;

    CASE p_branch_key
        WHEN 'calls'     THEN v_target := 10; v_xp := 150;  v_coins := 50;
        WHEN 'whatsapp'  THEN v_target := 50; v_xp := 250;  v_coins := 100;
        WHEN 'meetings'  THEN v_target := 20; v_xp := 400;  v_coins := 200;
        WHEN 'big_deals' THEN v_target := 1;  v_xp := 1000; v_coins := 500;
        ELSE RAISE EXCEPTION 'unknown branch_key: %', p_branch_key;
    END CASE;

    INSERT INTO branch_progress (employee_id, branch_key, target_count, xp_reward, coin_reward)
    VALUES (p_employee_id, p_branch_key, v_target, v_xp, v_coins)
    ON CONFLICT (employee_id, branch_key) DO NOTHING;

    SELECT * INTO v_row FROM branch_progress
     WHERE employee_id = p_employee_id AND branch_key = p_branch_key;
    RETURN v_row;
END;
$$ LANGUAGE plpgsql;

-- Claim a milestone reward (one-shot, atomic). Values are passed in by the
-- backend which validates them against its canonical MILESTONES dict.
CREATE OR REPLACE FUNCTION claim_milestone_reward(
    p_employee_id   UUID,
    p_milestone_idx INT,
    p_milestone_key TEXT,
    p_required_xp   INT,
    p_reward_xp     INT,
    p_reward_coins  INT
) RETURNS JSONB AS $$
DECLARE
    v_total_xp BIGINT;
    v_existing UUID;
    v_award    JSONB;
BEGIN
    SELECT id INTO v_existing FROM milestone_claims
     WHERE employee_id = p_employee_id AND milestone_idx = p_milestone_idx;
    IF v_existing IS NOT NULL THEN
        RETURN jsonb_build_object('error', 'already_claimed');
    END IF;

    SELECT total_xp INTO v_total_xp FROM employees WHERE id = p_employee_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('error', 'employee_not_found');
    END IF;
    IF v_total_xp < p_required_xp THEN
        RETURN jsonb_build_object('error', 'not_eligible',
            'required_xp', p_required_xp, 'current_xp', v_total_xp);
    END IF;

    -- No reward to give for the starting milestone (idx 0). Still record the claim
    -- so the UI can show "received" instead of "claim".
    IF p_reward_xp > 0 OR p_reward_coins > 0 THEN
        v_award := award_xp_and_coins(
            p_employee_id, p_reward_xp, p_reward_coins,
            'Milestone: ' || p_milestone_key, 'milestone', NULL
        );
    ELSE
        v_award := jsonb_build_object('skipped', true);
    END IF;

    INSERT INTO milestone_claims (employee_id, milestone_idx, milestone_key, xp_awarded, coins_awarded)
    VALUES (p_employee_id, p_milestone_idx, p_milestone_key, p_reward_xp, p_reward_coins);

    INSERT INTO activity_feed (employee_id, event_type, title, message, icon, metadata)
    VALUES (p_employee_id, 'milestone_claimed',
        'Milestone unlocked: ' || p_milestone_key,
        'فتح محطة جديدة في رحلة AL SAEB Tower',
        '🏆',
        jsonb_build_object('milestone_idx', p_milestone_idx, 'milestone_key', p_milestone_key,
                           'xp', p_reward_xp, 'coins', p_reward_coins));

    RETURN jsonb_build_object(
        'success', true,
        'milestone_idx', p_milestone_idx,
        'xp_awarded', p_reward_xp,
        'coins_awarded', p_reward_coins,
        'award_result', v_award
    );
END;
$$ LANGUAGE plpgsql;

-- Claim a branch reward (one-shot, atomic).
CREATE OR REPLACE FUNCTION claim_branch_reward(
    p_employee_id UUID,
    p_branch_key  TEXT
) RETURNS JSONB AS $$
DECLARE
    v_row   branch_progress;
    v_award JSONB;
BEGIN
    v_row := ensure_branch_row(p_employee_id, p_branch_key);
    IF v_row.claimed_at IS NOT NULL THEN
        RETURN jsonb_build_object('error', 'already_claimed');
    END IF;
    IF v_row.current_count < v_row.target_count THEN
        RETURN jsonb_build_object('error', 'not_completed',
            'current', v_row.current_count, 'target', v_row.target_count);
    END IF;

    v_award := award_xp_and_coins(
        p_employee_id, v_row.xp_reward, v_row.coin_reward,
        'Branch completed: ' || p_branch_key, 'branch', NULL
    );

    UPDATE branch_progress SET claimed_at = now(), updated_at = now()
     WHERE id = v_row.id;

    INSERT INTO activity_feed (employee_id, event_type, title, message, icon, metadata)
    VALUES (p_employee_id, 'branch_completed',
        'Skill branch mastered: ' || p_branch_key,
        'أكمل فرع مهارة في رحلة AL SAEB',
        '🎯',
        jsonb_build_object('branch', p_branch_key,
                           'xp', v_row.xp_reward, 'coins', v_row.coin_reward));

    RETURN jsonb_build_object(
        'success', true,
        'branch_key', p_branch_key,
        'xp_awarded', v_row.xp_reward,
        'coins_awarded', v_row.coin_reward,
        'award_result', v_award
    );
END;
$$ LANGUAGE plpgsql;

-- Auto-progress branches when an action is logged.
CREATE OR REPLACE FUNCTION progress_branches_for_action(
    p_employee_id UUID,
    p_action      TEXT,
    p_details     JSONB
) RETURNS void AS $$
DECLARE
    v_branch_key TEXT;
    v_deal_value NUMERIC;
BEGIN
    v_branch_key := CASE
        WHEN p_action = 'whatsapp_sent'  THEN 'whatsapp'
        WHEN p_action = 'call_made'      THEN 'calls'
        WHEN p_action = 'meeting_booked' THEN 'meetings'
        ELSE NULL
    END;

    IF v_branch_key IS NOT NULL THEN
        PERFORM ensure_branch_row(p_employee_id, v_branch_key);
        UPDATE branch_progress SET
            current_count = current_count + 1,
            updated_at    = now()
         WHERE employee_id = p_employee_id AND branch_key = v_branch_key;
    END IF;

    IF p_action = 'deal_closed' THEN
        v_deal_value := COALESCE((p_details->>'deal_value')::NUMERIC, 0);
        IF v_deal_value >= 1000000 THEN
            PERFORM ensure_branch_row(p_employee_id, 'big_deals');
            UPDATE branch_progress SET
                current_count = current_count + 1,
                updated_at    = now()
             WHERE employee_id = p_employee_id AND branch_key = 'big_deals';
        END IF;
    END IF;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION progress_branches_trigger() RETURNS TRIGGER AS $$
BEGIN
    PERFORM progress_branches_for_action(NEW.employee_id, NEW.action::TEXT, NEW.details);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_progress_branches ON actions_log;
CREATE TRIGGER trg_progress_branches AFTER INSERT ON actions_log
    FOR EACH ROW EXECUTE FUNCTION progress_branches_trigger();

-- RLS — owner reads + admin/manager full access; backend uses service key so it bypasses.

-- [Removed: service_all policy block — not needed for local DB]
-- [Removed: service_all policy block — not needed for local DB]
-- [Removed: service_all policy block — not needed for local DB]
-- [Removed: service_all policy block — not needed for local DB]

-- =====================================================================
-- GAMIFICATION V3 — Skills Tree, Seasons, Item Trading
-- (idempotent: safe to re-run alongside the rest of this file)
-- =====================================================================

-- ---------- 1) SKILLS TREE ----------
-- skill_nodes: catalog of unlockable perks; employee_skills: who unlocked what.
-- Cost model: spend syb_coins, gated by an xp_required threshold (XP is NOT
-- deducted — that would desync leveling). Optional prerequisite via requires_key.
CREATE TABLE IF NOT EXISTS skill_nodes (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    key           TEXT UNIQUE NOT NULL,
    name          TEXT NOT NULL,
    description   TEXT,
    icon          TEXT DEFAULT '✨',
    branch        TEXT NOT NULL DEFAULT 'core',   -- closer | hunter | social | core
    tier          INT  NOT NULL DEFAULT 1,
    coin_cost     INT  NOT NULL DEFAULT 0,
    xp_required   BIGINT NOT NULL DEFAULT 0,
    requires_key  TEXT,                            -- prerequisite skill_nodes.key
    effect        JSONB DEFAULT '{}'::jsonb,
    is_active     BOOLEAN DEFAULT true,
    created_at    TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_skill_nodes_branch ON skill_nodes(branch);

CREATE TABLE IF NOT EXISTS employee_skills (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id  UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    skill_key    TEXT NOT NULL REFERENCES skill_nodes(key) ON DELETE CASCADE,
    coins_spent  INT DEFAULT 0,
    unlocked_at  TIMESTAMPTZ DEFAULT now(),
    UNIQUE (employee_id, skill_key)
);
CREATE INDEX IF NOT EXISTS idx_employee_skills_emp ON employee_skills(employee_id);

CREATE OR REPLACE FUNCTION unlock_skill(p_employee_id UUID, p_skill_key TEXT)
RETURNS JSONB AS $$
DECLARE v_node RECORD; v_emp RECORD;
BEGIN
    SELECT * INTO v_node FROM skill_nodes WHERE key = p_skill_key AND is_active = true;
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'skill_unavailable'); END IF;

    -- already owned?
    IF EXISTS (SELECT 1 FROM employee_skills
               WHERE employee_id = p_employee_id AND skill_key = p_skill_key) THEN
        RETURN jsonb_build_object('error', 'already_unlocked');
    END IF;

    -- prerequisite
    IF v_node.requires_key IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM employee_skills
        WHERE employee_id = p_employee_id AND skill_key = v_node.requires_key
    ) THEN
        RETURN jsonb_build_object('error', 'prerequisite_locked', 'requires', v_node.requires_key);
    END IF;

    SELECT level, total_xp, syb_coins INTO v_emp FROM employees WHERE id = p_employee_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'employee_not_found'); END IF;
    IF v_emp.total_xp < v_node.xp_required THEN
        RETURN jsonb_build_object('error', 'xp_too_low', 'need', v_node.xp_required, 'you_have', v_emp.total_xp);
    END IF;
    IF v_emp.syb_coins < v_node.coin_cost THEN
        RETURN jsonb_build_object('error', 'insufficient_coins', 'need', v_node.coin_cost, 'you_have', v_emp.syb_coins);
    END IF;

    UPDATE employees SET syb_coins = syb_coins - v_node.coin_cost WHERE id = p_employee_id;
    INSERT INTO employee_skills (employee_id, skill_key, coins_spent)
    VALUES (p_employee_id, p_skill_key, v_node.coin_cost);

    INSERT INTO activity_feed (employee_id, event_type, title, message, icon, metadata)
    VALUES (p_employee_id, 'skill_unlocked', 'فتح مهارة: ' || v_node.name,
            'صرف ' || v_node.coin_cost || ' عملة', v_node.icon,
            jsonb_build_object('skill_key', p_skill_key, 'branch', v_node.branch));

    RETURN jsonb_build_object('success', true, 'skill_key', p_skill_key,
        'coins_spent', v_node.coin_cost, 'effect', v_node.effect);
END;
$$ LANGUAGE plpgsql;

-- [Removed: service_all policy block — not needed for local DB]
-- [Removed: service_all policy block — not needed for local DB]

-- seed a small starter tree (idempotent via ON CONFLICT)
INSERT INTO skill_nodes (key, name, description, icon, branch, tier, coin_cost, xp_required, requires_key, effect) VALUES
  ('closer_1', 'مفاوض مبتدئ', 'زيادة 5% XP من الصفقات', '🤝', 'closer', 1, 100, 0,     NULL,       '{"deal_xp_mult":1.05}'),
  ('closer_2', 'مفاوض محترف', 'زيادة 10% XP من الصفقات', '💼', 'closer', 2, 300, 2000,  'closer_1', '{"deal_xp_mult":1.10}'),
  ('closer_3', 'سيد الإغلاق', 'زيادة 20% XP + بونص عملات', '👑', 'closer', 3, 800, 8000, 'closer_2', '{"deal_xp_mult":1.20,"deal_coin_bonus":50}'),
  ('hunter_1', 'صياد ليدز', 'زيادة 5% XP من المكالمات', '🎯', 'hunter', 1, 100, 0,     NULL,       '{"call_xp_mult":1.05}'),
  ('hunter_2', 'صياد محترف', 'زيادة 10% XP من المكالمات', '🏹', 'hunter', 2, 300, 2000,  'hunter_1', '{"call_xp_mult":1.10}'),
  ('social_1', 'اجتماعي', 'High-five يعطي بونص أكبر', '🙌', 'social', 1, 100, 0,     NULL,       '{"highfive_bonus":2}'),
  ('social_2', 'قائد الفريق', 'بونص XP جماعي للسكواد', '⭐', 'social', 2, 400, 3000,  'social_1', '{"squad_xp_mult":1.05}')
ON CONFLICT (key) DO NOTHING;

-- ---------- 2) SEASONS / LIMITED-TIME EVENTS ----------
CREATE TABLE IF NOT EXISTS seasons (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT NOT NULL,
    slug        TEXT UNIQUE NOT NULL,
    theme       TEXT DEFAULT 'default',
    starts_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    ends_at     TIMESTAMPTZ NOT NULL,
    is_active   BOOLEAN DEFAULT true,
    reward      JSONB DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_seasons_window ON seasons(starts_at, ends_at) WHERE is_active;

CREATE TABLE IF NOT EXISTS season_participants (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    season_id    UUID NOT NULL REFERENCES seasons(id) ON DELETE CASCADE,
    employee_id  UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    season_xp    BIGINT DEFAULT 0,
    season_coins INT DEFAULT 0,
    updated_at   TIMESTAMPTZ DEFAULT now(),
    UNIQUE (season_id, employee_id)
);
CREATE INDEX IF NOT EXISTS idx_season_participants_board ON season_participants(season_id, season_xp DESC);

CREATE OR REPLACE FUNCTION get_active_season()
RETURNS JSONB AS $$
DECLARE v RECORD;
BEGIN
    SELECT * INTO v FROM seasons
    WHERE is_active = true AND now() BETWEEN starts_at AND ends_at
    ORDER BY starts_at DESC LIMIT 1;
    IF NOT FOUND THEN RETURN jsonb_build_object('active', false); END IF;
    RETURN jsonb_build_object('active', true, 'id', v.id, 'name', v.name,
        'slug', v.slug, 'theme', v.theme, 'starts_at', v.starts_at,
        'ends_at', v.ends_at, 'reward', v.reward);
END;
$$ LANGUAGE plpgsql;

-- add season XP/coins to the active season's scoreboard (atomic upsert)
CREATE OR REPLACE FUNCTION add_season_xp(p_employee_id UUID, p_xp BIGINT, p_coins INT DEFAULT 0)
RETURNS JSONB AS $$
DECLARE v_season UUID;
BEGIN
    SELECT id INTO v_season FROM seasons
    WHERE is_active = true AND now() BETWEEN starts_at AND ends_at
    ORDER BY starts_at DESC LIMIT 1;
    IF v_season IS NULL THEN RETURN jsonb_build_object('active', false); END IF;

    INSERT INTO season_participants (season_id, employee_id, season_xp, season_coins, updated_at)
    VALUES (v_season, p_employee_id, GREATEST(p_xp,0), GREATEST(p_coins,0), now())
    ON CONFLICT (season_id, employee_id) DO UPDATE
        SET season_xp = season_participants.season_xp + GREATEST(p_xp,0),
            season_coins = season_participants.season_coins + GREATEST(p_coins,0),
            updated_at = now();
    RETURN jsonb_build_object('active', true, 'season_id', v_season);
END;
$$ LANGUAGE plpgsql;

-- [Removed: service_all policy block — not needed for local DB]
-- [Removed: service_all policy block — not needed for local DB]

-- ---------- 3) ITEM TRADING (between employees) ----------
-- Trade an owned, non-expired store purchase to another employee for coins.
CREATE TABLE IF NOT EXISTS trade_offers (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    from_employee   UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    to_employee     UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    purchase_id     UUID NOT NULL REFERENCES employee_purchases(id) ON DELETE CASCADE,
    request_coins   INT NOT NULL DEFAULT 0 CHECK (request_coins >= 0),
    status          TEXT NOT NULL DEFAULT 'pending',  -- pending|accepted|declined|cancelled
    created_at      TIMESTAMPTZ DEFAULT now(),
    resolved_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_trade_offers_to   ON trade_offers(to_employee, status);
CREATE INDEX IF NOT EXISTS idx_trade_offers_from ON trade_offers(from_employee, status);

CREATE OR REPLACE FUNCTION create_trade(p_from UUID, p_to UUID, p_purchase_id UUID, p_request_coins INT)
RETURNS JSONB AS $$
DECLARE v_purchase RECORD; v_trade_id UUID;
BEGIN
    IF p_from = p_to THEN RETURN jsonb_build_object('error', 'cannot_trade_self'); END IF;
    SELECT * INTO v_purchase FROM employee_purchases WHERE id = p_purchase_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'purchase_not_found'); END IF;
    IF v_purchase.employee_id <> p_from THEN RETURN jsonb_build_object('error', 'not_your_item'); END IF;
    IF v_purchase.expires_at IS NOT NULL AND v_purchase.expires_at < now() THEN
        RETURN jsonb_build_object('error', 'item_expired');
    END IF;
    -- block double-listing the same item
    IF EXISTS (SELECT 1 FROM trade_offers WHERE purchase_id = p_purchase_id AND status = 'pending') THEN
        RETURN jsonb_build_object('error', 'already_listed');
    END IF;

    INSERT INTO trade_offers (from_employee, to_employee, purchase_id, request_coins)
    VALUES (p_from, p_to, p_purchase_id, GREATEST(p_request_coins, 0))
    RETURNING id INTO v_trade_id;

    INSERT INTO activity_feed (employee_id, event_type, title, message, icon, metadata)
    VALUES (p_to, 'trade_offer', 'عرض مقايضة جديد', 'وصلك عرض مقايضة', '🔁',
            jsonb_build_object('trade_id', v_trade_id, 'from', p_from));

    RETURN jsonb_build_object('success', true, 'trade_id', v_trade_id, 'status', 'pending');
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION accept_trade(p_trade_id UUID, p_accepter UUID)
RETURNS JSONB AS $$
DECLARE v_trade RECORD; v_buyer RECORD; v_purchase RECORD;
BEGIN
    SELECT * INTO v_trade FROM trade_offers WHERE id = p_trade_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'trade_not_found'); END IF;
    IF v_trade.status <> 'pending' THEN RETURN jsonb_build_object('error', 'not_pending'); END IF;
    IF v_trade.to_employee <> p_accepter THEN RETURN jsonb_build_object('error', 'not_your_trade'); END IF;

    -- re-validate the item is still owned by the seller and not expired
    SELECT * INTO v_purchase FROM employee_purchases WHERE id = v_trade.purchase_id FOR UPDATE;
    IF NOT FOUND OR v_purchase.employee_id <> v_trade.from_employee THEN
        UPDATE trade_offers SET status = 'cancelled', resolved_at = now() WHERE id = p_trade_id;
        RETURN jsonb_build_object('error', 'item_no_longer_available');
    END IF;

    SELECT syb_coins INTO v_buyer FROM employees WHERE id = p_accepter FOR UPDATE;
    IF v_buyer.syb_coins < v_trade.request_coins THEN
        RETURN jsonb_build_object('error', 'insufficient_coins',
            'need', v_trade.request_coins, 'you_have', v_buyer.syb_coins);
    END IF;

    -- atomic transfer: coins buyer→seller, item seller→buyer
    UPDATE employees SET syb_coins = syb_coins - v_trade.request_coins WHERE id = p_accepter;
    UPDATE employees SET syb_coins = syb_coins + v_trade.request_coins WHERE id = v_trade.from_employee;
    UPDATE employee_purchases SET employee_id = p_accepter WHERE id = v_trade.purchase_id;
    UPDATE trade_offers SET status = 'accepted', resolved_at = now() WHERE id = p_trade_id;

    INSERT INTO activity_feed (employee_id, event_type, title, message, icon, metadata)
    VALUES (v_trade.from_employee, 'trade_done', 'تمت المقايضة',
            'باع عنصر مقابل ' || v_trade.request_coins || ' عملة', '✅',
            jsonb_build_object('trade_id', p_trade_id, 'to', p_accepter));

    RETURN jsonb_build_object('success', true, 'trade_id', p_trade_id, 'status', 'accepted');
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION respond_trade(p_trade_id UUID, p_actor UUID, p_action TEXT)
RETURNS JSONB AS $$
DECLARE v_trade RECORD; v_new TEXT;
BEGIN
    SELECT * INTO v_trade FROM trade_offers WHERE id = p_trade_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'trade_not_found'); END IF;
    IF v_trade.status <> 'pending' THEN RETURN jsonb_build_object('error', 'not_pending'); END IF;
    IF p_action = 'decline' AND v_trade.to_employee = p_actor THEN
        v_new := 'declined';
    ELSIF p_action = 'cancel' AND v_trade.from_employee = p_actor THEN
        v_new := 'cancelled';
    ELSE
        RETURN jsonb_build_object('error', 'not_allowed');
    END IF;
    UPDATE trade_offers SET status = v_new, resolved_at = now() WHERE id = p_trade_id;
    RETURN jsonb_build_object('success', true, 'trade_id', p_trade_id, 'status', v_new);
END;
$$ LANGUAGE plpgsql;

-- [Removed: service_all policy block — not needed for local DB]

-- =====================================================================
-- WHATSAPP via QR (Baileys) — multi-account gateway
-- =====================================================================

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
    created_at  TIMESTAMPTZ DEFAULT now(),
    -- false = الحساب للمراقبة والتسجيل بس، البوت مايردّش عليه.
    -- الافتراضي مطفي عن قصد: رقم متربط جديد مايبدأش يرد على الناس
    -- من غير قرار صريح منك.
    bot_enabled BOOLEAN NOT NULL DEFAULT false
);
ALTER TABLE wa_accounts ADD COLUMN IF NOT EXISTS bot_enabled BOOLEAN NOT NULL DEFAULT false;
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


-- Tenant isolation: admins see every account; managers see only their own
-- team's accounts/chats/messages; sales_agents see none. The Flask backend
-- uses the service-role key (bypasses RLS) for all gateway operations.
DROP POLICY IF EXISTS wa_accounts_admin ON wa_accounts;
DROP POLICY IF EXISTS wa_chats_read     ON wa_chats;
DROP POLICY IF EXISTS wa_messages_read  ON wa_messages;
-- [Removed: service_all policy block — not needed for local DB]
-- [Removed: service_all policy block — not needed for local DB]
-- [Removed: service_all policy block — not needed for local DB]
-- Never expose the encrypted session blob to browser (anon/authenticated) keys.
-- ⚠️ `anon` و`authenticated` أدوار **Supabase** — مش موجودة على
-- PostgreSQL المحلي، فالسطر ده كان بيرمي "role anon does not exist".
DO $do$
BEGIN
  EXECUTE 'REVOKE SELECT (session) ON wa_accounts FROM anon, authenticated';
EXCEPTION WHEN undefined_object THEN
  RAISE NOTICE 'أدوار anon/authenticated مش موجودة — تخطّينا (طبيعي محليًا)';
END $do$;

-- =====================================================================
-- INVOICING + EMAIL LOG
-- =====================================================================

CREATE TABLE IF NOT EXISTS invoices (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    invoice_no    TEXT UNIQUE,
    lead_id       UUID REFERENCES leads(id) ON DELETE SET NULL,
    client_name   TEXT NOT NULL,
    client_email  TEXT,
    items         JSONB DEFAULT '[]'::jsonb,   -- [{desc, qty, price}]
    subtotal      NUMERIC(14,2) DEFAULT 0,
    tax           NUMERIC(14,2) DEFAULT 0,
    total         NUMERIC(14,2) DEFAULT 0,
    currency      TEXT DEFAULT 'AED',
    status        TEXT DEFAULT 'draft',         -- draft|sent|paid|cancelled
    issued_by     UUID REFERENCES employees(id) ON DELETE SET NULL,
    due_date      DATE,
    created_at    TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_invoices_lead   ON invoices(lead_id);

CREATE TABLE IF NOT EXISTS email_log (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id     UUID REFERENCES leads(id) ON DELETE SET NULL,
    to_email    TEXT NOT NULL,
    subject     TEXT,
    body        TEXT,
    status      TEXT DEFAULT 'sent',           -- sent|failed|skipped
    sent_by     UUID REFERENCES employees(id) ON DELETE SET NULL,
    created_at  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_email_log_lead ON email_log(lead_id, created_at DESC);

-- [Removed: service_all policy block — not needed for local DB]
-- [Removed: service_all policy block — not needed for local DB]

-- =====================================================================
-- SYSTEM ERROR LOGGING
-- =====================================================================

CREATE TABLE IF NOT EXISTS system_error_logs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at      TIMESTAMPTZ DEFAULT now() NOT NULL,
    error_message   TEXT NOT NULL,
    error_stack     TEXT,
    endpoint        TEXT,
    method          TEXT,
    user_id         UUID REFERENCES employees(id) ON DELETE SET NULL,
    ip_address      TEXT,
    user_agent      TEXT
);

CREATE INDEX IF NOT EXISTS idx_sys_errors_created ON system_error_logs(created_at DESC);

-- [Removed: service_all policy block — not needed for local DB]

-- =====================================================================
-- DONE. All tables, RPCs, triggers, RLS, and seed data in one file.
-- =====================================================================

-- ============================================================
-- نظام عروض العقارات (Sales Offers)
-- عرض واحد = مجموعة عقارات تتبعت لعميل بلينك عام + PDF
-- آمن لإعادة التشغيل (idempotent).
-- ============================================================

CREATE TABLE IF NOT EXISTS offers (
  id              uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at      timestamptz DEFAULT now(),
  updated_at      timestamptz DEFAULT now(),
  token           text UNIQUE NOT NULL,          -- اللينك العام
  title           text,
  lead_id         uuid REFERENCES leads(id) ON DELETE SET NULL,
  agent_id        uuid REFERENCES employees(id) ON DELETE SET NULL,
  client_name     text,
  client_phone    text,
  client_email    text,
  note            text,                          -- رسالة من الموظف للعميل
  discount_pct    numeric(5,2) DEFAULT 0,
  discount_note   text,
  payment_plan    jsonb DEFAULT '[]',            -- [{label, pct, amount, due}]
  valid_until     date,
  status          text DEFAULT 'draft',          -- draft | sent | viewed | responded | expired
  sent_at         timestamptz,
  sent_via        text,                          -- whatsapp | email | link
  first_viewed_at timestamptz,
  last_viewed_at  timestamptz,
  view_count      int DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_offers_token ON offers(token);
CREATE INDEX IF NOT EXISTS idx_offers_agent ON offers(agent_id);
CREATE INDEX IF NOT EXISTS idx_offers_lead ON offers(lead_id);
CREATE INDEX IF NOT EXISTS idx_offers_status ON offers(status);

CREATE TABLE IF NOT EXISTS offer_items (
  id              uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at      timestamptz DEFAULT now(),
  offer_id        uuid NOT NULL REFERENCES offers(id) ON DELETE CASCADE,
  listing_id      uuid REFERENCES listings(id) ON DELETE SET NULL,
  offplan_id      uuid REFERENCES offplan_projects(id) ON DELETE SET NULL,
  -- لقطة من بيانات العقار وقت إنشاء العرض (عشان العرض ما يتغيّرش لو العقار اتعدّل)
  snapshot        jsonb DEFAULT '{}',
  custom_price    numeric(15,2),                 -- سعر خاص للعميل (اختياري)
  sort_order      int DEFAULT 0,
  client_response text,                          -- interested | rejected | null
  responded_at    timestamptz,
  client_comment  text
);
CREATE INDEX IF NOT EXISTS idx_offer_items_offer ON offer_items(offer_id);
-- ============================================================
-- الملفات الشخصية والمستندات (موظفين + عملاء)
-- بيانات حسّاسة — الوصول للأدمن فقط (مطبّق في طبقة التطبيق).
-- آمن لإعادة التشغيل (idempotent).
-- ============================================================

CREATE TABLE IF NOT EXISTS personal_records (
  id                uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at        timestamptz DEFAULT now(),
  updated_at        timestamptz DEFAULT now(),

  -- صاحب الملف: موظف أو عميل (واحد بس بيتملّي)
  subject_type      text NOT NULL CHECK (subject_type IN ('employee','lead')),
  employee_id       uuid REFERENCES employees(id) ON DELETE CASCADE,
  lead_id           uuid REFERENCES leads(id) ON DELETE CASCADE,

  -- ── بيانات شخصية ──
  date_of_birth     date,
  nationality       text,
  gender            text,
  marital_status    text,
  address           text,
  personal_email    text,
  emergency_name    text,
  emergency_phone   text,
  emergency_relation text,

  -- ── الجواز ──
  passport_no       text,
  passport_country  text,
  passport_issue    date,
  passport_expiry   date,

  -- ── الهوية الإماراتية ──
  emirates_id_no    text,
  emirates_id_expiry date,

  -- ── الإقامة / الفيزا ──
  visa_no           text,
  visa_type         text,
  visa_expiry       date,
  labour_card_no    text,
  labour_card_expiry date,

  -- ── بيانات وظيفية ومالية (موظفين) ──
  hire_date         date,
  contract_type     text,
  contract_expiry   date,
  basic_salary      numeric(12,2),
  allowances        numeric(12,2),
  commission_pct    numeric(5,2),
  bank_name         text,
  iban              text,
  account_holder    text,

  -- ── بيانات مالية (عملاء — للتمويل العقاري) ──
  monthly_income    numeric(12,2),
  employer_name     text,
  credit_note       text,

  notes             text,
  created_by        uuid REFERENCES employees(id) ON DELETE SET NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_personal_employee ON personal_records(employee_id) WHERE employee_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_personal_lead ON personal_records(lead_id) WHERE lead_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_personal_passport_exp ON personal_records(passport_expiry);
CREATE INDEX IF NOT EXISTS idx_personal_eid_exp ON personal_records(emirates_id_expiry);
CREATE INDEX IF NOT EXISTS idx_personal_visa_exp ON personal_records(visa_expiry);
-- ============================================================
-- أرشيف الليدز المشترك (Lead Pool)
-- تتبّع مين رجّع الليد للأرشيف وإمتى.
-- آمن لإعادة التشغيل (idempotent).
-- ============================================================

DO $$ BEGIN ALTER TABLE leads ADD COLUMN released_at timestamptz; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN released_by uuid REFERENCES employees(id) ON DELETE SET NULL; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

-- فهرس للأرشيف: الليدز غير المخصّصة والنشطة
CREATE INDEX IF NOT EXISTS idx_leads_pool ON leads(created_at DESC) WHERE assigned_to IS NULL AND is_active = true;
-- ============================================================
-- أعمدة الليدز الإضافية (فلاتر Pixxi + أرشيف الليدز)
-- آمن لإعادة التشغيل (idempotent).
-- ============================================================

DO $$ BEGIN ALTER TABLE leads ADD COLUMN budget NUMERIC; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN preferred_location TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN property_type TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN bedrooms TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN nationality TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN utm_campaign TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE leads ADD COLUMN facebook_form_id TEXT; EXCEPTION WHEN duplicate_column THEN NULL; END $$;

CREATE INDEX IF NOT EXISTS idx_leads_property_type ON leads(property_type);
CREATE INDEX IF NOT EXISTS idx_leads_nationality ON leads(nationality);

-- ═══════════════════════════════════════════════════════════════
--  صاحب رقم الواتساب
-- ═══════════════════════════════════════════════════════════════
-- من غير العمود ده كل الأرقام المتربطة شكلها واحد ومحدش يعرف
-- الرقم بتاع مين. والرقم اللي `owner_employee_id IS NULL` هو
-- **رقم الشركة** — الوحيد اللي البوت مسموح له يرد عليه.
ALTER TABLE wa_accounts
    ADD COLUMN IF NOT EXISTS owner_employee_id UUID
    REFERENCES employees(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_wa_accounts_owner
    ON wa_accounts(owner_employee_id);

-- وقت آخر تحليل للمحادثة — بيمنع نداء الموديل مع كل رسالة.
ALTER TABLE wa_chats
    ADD COLUMN IF NOT EXISTS ai_analyzed_at TIMESTAMPTZ;

-- ═══════════════════════════════════════════════════════════════
--  مين فتح العميل وإمتى
-- ═══════════════════════════════════════════════════════════════
-- عميل جديد يدخل ومحدش يفتحه = مشكلة توزيع.
-- عميل اتفتح ٥ مرات ومحصلش اتصال = مشكلة متابعة.
-- مكانش فيه طريقة تفرّق بين الاتنين.
--
-- ⚠️ الفتحة **مش عمل**: مافيش XP عليها وماتتحسبش متابعة. لو
-- اتحسبت، أسرع طريقة يبقى الموظف شاطر إنه يفتح ويقفل — والرقم
-- ساعتها يقيس الفتح مش الشغل.
CREATE TABLE IF NOT EXISTS lead_views (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id     UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    employee_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    viewed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- الفتحات المتقاربة (٣٠ دقيقة) بتتدمج في صف واحد وبيزيد العدّاد.
    -- الموظف بيفتح ويقفل ويرجع وهو بيشتغل على نفس العميل؛ من غير
    -- الدمج، جلسة شغل واحدة بتبان ١٢ فتحة والسجل يبقى ضوضاء.
    view_count  INT NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_lead_views_lead
    ON lead_views(lead_id, viewed_at DESC);
CREATE INDEX IF NOT EXISTS idx_lead_views_emp
    ON lead_views(employee_id, viewed_at DESC);

-- ═══════════════════════════════════════════════════════════════
--  أحداث ليدز ميتا الخام
-- ═══════════════════════════════════════════════════════════════
-- ⚠️ **ميتا بتعيد إرسال أي طلب مايردّش 200.** من غير الجدول ده:
--   • نفس الليد كان بيتسجّل كذا مرة (مفيش منع تكرار)
--   • ولو Graph API وقع، الليد بيضيع خالص ومفيش أثر إنه جه
-- الجدول ده بيخزّن اللي وصل **قبل** أي معالجة، فحتى لو كل حاجة
-- بعده فشلت، الليد موجود ويقدر يتعالج تاني.
CREATE TABLE IF NOT EXISTS meta_leadgen_events (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    leadgen_id   TEXT UNIQUE NOT NULL,   -- UNIQUE = منع التكرار في قاعدة البيانات
    page_id      TEXT,
    form_id      TEXT,
    raw          JSONB,                  -- اللي ميتا بعتته زي ما هو
    fetched      JSONB,                  -- اللي رجع من Graph API
    lead_id      UUID REFERENCES leads(id) ON DELETE SET NULL,
    -- received | no_contact | failed | done
    status       TEXT NOT NULL DEFAULT 'received',
    error        TEXT,
    created_at   TIMESTAMPTZ DEFAULT now(),
    processed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_meta_leadgen_status
    ON meta_leadgen_events(status, created_at DESC);



-- ⚠️ سياسات العزل تحت بتنده `app.current_org()`، والسكيما `app`
-- بتتعمل في هجرة RLS مش هنا. على قاعدة جديدة ده كان بيرمي
-- "schema app does not exist" ٧ مرات والسياسات مااتعملتش.
-- التعريف الكامل (قراية الـJWT claim والـGUC) في
-- migrations/2026_08_13_rls_tenant_isolation.sql — ده أقل تعريف
-- يخلّي الملف يبني لوحده، والهجرة بتستبدله بالنسخة الحقيقية.
CREATE SCHEMA IF NOT EXISTS app;
CREATE OR REPLACE FUNCTION app.current_org() RETURNS uuid
LANGUAGE sql STABLE AS $fn$ SELECT NULL::uuid $fn$;

-- ══════════════════════════════════════════════════════════════
--  استكمال انحراف schema_local.sql عن القاعدة الحيّة
--  مولّد من الإنتاج — 2026-08-13
-- ══════════════════════════════════════════════════════════════
--
--  ⚠️ الملف ده هو اللي `docker-compose.yml` بيهيّئ بيه قاعدة
--  جديدة. كان ناقص **٨ جداول و١٤٥ عمود** موجودين في الإنتاج —
--  اتضافوا عبر هجرات على مدى شهور واتنسي إنهم يترجعوا للملف.
--
--  اللي ده معناه: أي بيئة جديدة (سيرفر تاني، تعافي من كارثة،
--  عميل جديد بقاعدة منفصلة) كانت هتقوم بسكيما مكسورة والتطبيق
--  هيقع على أول استعلام. الانحراف مابيبانش في الإنتاج لأنه شغّال
--  من القاعدة القديمة — بيبان أول ما تحتاج تبني من الأول.
--
--  آمن لإعادة التشغيل بالكامل.
-- ══════════════════════════════════════════════════════════════

-- ─── جداول كاملة ناقصة ───
\restrict SSNqHHRWo8C2i0C40LSfvekRtRa4dvNMbXyXFwPpTzjLZOtRUGjrAVzSKXhAOL3
CREATE TABLE IF NOT EXISTS public.developers (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    name text NOT NULL,
    logo_url text,
    phone text,
    email text,
    website text,
    description text,
    source_id text,
    organization_id uuid DEFAULT '00000000-0000-0000-0000-000000000001'::uuid
);
ALTER TABLE public.developers ADD COLUMN IF NOT EXISTS default_commission_rate numeric(5,2);
ALTER TABLE public.developers ADD COLUMN IF NOT EXISTS commission_rate_set_by uuid REFERENCES employees(id) ON DELETE SET NULL;
ALTER TABLE public.developers ADD COLUMN IF NOT EXISTS commission_rate_updated_at timestamptz;
ALTER TABLE ONLY public.developers
    ADD CONSTRAINT developers_name_key UNIQUE (name);
ALTER TABLE ONLY public.developers
    ADD CONSTRAINT developers_pkey PRIMARY KEY (id);
CREATE INDEX IF NOT EXISTS idx_developers_org ON public.developers USING btree (organization_id);
ALTER TABLE ONLY public.developers
    ADD CONSTRAINT developers_organization_id_fkey FOREIGN KEY (organization_id) REFERENCES public.organizations(id) ON DELETE CASCADE;
CREATE POLICY tenant_isolation ON public.developers TO alsaeb_api USING ((organization_id = app.current_org())) WITH CHECK ((organization_id = app.current_org()));
\unrestrict SSNqHHRWo8C2i0C40LSfvekRtRa4dvNMbXyXFwPpTzjLZOtRUGjrAVzSKXhAOL3
\restrict 7QgA08AT2M1DlCwd9fsA7vELJltad6wuhAtFeDFahFFOf5HXeqwywYhum0L6gAX
CREATE TABLE IF NOT EXISTS public.device_tokens (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    employee_id uuid NOT NULL,
    token text NOT NULL,
    platform text DEFAULT 'android'::text,
    updated_at timestamp with time zone DEFAULT now(),
    organization_id uuid DEFAULT '00000000-0000-0000-0000-000000000001'::uuid
);
ALTER TABLE ONLY public.device_tokens
    ADD CONSTRAINT device_tokens_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.device_tokens
    ADD CONSTRAINT device_tokens_token_key UNIQUE (token);
CREATE INDEX IF NOT EXISTS idx_device_tokens_org ON public.device_tokens USING btree (organization_id);
ALTER TABLE ONLY public.device_tokens
    ADD CONSTRAINT device_tokens_organization_id_fkey FOREIGN KEY (organization_id) REFERENCES public.organizations(id) ON DELETE CASCADE;
CREATE POLICY tenant_isolation ON public.device_tokens TO alsaeb_api USING ((organization_id = app.current_org())) WITH CHECK ((organization_id = app.current_org()));
\unrestrict 7QgA08AT2M1DlCwd9fsA7vELJltad6wuhAtFeDFahFFOf5HXeqwywYhum0L6gAX
\restrict M4sFL86Pbm5w0QPdEgMj3Uhga2teknOdvFSiPNbkbVXJ7PnKfrPMpsk0PqE3u3q
CREATE TABLE IF NOT EXISTS public.external_sales (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    name text NOT NULL,
    phone text,
    email text,
    nationality text,
    id_number text,
    company_name text,
    company_details text,
    alsaeb_pct numeric(5,2) DEFAULT 50,
    sales_pct numeric(5,2) DEFAULT 50,
    notes text,
    agent_id uuid,
    organization_id uuid DEFAULT '00000000-0000-0000-0000-000000000001'::uuid
);
ALTER TABLE ONLY public.external_sales
    ADD CONSTRAINT external_sales_pkey PRIMARY KEY (id);
CREATE INDEX IF NOT EXISTS idx_external_sales_org ON public.external_sales USING btree (organization_id);
ALTER TABLE ONLY public.external_sales
    ADD CONSTRAINT external_sales_organization_id_fkey FOREIGN KEY (organization_id) REFERENCES public.organizations(id) ON DELETE CASCADE;
CREATE POLICY tenant_isolation ON public.external_sales TO alsaeb_api USING ((organization_id = app.current_org())) WITH CHECK ((organization_id = app.current_org()));
\unrestrict M4sFL86Pbm5w0QPdEgMj3Uhga2teknOdvFSiPNbkbVXJ7PnKfrPMpsk0PqE3u3q
\restrict cGHHhvPaLszc14DlZhUY0Vv7NfvyT5eWavrKJYlIQcXGwWXM8qe0Q8MK5D1dbD6
CREATE TABLE IF NOT EXISTS public.lead_return_log (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    lead_id uuid,
    employee_id uuid,
    returned_by uuid,
    reason text,
    returned_at timestamp with time zone DEFAULT now(),
    organization_id uuid DEFAULT '00000000-0000-0000-0000-000000000001'::uuid
);
ALTER TABLE ONLY public.lead_return_log
    ADD CONSTRAINT lead_return_log_pkey PRIMARY KEY (id);
CREATE INDEX IF NOT EXISTS idx_lead_return_log_org ON public.lead_return_log USING btree (organization_id);
CREATE INDEX IF NOT EXISTS idx_lret_emp ON public.lead_return_log USING btree (employee_id);
ALTER TABLE ONLY public.lead_return_log
    ADD CONSTRAINT lead_return_log_organization_id_fkey FOREIGN KEY (organization_id) REFERENCES public.organizations(id) ON DELETE CASCADE;
CREATE POLICY tenant_isolation ON public.lead_return_log TO alsaeb_api USING ((organization_id = app.current_org())) WITH CHECK ((organization_id = app.current_org()));
\unrestrict cGHHhvPaLszc14DlZhUY0Vv7NfvyT5eWavrKJYlIQcXGwWXM8qe0Q8MK5D1dbD6
\restrict TCihlY5GYF3ZWATP7UvifGuEushwyp7wbaJs2FlJQbdeQExgv0QSqJRcNB4xx8U
CREATE TABLE IF NOT EXISTS public.partnerships (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    requester_id uuid NOT NULL,
    partner_id uuid NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    requester_share numeric(5,2) DEFAULT 50.00 NOT NULL,
    partner_share numeric(5,2) DEFAULT 50.00 NOT NULL,
    share_all boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    accepted_at timestamp with time zone,
    ended_at timestamp with time zone,
    ended_by uuid,
    organization_id uuid DEFAULT '00000000-0000-0000-0000-000000000001'::uuid,
    CONSTRAINT partnership_not_self CHECK ((requester_id <> partner_id)),
    CONSTRAINT partnerships_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'active'::text, 'ended'::text, 'rejected'::text])))
);
ALTER TABLE ONLY public.partnerships
    ADD CONSTRAINT partnerships_pkey PRIMARY KEY (id);
CREATE INDEX IF NOT EXISTS idx_partnerships_org ON public.partnerships USING btree (organization_id);
CREATE INDEX IF NOT EXISTS idx_partnerships_partner ON public.partnerships USING btree (partner_id);
CREATE INDEX IF NOT EXISTS idx_partnerships_requester ON public.partnerships USING btree (requester_id);
CREATE INDEX IF NOT EXISTS idx_partnerships_status ON public.partnerships USING btree (status);
CREATE UNIQUE INDEX uq_partnership_active_pair ON public.partnerships USING btree (LEAST(requester_id, partner_id), GREATEST(requester_id, partner_id)) WHERE (status = ANY (ARRAY['pending'::text, 'active'::text]));
ALTER TABLE ONLY public.partnerships
    ADD CONSTRAINT partnerships_ended_by_fkey FOREIGN KEY (ended_by) REFERENCES public.employees(id) ON DELETE SET NULL;
ALTER TABLE ONLY public.partnerships
    ADD CONSTRAINT partnerships_organization_id_fkey FOREIGN KEY (organization_id) REFERENCES public.organizations(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.partnerships
    ADD CONSTRAINT partnerships_partner_id_fkey FOREIGN KEY (partner_id) REFERENCES public.employees(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.partnerships
    ADD CONSTRAINT partnerships_requester_id_fkey FOREIGN KEY (requester_id) REFERENCES public.employees(id) ON DELETE CASCADE;
CREATE POLICY tenant_isolation ON public.partnerships TO alsaeb_api USING ((organization_id = app.current_org())) WITH CHECK ((organization_id = app.current_org()));
\unrestrict TCihlY5GYF3ZWATP7UvifGuEushwyp7wbaJs2FlJQbdeQExgv0QSqJRcNB4xx8U
\restrict NnYXViW6Nlj4rdYbR0eTfUrFWCtgA31so1nvb6elqkimY2Jlo7BR1FXcyynARcw
CREATE TABLE IF NOT EXISTS public.shared_leads (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    lead_id uuid NOT NULL,
    partnership_id uuid NOT NULL,
    shared_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    organization_id uuid DEFAULT '00000000-0000-0000-0000-000000000001'::uuid
);
ALTER TABLE ONLY public.shared_leads
    ADD CONSTRAINT shared_leads_lead_id_partnership_id_key UNIQUE (lead_id, partnership_id);
ALTER TABLE ONLY public.shared_leads
    ADD CONSTRAINT shared_leads_pkey PRIMARY KEY (id);
CREATE INDEX IF NOT EXISTS idx_shared_leads_lead ON public.shared_leads USING btree (lead_id);
CREATE INDEX IF NOT EXISTS idx_shared_leads_org ON public.shared_leads USING btree (organization_id);
CREATE INDEX IF NOT EXISTS idx_shared_leads_partnership ON public.shared_leads USING btree (partnership_id);
ALTER TABLE ONLY public.shared_leads
    ADD CONSTRAINT shared_leads_lead_id_fkey FOREIGN KEY (lead_id) REFERENCES public.leads(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.shared_leads
    ADD CONSTRAINT shared_leads_organization_id_fkey FOREIGN KEY (organization_id) REFERENCES public.organizations(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.shared_leads
    ADD CONSTRAINT shared_leads_partnership_id_fkey FOREIGN KEY (partnership_id) REFERENCES public.partnerships(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.shared_leads
    ADD CONSTRAINT shared_leads_shared_by_fkey FOREIGN KEY (shared_by) REFERENCES public.employees(id) ON DELETE CASCADE;
CREATE POLICY tenant_isolation ON public.shared_leads TO alsaeb_api USING ((organization_id = app.current_org())) WITH CHECK ((organization_id = app.current_org()));
\unrestrict NnYXViW6Nlj4rdYbR0eTfUrFWCtgA31so1nvb6elqkimY2Jlo7BR1FXcyynARcw
\restrict anGRhfCa6lx56lCLZnixJcAZYWyMFALUx8Ck5CNztJhqQhRPkmxjE5eogNkIeDX
CREATE TABLE IF NOT EXISTS public.wa_access_log (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    actor_id uuid,
    action text NOT NULL,
    chat_id uuid,
    subject_id uuid,
    reason text,
    ip_address text,
    created_at timestamp with time zone DEFAULT now()
);
ALTER TABLE ONLY public.wa_access_log
    ADD CONSTRAINT wa_access_log_pkey PRIMARY KEY (id);
CREATE INDEX IF NOT EXISTS idx_wa_access_actor ON public.wa_access_log USING btree (actor_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_wa_access_subject ON public.wa_access_log USING btree (subject_id, created_at DESC);
ALTER TABLE ONLY public.wa_access_log
    ADD CONSTRAINT wa_access_log_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.employees(id) ON DELETE SET NULL;
\unrestrict anGRhfCa6lx56lCLZnixJcAZYWyMFALUx8Ck5CNztJhqQhRPkmxjE5eogNkIeDX
\restrict 1rnzoiOcF1KkciFgprj8DjkSNaE9DpVBhZnNDhaQ3IBh3Z5Gomge4YUC69tzMcU
CREATE TABLE IF NOT EXISTS public.wa_holds (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    subject_id uuid NOT NULL,
    account_id uuid,
    reason text NOT NULL,
    started_by uuid,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    ended_by uuid,
    ended_at timestamp with time zone,
    active boolean DEFAULT true NOT NULL
);
ALTER TABLE ONLY public.wa_holds
    ADD CONSTRAINT wa_holds_pkey PRIMARY KEY (id);
CREATE UNIQUE INDEX idx_wa_hold_one_active ON public.wa_holds USING btree (account_id) WHERE active;
CREATE INDEX IF NOT EXISTS idx_wa_hold_subject ON public.wa_holds USING btree (subject_id, active);
ALTER TABLE ONLY public.wa_holds
    ADD CONSTRAINT wa_holds_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.wa_accounts(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.wa_holds
    ADD CONSTRAINT wa_holds_ended_by_fkey FOREIGN KEY (ended_by) REFERENCES public.employees(id) ON DELETE SET NULL;
ALTER TABLE ONLY public.wa_holds
    ADD CONSTRAINT wa_holds_started_by_fkey FOREIGN KEY (started_by) REFERENCES public.employees(id) ON DELETE SET NULL;
ALTER TABLE ONLY public.wa_holds
    ADD CONSTRAINT wa_holds_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.employees(id) ON DELETE CASCADE;
\unrestrict 1rnzoiOcF1KkciFgprj8DjkSNaE9DpVBhZnNDhaQ3IBh3Z5Gomge4YUC69tzMcU

-- ─── أعمدة ناقصة في جداول موجودة ───

-- actions_log

-- activity_feed

-- ad_campaigns

-- admin_audit_log

-- attendance

-- bot_conversations

-- bot_messages

-- bot_outreach

-- branch_progress

-- competition_participants

-- competitions

-- custom_field_values

-- custom_fields

-- daily_highlights

-- documents

-- email_log

-- employee_purchases

-- employee_skills

-- employees

-- expenses

-- high_fives

-- hot_lead_events

-- invoices

-- job_applications

-- kpi_targets

-- lead_handoffs

-- lead_notes

-- lead_rotation_rules

-- lead_status_history

-- leaderboard

-- leads

-- listings

-- message_templates

-- mfa_audit

-- milestone_claims

-- offer_items

-- offers

-- offplan_projects

-- owners

-- personal_records

-- positions

-- power_hours

-- projects

-- push_subscriptions

-- quests

-- rate_limit_log

-- revenues

-- season_participants

-- seasons

-- store_items

-- system_error_logs

-- team_members

-- teams

-- trade_offers

-- transactions

-- user_badges

-- wa_accounts

-- wa_chats

-- wa_messages

-- webhooks

-- whatsapp_messages

-- workflows


-- ─── استكمال ثانٍ ───
-- الاستكمال الأول اتولّد بتحليل **نصي** للملف — وفاته ٣٣ عمود لأن
-- المحلل حسب إنهم موجودين. دول اتولّدوا بمقارنة قاعدة **مبنية
-- فعليًا** من الملف مع الإنتاج: البناء هو المرجع، مش القراية.
--
-- (أعمدة `organization_id` الباقية مقصود إنها مش هنا — مكانها
--  migrations/tenancy_full.sql، وده الترتيب المكتوب في CLAUDE.md:
--  السكيما الأول وبعدين الهجرات.)
ALTER TABLE documents ADD COLUMN IF NOT EXISTS note text;
ALTER TABLE employees ADD COLUMN IF NOT EXISTS last_lead_assigned_at timestamp with time zone;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS assigned_at timestamp with time zone;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS budget_currency text DEFAULT 'AED'::text;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS campaign_id uuid;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS developer text;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS followup_set_by uuid;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS hot_score integer DEFAULT 0;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS language text DEFAULT 'ar'::text;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS offplan_project_id uuid;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS priority text;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS referral_code text;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS snooze_until timestamp with time zone;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS source_detail text;
ALTER TABLE listings ADD COLUMN IF NOT EXISTS video_url text;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS lat numeric(10,7);
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS lng numeric(10,7);
ALTER TABLE projects ADD COLUMN IF NOT EXISTS is_active boolean DEFAULT true;
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS agent_commission numeric(15,2);
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS agent_commission_pct numeric(5,2);
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS company_commission_pct numeric(5,2);
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS external_sales_id uuid;
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS partner_commission numeric(15,2);
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS partner_id uuid;
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS partnership_id uuid;
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS party2_email text;
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS party2_id_number text;
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS party2_name text;
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS party2_nationality text;
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS party2_phone text;
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS party2_role text;
ALTER TABLE wa_messages ADD COLUMN IF NOT EXISTS prev_hash text;
ALTER TABLE wa_messages ADD COLUMN IF NOT EXISTS row_hash text;


-- ═══════════════════════════════════════════════════════════════
--  app_settings + account_devices + employees_lead_report()
--  (نسخة من migrations/agent_mode_devices_report.sql — التركيب
--   الجديد لازم ياخدهم من غير ما يشغّل الترحيلات واحدة واحدة)
-- ═══════════════════════════════════════════════════════════════
-- ═══════════════════════════════════════════════════════════════════
--  ٣ حاجات في ترحيل واحد — كلهم آمنين لإعادة التشغيل
-- ═══════════════════════════════════════════════════════════════════
--   ١. app_settings      — مفاتيح إعدادات عامة (منها وضع الوكيل)
--   ٢. account_devices   — أجهزة كل حساب (٤ لكل حساب)
--   ٣. employees_lead_report() — تقرير الليدز بتجميع SQL بدل سحب
--      ١٠ آلاف صف للتطبيق كل ٥ ثواني
-- ═══════════════════════════════════════════════════════════════════


-- ─────────────────────────────────────────────────────────────
--  ١. إعدادات عامة
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS app_settings (
  key         TEXT PRIMARY KEY,
  value       JSONB NOT NULL DEFAULT '{}'::jsonb,
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_by  UUID
);

COMMENT ON TABLE app_settings IS
  'مفاتيح إعدادات على مستوى النظام. القيمة JSONB عشان المفتاح الواحد ياخد أكتر من حقل من غير ترحيل جديد.';

-- وضع الوكيل. `active` = بيوزّع ويسحب. `observe` = بيتفرّج ويتعلّم بس.
--
-- ⚠️ الافتراضي `observe` عن قصد: التوزيع والسحب التلقائي بيحرّكوا
-- ليدز من تحت إيد الموظف وهو شغّال عليها. السلوك ده لازم يبقى قرار
-- صريح، مش حاجة بتشتغل لوحدها بعد الترحيل.
INSERT INTO app_settings (key, value)
VALUES ('agent_mode', '{"mode":"observe"}'::jsonb)
ON CONFLICT (key) DO NOTHING;


-- ─────────────────────────────────────────────────────────────
--  ٢. أجهزة الحساب — ٤ لكل حساب
-- ─────────────────────────────────────────────────────────────
--  الحساب بيفتح من الموبايل والكمبيوتر والتابلت في نفس الوقت.
--  الجدول ده **مابيمنعش** الدخول — بيتتبّع الأجهزة عشان:
--    • حدود المعدّل تتحسب لكل جهاز مش للحساب كله (جهازين على نفس
--      الحساب كانوا بياكلوا حصة بعض ويرجّعوا 429 = الشاشة بتقف)
--    • الأدمن يشوف الموظف فاتح من فين
--  الجهاز الخامس بيزقّ أقدم واحد بره (LRU) — الحد ٤، والدخول
--  مابيتمنعش أبدًا.
CREATE TABLE IF NOT EXISTS account_devices (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id  UUID NOT NULL,
  device_id    TEXT NOT NULL,
  label        TEXT,
  user_agent   TEXT,
  first_seen   TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_seen    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (employee_id, device_id)
);

CREATE INDEX IF NOT EXISTS idx_account_devices_emp
  ON account_devices (employee_id, last_seen DESC);

COMMENT ON TABLE account_devices IS
  'أجهزة كل حساب — ٤ كحد أقصى (LRU). مابيمنعش الدخول، بيفصل حدود المعدّل بين الأجهزة.';


-- تسجيل جهاز + تشذيب اللي زاد عن ٤. نداء واحد بدل ٣.
CREATE OR REPLACE FUNCTION touch_account_device(
  p_employee UUID,
  p_device   TEXT,
  p_ua       TEXT DEFAULT NULL,
  p_max      INT  DEFAULT 4
) RETURNS INT AS $$
DECLARE
  n INT;
BEGIN
  INSERT INTO account_devices (employee_id, device_id, user_agent)
  VALUES (p_employee, p_device, left(coalesce(p_ua, ''), 300))
  ON CONFLICT (employee_id, device_id)
  DO UPDATE SET last_seen = now(),
                user_agent = coalesce(left(p_ua, 300), account_devices.user_agent);

  -- الأقدم استخدامًا بيتشال. الجهاز اللي بيشتغل دلوقتي عمره ما
  -- هيتشال لأنه لسه اتحدّث last_seen فوق.
  DELETE FROM account_devices
   WHERE employee_id = p_employee
     AND id NOT IN (
       SELECT id FROM account_devices
        WHERE employee_id = p_employee
        ORDER BY last_seen DESC
        LIMIT p_max);

  SELECT count(*) INTO n FROM account_devices WHERE employee_id = p_employee;
  RETURN n;
END;
$$ LANGUAGE plpgsql;


-- ─────────────────────────────────────────────────────────────
--  ٣. تقرير ليدز الموظفين — تجميع في القاعدة
-- ─────────────────────────────────────────────────────────────
--  المسار `/api/admin/employees/report` كان بيسحب **كل** صفوف
--  `leads` (صفحتين × ١٠٠٠٠ صف) ويعدّهم في بايثون. والشريط الجانبي
--  في شاشة الليدز بينده المسار ده **كل ٥ ثواني** لكل أدمن/مدير
--  فاتح النظام — يعني القاعدة بتطلّع ٢٠ ألف صف على الشبكة كل ٥
--  ثواني لكل مستخدم. ده كان أكبر مصدر بطء في النظام كله.
--
--  التجميع هنا بيرجّع صف لكل (موظف، حالة) — عشرات الصفوف مش عشرات
--  الآلاف. الفهرس تحت بيخلّيها مسح فهرس واحد.
CREATE INDEX IF NOT EXISTS idx_leads_assigned_status_active
  ON leads (assigned_to, status) WHERE is_active;

CREATE OR REPLACE FUNCTION employees_lead_report()
RETURNS TABLE (assigned_to UUID, status TEXT, n BIGINT) AS $$
  SELECT l.assigned_to, l.status::text, count(*)
    FROM leads l
   WHERE l.is_active
   GROUP BY 1, 2;
$$ LANGUAGE sql STABLE;

COMMENT ON FUNCTION employees_lead_report() IS
  'عدد الليدز لكل (موظف، حالة). بديل سحب ١٠ آلاف صف للتطبيق في /api/admin/employees/report.';


-- ═══════════════════════════════════════════════════════════════════
--  assigned_at لازم يبقى مكتوب دايمًا لأي ليد متعيّن
-- ═══════════════════════════════════════════════════════════════════
--
--  ⚠️ **السبب — باگ اتكشف في التحقق على الإنتاج، مش نظري:**
--
--  ترتيب ليدز الموظف بقى `order=assigned_at.desc,created_at.desc`.
--  في بوستجرس، `DESC` افتراضيه **NULLS FIRST** — يعني أي ليد
--  `assigned_at` بتاعه فاضي بيطلع **فوق** الليدز اللي وصلت الموظف
--  حالاً. ده عكس المطلوب بالظبط.
--
--  وماينفعش نتصرّف من التطبيق: `postgrest-py` بتاعت النسخة دي بتعرف
--  تكتب `.nullsfirst` بس — مافيش طريقة تخرّج `nullslast` من الباني.
--  (اتأكدنا من `inspect.getsource` جوّه الكونتينر.)
--
--  فالحل إن الحالة دي **مايبقالهاش وجود**: أي ليد متعيّن بيبقى
--  `assigned_at` بتاعه مكتوب. والضمانة تريجر في القاعدة مش سطر في
--  كل مسار — عشان مسار رابع جديد مايفوّتهاش.

-- ── ١. التريجر ──
CREATE OR REPLACE FUNCTION stamp_lead_assigned_at()
RETURNS TRIGGER AS $$
BEGIN
  -- الليد بيتعيّن لحد جديد → نختمه بوقت التعيين.
  IF NEW.assigned_to IS NOT NULL
     AND (TG_OP = 'INSERT'
          OR OLD.assigned_to IS DISTINCT FROM NEW.assigned_to) THEN
    -- ⚠️ `coalesce` مش إسناد مباشر: لو اللي بيعيّن بعت `assigned_at`
    -- بنفسه (زي `create_lead`) بنحترم قيمته. التريجر بيغطّي الناسي،
    -- مش بيلغي اللي فاكر.
    NEW.assigned_at := coalesce(NEW.assigned_at, now());

  -- تعديل عادي على ليد متعيّن و`assigned_at` فاضي (بيانات قديمة) →
  -- نملاه من تاريخ الإنشاء. مش من `now()` — الليد ده مش وصل الموظف
  -- دلوقتي، وختمه بالنهاردة كان هيقفّزه لأول القايمة بالغلط.
  ELSIF NEW.assigned_to IS NOT NULL AND NEW.assigned_at IS NULL THEN
    NEW.assigned_at := NEW.created_at;

  -- الليد رجع للبول → الختم يتشال معاه.
  ELSIF NEW.assigned_to IS NULL THEN
    NEW.assigned_at := NULL;
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_stamp_lead_assigned_at ON leads;
CREATE TRIGGER trg_stamp_lead_assigned_at
  BEFORE INSERT OR UPDATE OF assigned_to, assigned_at ON leads
  FOR EACH ROW EXECUTE FUNCTION stamp_lead_assigned_at();

-- ── ٢. تعويض البيانات القديمة ──
--  آمن لإعادة التشغيل، وبيلمس الصفوف الناقصة بس. وقت الترحيل ده
--  كان العدد **صفر** على الإنتاج (كل ليد متعيّن كان مختوم فعلاً) —
--  السطر موجود عشان التركيبات التانية والبيانات المستوردة.
UPDATE leads
   SET assigned_at = created_at
 WHERE assigned_to IS NOT NULL
   AND assigned_at IS NULL;

-- ── ٣. فهرس الترتيب ──
--  ترتيب الموظف بيمشي على (assigned_to, assigned_at DESC).
CREATE INDEX IF NOT EXISTS idx_leads_assigned_to_assigned_at
  ON leads (assigned_to, assigned_at DESC) WHERE is_active;

-- 2026_09_22: أنواع أكشن كان الكود بيكتبها والإدخال بيفشل بصمت
DO $$ BEGIN ALTER TYPE action_type ADD VALUE IF NOT EXISTS 'lead_transferred'; EXCEPTION WHEN others THEN NULL; END $$;
DO $$ BEGIN ALTER TYPE action_type ADD VALUE IF NOT EXISTS 'lead_returned'; EXCEPTION WHEN others THEN NULL; END $$;
DO $$ BEGIN ALTER TYPE action_type ADD VALUE IF NOT EXISTS 'minigame'; EXCEPTION WHEN others THEN NULL; END $$;

-- 2026_09_22: الفرق الخاصة
DO $$ BEGIN ALTER TABLE teams ADD COLUMN IF NOT EXISTS is_private BOOLEAN NOT NULL DEFAULT false; EXCEPTION WHEN others THEN NULL; END $$;

-- Preserve the source timestamp exactly, including NULL for undated historical prices.
-- This does not infer a price change from the import date or backfill existing data.
ALTER TABLE listings ADD COLUMN IF NOT EXISTS price_recorded_at timestamptz;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS price_recorded_at timestamptz;
