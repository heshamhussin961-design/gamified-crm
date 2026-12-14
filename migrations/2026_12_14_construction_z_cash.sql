-- One ledger entry per cash event. The project revision and its posting commit together.
ALTER TABLE public.revenues
    ADD COLUMN construction_site_id uuid,
    ADD COLUMN construction_record_id uuid,
    ADD CONSTRAINT revenues_construction_pair CHECK (
        (construction_site_id IS NULL AND construction_record_id IS NULL) OR
        (organization_id IS NOT NULL AND construction_site_id IS NOT NULL AND construction_record_id IS NOT NULL)
    ),
    ADD CONSTRAINT revenues_construction_fk
        FOREIGN KEY (organization_id, construction_site_id, construction_record_id)
        REFERENCES public.construction_records (organization_id, site_id, id),
    ADD CONSTRAINT revenues_construction_once
        UNIQUE (organization_id, construction_site_id, construction_record_id);

ALTER TABLE public.expenses
    ADD COLUMN construction_site_id uuid,
    ADD COLUMN construction_record_id uuid,
    ADD CONSTRAINT expenses_construction_pair CHECK (
        (construction_site_id IS NULL AND construction_record_id IS NULL) OR
        (organization_id IS NOT NULL AND construction_site_id IS NOT NULL AND construction_record_id IS NOT NULL)
    ),
    ADD CONSTRAINT expenses_construction_fk
        FOREIGN KEY (organization_id, construction_site_id, construction_record_id)
        REFERENCES public.construction_records (organization_id, site_id, id),
    ADD CONSTRAINT expenses_construction_once
        UNIQUE (organization_id, construction_site_id, construction_record_id);

CREATE FUNCTION public.construction_post_cash(r public.construction_records)
RETURNS void LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
DECLARE
    caption text;
    value_aed numeric := (r.details->>'amount')::numeric;
    paid_on date := (r.details->>'date')::date;
BEGIN
    IF value_aed IS NULL OR value_aed <= 0 OR paid_on IS NULL OR
       paid_on > (now() AT TIME ZONE 'Asia/Dubai')::date THEN
        RAISE EXCEPTION 'Invalid construction cash event';
    END IF;
    SELECT (s.details->>'title') || ' · ' || (r.details->>'title') INTO STRICT caption
      FROM public.construction_sites s WHERE s.organization_id=r.organization_id AND s.id=r.site_id;

    IF r.kind='payment' THEN
        INSERT INTO public.revenues (organization_id, construction_site_id, construction_record_id,
            label, category, amount, currency, entry_date, payment_method, status, created_by)
        VALUES (r.organization_id, r.site_id, r.id, caption, 'other', value_aed, 'AED',
                paid_on, r.details->>'method', 'paid', r.created_by)
        ON CONFLICT ON CONSTRAINT revenues_construction_once DO UPDATE
           SET label=excluded.label, amount=excluded.amount, entry_date=excluded.entry_date,
               payment_method=excluded.payment_method;
    ELSIF r.kind IN ('subpay','disbursement') THEN
        INSERT INTO public.expenses (organization_id, construction_site_id, construction_record_id,
            label, category, amount, currency, expense_date, payment_method, status, created_by)
        VALUES (r.organization_id, r.site_id, r.id, caption, 'other', value_aed, 'AED',
                paid_on, r.details->>'method', 'paid', r.created_by)
        ON CONFLICT ON CONSTRAINT expenses_construction_once DO UPDATE
           SET label=excluded.label, amount=excluded.amount, expense_date=excluded.expense_date,
               payment_method=excluded.payment_method;
    END IF;
END;
$$;
REVOKE ALL ON FUNCTION public.construction_post_cash(public.construction_records) FROM PUBLIC;

-- Existing receipts and subcontract payments were already marked as actual cash.
DO $$
DECLARE
    item public.construction_records;
BEGIN
    FOR item IN SELECT * FROM public.construction_records WHERE kind IN ('payment','subpay','disbursement')
    LOOP
        PERFORM public.construction_post_cash(item);
    END LOOP;
END;
$$;

CREATE FUNCTION public.construction_sync_cash() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='UPDATE' AND OLD.kind IS DISTINCT FROM NEW.kind THEN
        RAISE EXCEPTION 'Cannot change construction record type';
    END IF;
    IF NEW.kind IN ('payment','subpay','disbursement') THEN
        PERFORM public.construction_post_cash(NEW);
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER construction_cash AFTER INSERT OR UPDATE ON public.construction_records
FOR EACH ROW EXECUTE FUNCTION public.construction_sync_cash();

-- Prevent manual ledger changes, including via other writers outside Flask.
CREATE FUNCTION public.construction_protect_cash() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF pg_trigger_depth() = 1 AND
       ((TG_OP <> 'INSERT' AND OLD.construction_record_id IS NOT NULL) OR
        (TG_OP <> 'DELETE' AND NEW.construction_record_id IS NOT NULL)) THEN
        RAISE EXCEPTION 'Edit this cash event in its construction project';
    END IF;
    IF TG_OP='DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER revenues_construction_lock BEFORE INSERT OR UPDATE OR DELETE ON public.revenues
FOR EACH ROW EXECUTE FUNCTION public.construction_protect_cash();
CREATE TRIGGER expenses_construction_lock BEFORE INSERT OR UPDATE OR DELETE ON public.expenses
FOR EACH ROW EXECUTE FUNCTION public.construction_protect_cash();
