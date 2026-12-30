-- R4 review only. Requires organization-aware transactions, revenues and app.current_org().
-- Apply with the normal migration runner in an authorized environment, never via app startup.
CREATE TABLE IF NOT EXISTS public.commission_receipts (
    organization_id uuid NOT NULL,
    reference text NOT NULL CHECK (reference COLLATE "C" ~ '^[A-Z0-9][A-Z0-9._/-]{2,63}$'),
    transaction_id uuid NOT NULL REFERENCES public.transactions(id) ON DELETE RESTRICT,
    lead_id uuid,
    amount numeric(15,2) NOT NULL CHECK (amount > 0),
    prior_amount numeric(15,2) NOT NULL CHECK (prior_amount >= 0),
    currency text NOT NULL,
    paid_on date NOT NULL,
    payment_method text,
    posted_at timestamptz NOT NULL DEFAULT now(),
    revenue_synced boolean NOT NULL DEFAULT false,
    sync_error_state varchar(5),
    PRIMARY KEY (organization_id, reference)
);
CREATE INDEX IF NOT EXISTS commission_receipts_transaction
    ON public.commission_receipts (organization_id, transaction_id);
ALTER TABLE public.commission_receipts ENABLE ROW LEVEL SECURITY;
DO $policy$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public'
                   AND tablename='commission_receipts' AND policyname='receipt_organization') THEN
        CREATE POLICY receipt_organization ON public.commission_receipts
          USING (organization_id = app.current_org())
          WITH CHECK (organization_id = app.current_org());
    END IF;
END $policy$;

-- The caller's existing access is required. No elevation, no client-supplied tenant.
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
    post_date date := coalesce(p_date, current_date);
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
        INSERT INTO public.commission_receipts
            (organization_id,reference,transaction_id,lead_id,amount,prior_amount,currency,paid_on,payment_method)
        VALUES (scope_id,p_reference,tx.id,tx.lead_id,p_amount,p_expected,tx.currency,post_date,p_method)
        ON CONFLICT (organization_id,reference) DO NOTHING;
        IF NOT FOUND THEN RETURN jsonb_build_object('outcome','conflict'); END IF;
        UPDATE public.transactions SET collected_amount=balance, collected_date=post_date,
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
                (organization_id,transaction_id,lead_id,category,label,amount,currency,status,entry_date,created_by)
            VALUES (scope_id,tx.id,tx.lead_id,
                CASE WHEN tx.type='rent' THEN 'rent_commission' ELSE 'sale_commission' END,
                coalesce(nullif(tx.property_title,''),nullif(left(tx.notes,80),''),'عمولة صفقة'),
                tx.commission_amount,tx.currency,
                CASE WHEN tx.payment_status='collected' THEN 'paid' ELSE 'pending' END,
                tx.collected_date,tx.agent_id)
            ON CONFLICT (transaction_id) DO UPDATE SET
                lead_id=excluded.lead_id, category=excluded.category, label=excluded.label,
                amount=excluded.amount, currency=excluded.currency, status=excluded.status,
                entry_date=excluded.entry_date, created_by=excluded.created_by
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

-- The review action never submits a payment amount, even for a fully collected sale.
CREATE OR REPLACE FUNCTION public.reconcile_commission_receipt(
    p_transaction_id uuid, p_reference text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, public
AS $review$
DECLARE
    scope_id uuid := app.current_org();
    posted public.commission_receipts%ROWTYPE;
    result jsonb;
BEGIN
    PERFORM id FROM public.transactions
      WHERE organization_id=scope_id AND id=p_transaction_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('outcome','missing'); END IF;
    SELECT * INTO posted FROM public.commission_receipts
      WHERE organization_id=scope_id AND transaction_id=p_transaction_id AND reference=p_reference
      FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('outcome','missing'); END IF;
    result := public.collect_commission_receipt(
        posted.transaction_id,posted.reference,posted.amount,posted.prior_amount,NULL,NULL);
    IF result->>'outcome'='ok' AND (result #>> '{receipt,duplicate}') IS DISTINCT FROM 'true' THEN
        RAISE EXCEPTION 'No new credits in reconciliation';
    END IF;
    RETURN result;
END $review$;
