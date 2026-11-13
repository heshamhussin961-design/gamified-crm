-- App review identities are NOT employees and cannot enter any allocation queue.
-- Only the server's direct PostgreSQL connection can read this fixture store.
CREATE TABLE IF NOT EXISTS mobile_review_accounts (
  user_id uuid PRIMARY KEY,
  email text NOT NULL UNIQUE,
  active boolean NOT NULL DEFAULT false,
  state jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE mobile_review_accounts ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON mobile_review_accounts FROM PUBLIC;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='alsaeb_api') THEN
    REVOKE ALL ON mobile_review_accounts FROM alsaeb_api;
  END IF;
END $$;
