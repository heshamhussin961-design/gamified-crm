-- Integrate dated, idempotent receipts with the transaction-finance trigger.
-- Preserve legacy rows, RLS, pending-sync reconciliation and receipt identity.
-- No backfill, DDL on customer records, grants or changes to earlier migrations.
CREATE OR REPLACE FUNCTION public.deal_finance_post() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, public AS $$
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
  -- Only a matching org-scoped, pending, locked RPC receipt owns this posting.
  -- A normal change, including a request_key collection, still posts atomically here.
  IF TG_OP = 'UPDATE' AND received > coalesce(OLD.collected_amount, 0)
      AND NEW.collection_history IS DISTINCT FROM OLD.collection_history
      AND NEW.organization_id = app.current_org()
      AND NEW.status = OLD.status AND NEW.commission_amount = OLD.commission_amount
      AND NEW.lead_id IS NOT DISTINCT FROM OLD.lead_id
      AND NEW.currency IS NOT DISTINCT FROM OLD.currency
      AND EXISTS (
          SELECT 1 FROM public.commission_receipts AS r
           WHERE r.organization_id=NEW.organization_id AND r.transaction_id=NEW.id
             AND r.reference=(NEW.collection_history -> -1 ->> 'receipt_reference')
             AND NOT r.revenue_synced AND r.currency=NEW.currency
             AND r.lead_id IS NOT DISTINCT FROM NEW.lead_id
             AND r.prior_amount=coalesce(OLD.collected_amount,0)
             AND r.amount=received-r.prior_amount AND r.paid_on=NEW.collected_date
      ) THEN
    RETURN NEW;
  END IF;
  INSERT INTO revenues AS ledger
    (organization_id,transaction_id,lead_id,created_by,category,label,
     amount,paid_amount,currency,status,entry_date,paid_date,payment_method)
  VALUES
    (NEW.organization_id,NEW.id,NEW.lead_id,NEW.agent_id,
     CASE WHEN NEW.type='rent' THEN 'rent_commission' ELSE 'sale_commission' END,
     coalesce(nullif(NEW.property_title,''),'عمولة صفقة'), commission,received,NEW.currency,
     CASE WHEN received=commission THEN 'paid' ELSE 'pending' END,
     coalesce(NEW.contract_date,(NEW.created_at AT TIME ZONE 'Asia/Dubai')::date),
     NEW.collected_date,NEW.payment_method)
  ON CONFLICT (transaction_id) DO UPDATE SET
    category=excluded.category, label=excluded.label, lead_id=excluded.lead_id,
    amount=excluded.amount, currency=excluded.currency, paid_amount=excluded.paid_amount, status=excluded.status,
    entry_date=excluded.entry_date, paid_date=excluded.paid_date, payment_method=excluded.payment_method
  WHERE ledger.organization_id=excluded.organization_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Ledger scope mismatch' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.collect_commission_receipt(
    p_transaction_id uuid, p_reference text, p_amount numeric, p_expected numeric,
    p_date date, p_method text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, public
AS $receipt$
DECLARE
    scope_id uuid := app.current_org();
    tx public.transactions%ROWTYPE;
    previous public.commission_receipts%ROWTYPE;
    repeated boolean := false;
    synced boolean := false;
    state_code text;
    balance numeric;
    history jsonb;
    legacy_day date;
    post_date date := coalesce(p_date, (now() AT TIME ZONE 'Asia/Dubai')::date);
BEGIN
    IF scope_id IS NULL THEN RETURN jsonb_build_object('outcome','missing'); END IF;
    IF p_reference IS NULL OR p_reference COLLATE "C" !~ '^[A-Z0-9][A-Z0-9._/-]{2,63}$'
        OR p_amount IS NULL OR p_amount <= 0 OR p_amount >= 10000000000000
        OR p_amount <> round(p_amount,2) OR p_expected IS NULL OR p_expected < 0
        OR p_expected >= 10000000000000 OR p_expected <> round(p_expected,2)
        OR length(p_method) > 80 THEN
        RETURN jsonb_build_object('outcome','invalid');
    END IF;
    SELECT * INTO tx FROM public.transactions
      WHERE id = p_transaction_id AND organization_id = scope_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('outcome','missing'); END IF;
    IF tx.status IS NULL OR tx.status NOT IN ('approved','completed')
       OR tx.payment_status = 'cancelled' OR tx.currency IS NULL
       OR tx.commission_amount IS NULL OR tx.commission_amount <= 0
       OR coalesce(tx.collected_amount,0) NOT BETWEEN 0 AND tx.commission_amount THEN
        RETURN jsonb_build_object('outcome','conflict');
    END IF;
    SELECT * INTO previous FROM public.commission_receipts
       WHERE organization_id=scope_id AND reference=p_reference;
    IF FOUND THEN
        IF previous.transaction_id <> tx.id OR previous.amount <> p_amount
           OR previous.lead_id IS DISTINCT FROM tx.lead_id OR previous.currency <> tx.currency
           OR previous.prior_amount + previous.amount > coalesce(tx.collected_amount, 0) THEN
            RETURN jsonb_build_object('outcome','conflict');
        END IF;
        repeated := true;
        synced := previous.revenue_synced;
    ELSE
        balance := coalesce(tx.collected_amount,0) + p_amount;
        IF coalesce(tx.collected_amount,0) <> p_expected OR balance > tx.commission_amount
           OR tx.payment_status = 'collected' THEN
            RETURN jsonb_build_object('outcome','conflict');
        END IF;
        -- Preserve the original dated balance when a legacy row has no itemization.
        history := coalesce(tx.collection_history,'[]'::jsonb);
        IF jsonb_typeof(history) <> 'array' THEN
            RETURN jsonb_build_object('outcome','conflict');
        END IF;
        IF jsonb_array_length(history)=0 AND p_expected>0 THEN
            legacy_day := coalesce(tx.collected_date,tx.contract_date,(tx.created_at AT TIME ZONE 'Asia/Dubai')::date);
            IF legacy_day IS NULL THEN RETURN jsonb_build_object('outcome','conflict'); END IF;
            history := jsonb_build_array(jsonb_build_object('date',legacy_day,'amount',p_expected::text));
        END IF;
        IF EXISTS (SELECT 1 FROM jsonb_array_elements(history) h
                   WHERE h->>'date' IS NULL OR h->>'amount' IS NULL
                      OR (h->>'amount')::numeric <= 0 OR (h->>'date')::date IS NULL)
           OR (SELECT coalesce(sum((h->>'amount')::numeric),0) FROM jsonb_array_elements(history) h) <> p_expected THEN
            RETURN jsonb_build_object('outcome','conflict');
        END IF;
        history := history || jsonb_build_array(jsonb_build_object(
            'date',post_date,'amount',p_amount::text,'method',p_method,'receipt_reference',p_reference));
        INSERT INTO public.commission_receipts
            (organization_id,reference,transaction_id,lead_id,amount,prior_amount,currency,paid_on,payment_method)
        VALUES (scope_id,p_reference,tx.id,tx.lead_id,p_amount,p_expected,tx.currency,post_date,p_method)
        ON CONFLICT (organization_id,reference) DO NOTHING;
        IF NOT FOUND THEN RETURN jsonb_build_object('outcome','conflict'); END IF;
        UPDATE public.transactions SET collection_history=history, collected_amount=balance, collected_date=post_date,
            payment_status=CASE WHEN balance=commission_amount THEN 'collected' ELSE 'partial' END,
            payment_method=coalesce(p_method,payment_method), updated_at=now()
        WHERE id=p_transaction_id AND organization_id=scope_id AND coalesce(collected_amount,0)=p_expected
        RETURNING * INTO tx;
        IF NOT FOUND THEN RAISE EXCEPTION 'Receipt update not confirmed'; END IF;
    END IF;

    -- Keep the existing full-commission pending/paid convention. An accounting error rolls
    -- back only this subtransaction and leaves a durable pending receipt for explicit replay.
    IF NOT synced THEN
        BEGIN
            INSERT INTO public.revenues AS ledger
                (organization_id,transaction_id,lead_id,category,label,amount,currency,status,entry_date,created_by,
                 paid_amount,paid_date,payment_method)
            VALUES (scope_id,tx.id,tx.lead_id,
                CASE WHEN tx.type='rent' THEN 'rent_commission' ELSE 'sale_commission' END,
                coalesce(nullif(tx.property_title,''),nullif(left(tx.notes,80),''),'عمولة صفقة'),
                tx.commission_amount,tx.currency,
                CASE WHEN tx.payment_status='collected' THEN 'paid' ELSE 'pending' END,
                coalesce(tx.contract_date,(tx.created_at AT TIME ZONE 'Asia/Dubai')::date),
                tx.agent_id,tx.collected_amount,tx.collected_date,tx.payment_method)
            ON CONFLICT (transaction_id) DO UPDATE SET
                lead_id=excluded.lead_id, category=excluded.category, label=excluded.label,
                amount=excluded.amount, currency=excluded.currency, status=excluded.status,
                entry_date=excluded.entry_date, created_by=excluded.created_by,
                paid_amount=excluded.paid_amount,paid_date=excluded.paid_date,payment_method=excluded.payment_method
            WHERE ledger.organization_id = scope_id
              AND (ledger.lead_id IS NULL OR ledger.lead_id=excluded.lead_id);
            IF NOT FOUND THEN RAISE EXCEPTION 'Revenue association not confirmed'; END IF;
            synced := true;
        EXCEPTION WHEN OTHERS THEN
            GET STACKED DIAGNOSTICS state_code = RETURNED_SQLSTATE;
            synced := false;
        END;
        UPDATE public.commission_receipts SET revenue_synced=synced, sync_error_state=state_code
          WHERE organization_id=scope_id AND transaction_id=tx.id AND NOT revenue_synced
            AND lead_id IS NOT DISTINCT FROM tx.lead_id AND currency=tx.currency;
        IF NOT FOUND THEN RAISE EXCEPTION 'Receipt outcome not recorded'; END IF;
    END IF;
    RETURN jsonb_build_object('outcome','ok','transaction',jsonb_build_object(
        'id',tx.id,'commission_amount',tx.commission_amount,'collected_amount',tx.collected_amount,
        'payment_status',tx.payment_status,'collected_date',tx.collected_date),
        'receipt',jsonb_build_object('reference',p_reference,'duplicate',repeated,'revenue_synced',synced));
END $receipt$;
