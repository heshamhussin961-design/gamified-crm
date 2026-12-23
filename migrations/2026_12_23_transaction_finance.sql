-- No UPDATE/backfill. Existing balances are reconciled on read. New writes post
-- their linked ledger entry in the same DB statement, under the caller's role.
-- On a fresh schema_local bootstrap tenancy_full.sql can still be pending.
ALTER TABLE transactions
  ADD COLUMN IF NOT EXISTS organization_id uuid REFERENCES organizations(id) ON DELETE CASCADE
      DEFAULT '00000000-0000-0000-0000-000000000001',
  ADD COLUMN IF NOT EXISTS finance_revision bigint NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS request_key uuid,
  ADD COLUMN IF NOT EXISTS request_actor uuid,
  ADD COLUMN IF NOT EXISTS request_signature text,
  ADD COLUMN IF NOT EXISTS collection_history jsonb NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE revenues
  ADD COLUMN IF NOT EXISTS organization_id uuid REFERENCES organizations(id) ON DELETE CASCADE
      DEFAULT '00000000-0000-0000-0000-000000000001',
  ADD COLUMN IF NOT EXISTS paid_amount numeric(15,2),
  ADD COLUMN IF NOT EXISTS paid_date date,
  -- The FK is SET NULL on deletion. Keep the cancelled entry identifiable.
  ADD COLUMN IF NOT EXISTS reversed_transaction_id uuid,
  ADD COLUMN IF NOT EXISTS request_key uuid,
  ADD COLUMN IF NOT EXISTS request_signature text;

ALTER TABLE expenses
  ADD COLUMN IF NOT EXISTS organization_id uuid REFERENCES organizations(id) ON DELETE CASCADE
      DEFAULT '00000000-0000-0000-0000-000000000001',
  ADD COLUMN IF NOT EXISTS request_key uuid,
  ADD COLUMN IF NOT EXISTS request_signature text;

CREATE UNIQUE INDEX IF NOT EXISTS idx_revenues_transaction_unique ON revenues(transaction_id);
CREATE UNIQUE INDEX IF NOT EXISTS transactions_request_uq ON transactions(organization_id,request_actor,request_key)
  WHERE request_key IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS revenues_request_uq ON revenues(organization_id,created_by,request_key)
  WHERE request_key IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS expenses_request_uq ON expenses(organization_id,created_by,request_key)
  WHERE request_key IS NOT NULL;

CREATE OR REPLACE FUNCTION deal_finance_before_write() RETURNS trigger
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.collected_amount > 0 OR OLD.payment_status = 'collected' THEN
      RAISE EXCEPTION 'Cancel a collected transaction instead of deleting its receipts' USING ERRCODE='23514';
    END IF;
    IF EXISTS (SELECT 1 FROM revenues WHERE transaction_id = OLD.id
               AND organization_id IS DISTINCT FROM OLD.organization_id) THEN
      RAISE EXCEPTION 'Ledger scope mismatch' USING ERRCODE='23514';
    END IF;
    UPDATE revenues SET status='cancelled',reversed_transaction_id=OLD.id
      WHERE transaction_id=OLD.id AND organization_id=OLD.organization_id;
    RETURN OLD;
  END IF;
  IF OLD.organization_id IS DISTINCT FROM NEW.organization_id THEN
    RAISE EXCEPTION 'Transaction scope cannot change' USING ERRCODE='23514';
  END IF;
  IF OLD.status='cancelled' AND NEW.status IS DISTINCT FROM OLD.status THEN
    RAISE EXCEPTION 'Cancelled transactions cannot be reopened' USING ERRCODE='23514';
  END IF;
  NEW.finance_revision := OLD.finance_revision+1;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION deal_finance_post() RETURNS trigger
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
DECLARE
  commission numeric := coalesce(NEW.commission_amount,0);
  received numeric := coalesce(NEW.collected_amount,0);
BEGIN
  IF NEW.organization_id IS NULL THEN
    RAISE EXCEPTION 'Missing transaction scope' USING ERRCODE='23514';
  END IF;
  IF NEW.status IS NULL OR NEW.status NOT IN ('approved','completed') THEN
    UPDATE revenues SET status='cancelled'
      WHERE transaction_id=NEW.id AND organization_id=NEW.organization_id AND status IS DISTINCT FROM 'cancelled';
    RETURN NEW;
  END IF;
  IF NEW.payment_status='collected' AND received=0 THEN
    received := commission;
  END IF;
  IF received < 0 OR commission < received THEN
    RAISE EXCEPTION 'Invalid commission balance' USING ERRCODE='23514';
  END IF;
  INSERT INTO revenues AS ledger
    (organization_id,transaction_id,lead_id,created_by,category,label,
     amount,paid_amount,status,entry_date,paid_date,payment_method)
  VALUES
    (NEW.organization_id,NEW.id,NEW.lead_id,NEW.agent_id,
     CASE WHEN NEW.type='rent' THEN 'rent_commission' ELSE 'sale_commission' END,
     coalesce(nullif(NEW.property_title,''),'عمولة صفقة'), commission,received,
     CASE WHEN received=commission THEN 'paid' ELSE 'pending' END,
     coalesce(NEW.contract_date,(NEW.created_at AT TIME ZONE 'Asia/Dubai')::date),
     NEW.collected_date,NEW.payment_method)
  ON CONFLICT (transaction_id) DO UPDATE SET
    category=excluded.category, label=excluded.label, lead_id=excluded.lead_id,
    amount=excluded.amount, paid_amount=excluded.paid_amount, status=excluded.status,
    entry_date=excluded.entry_date, paid_date=excluded.paid_date, payment_method=excluded.payment_method
  WHERE ledger.organization_id=excluded.organization_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Ledger scope mismatch' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS deal_finance_before ON transactions;
CREATE TRIGGER deal_finance_before BEFORE UPDATE OR DELETE ON transactions
  FOR EACH ROW EXECUTE FUNCTION deal_finance_before_write();
DROP TRIGGER IF EXISTS deal_finance_after ON transactions;
CREATE TRIGGER deal_finance_after AFTER INSERT OR UPDATE ON transactions
  FOR EACH ROW EXECUTE FUNCTION deal_finance_post();
