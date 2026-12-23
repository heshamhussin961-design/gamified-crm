-- Undated historical records stay undated. Price changes from any writer, including
-- the catalogue importer, get a timestamp independent of general description edits.
ALTER TABLE listings ADD COLUMN IF NOT EXISTS price_recorded_at timestamptz;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS price_recorded_at timestamptz;

CREATE OR REPLACE FUNCTION record_inventory_price_time() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER AS $$
BEGIN
  IF TG_TABLE_NAME = 'listings' THEN
    IF TG_OP = 'INSERT' OR (NEW.price, NEW.currency) IS DISTINCT FROM (OLD.price, OLD.currency) THEN
      NEW.price_recorded_at := CASE WHEN NEW.price > 0 THEN clock_timestamp() END;
    END IF;
  ELSIF TG_OP = 'INSERT' OR NEW.price_from IS DISTINCT FROM OLD.price_from THEN
    NEW.price_recorded_at := CASE WHEN NEW.price_from > 0 THEN clock_timestamp() END;
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS listing_price_recorded ON listings;
CREATE TRIGGER listing_price_recorded BEFORE INSERT OR UPDATE OF price,currency ON listings
FOR EACH ROW EXECUTE FUNCTION record_inventory_price_time();
DROP TRIGGER IF EXISTS project_price_recorded ON offplan_projects;
CREATE TRIGGER project_price_recorded BEFORE INSERT OR UPDATE OF price_from ON offplan_projects
FOR EACH ROW EXECUTE FUNCTION record_inventory_price_time();

-- Lock each quoted row for this transaction. Reject a changed version before
-- inserting anything, including the offer heading. RLS remains in force.
CREATE OR REPLACE FUNCTION create_inventory_offer(p_offer jsonb, p_items jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER AS $$
DECLARE
    org uuid;
    actor uuid := (p_offer->>'agent_id')::uuid;
    jwt_org uuid := (NULLIF(current_setting('request.jwt.claims',true),'')::jsonb->>'organization_id')::uuid;
    prospect uuid := (p_offer->>'lead_id')::uuid;
    deadline date := (p_offer->>'valid_until')::date;
    discount numeric := COALESCE((p_offer->>'discount_pct')::numeric,0);
    changed constant jsonb := '{"error":"inventory_changed"}';
    chosen jsonb;
    snap jsonb;
    unit uuid;
    project uuid;
    saved offers%ROWTYPE;
BEGIN
    SELECT organization_id INTO org FROM employees
        WHERE id = actor AND is_active AND role IN ('owner','admin','manager','sales_agent','telesales')
        FOR SHARE;
    IF org IS NULL OR (jwt_org IS NOT NULL AND org <> jwt_org)
       OR (jwt_org IS NULL AND (SELECT count(*) FROM organizations) <> 1)
       OR deadline < (now() AT TIME ZONE 'Asia/Dubai')::date
       OR discount NOT BETWEEN 0 AND 100
       OR jsonb_typeof(p_items) IS DISTINCT FROM 'array'
       OR jsonb_array_length(p_items) NOT BETWEEN 1 AND 100 THEN
        RETURN changed;
    END IF;
    IF prospect IS NOT NULL THEN
        PERFORM 1 FROM leads WHERE id = prospect AND organization_id = org FOR SHARE;
        IF NOT FOUND THEN RETURN changed; END IF;
    END IF;
    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(p_items) AS entries(item)
        GROUP BY (item->>'listing_id')::uuid, (item->>'offplan_id')::uuid HAVING count(*) > 1
    ) THEN RETURN changed; END IF;

    FOR chosen IN SELECT * FROM jsonb_array_elements(p_items) LOOP
        unit := (chosen->>'listing_id')::uuid;
        project := (chosen->>'offplan_id')::uuid;
        snap := chosen->'snapshot';
        IF (unit IS NULL) = (project IS NULL)
           OR (snap->>'id')::uuid IS DISTINCT FROM COALESCE(unit,project)
           OR (snap->>'price_as_of')::timestamptz IS NULL
           OR COALESCE(snap->>'price_source','') NOT IN ('inventory','propertyfinder','project','reelly') THEN
            RETURN changed;
        END IF;
        IF unit IS NOT NULL THEN
            PERFORM 1 FROM listings l WHERE l.id = unit AND l.organization_id = org
                AND l.status = 'available' AND l.price > 0 AND l.price = (snap->>'price')::numeric
                AND l.currency IS NOT DISTINCT FROM (snap->>'currency')
                AND l.project_id IS NOT DISTINCT FROM (snap->>'project_id')::uuid
                AND l.updated_at IS NOT DISTINCT FROM (chosen->>'version')::timestamptz
                AND (l.project_id IS NULL OR EXISTS (SELECT 1 FROM projects p
                        WHERE p.id = l.project_id AND p.organization_id = org))
                FOR SHARE;
        ELSE
            PERFORM 1 FROM offplan_projects p WHERE p.id = project AND p.organization_id = org
                AND p.status = 'active' AND p.price_from > 0 AND p.price_from = (snap->>'price_from')::numeric
                AND p.updated_at IS NOT DISTINCT FROM (chosen->>'version')::timestamptz
                AND COALESCE(p.sold_units,0) >= 0
                AND (COALESCE(p.total_units,0) = 0 OR p.total_units > COALESCE(p.sold_units,0))
                AND (p.source_sale_status IN ('on_sale','start_of_sales')
                     OR (NULLIF(p.source_sale_status,'') IS NULL AND NULLIF(p.source,'') IS NULL AND p.total_units > 0))
                FOR SHARE;
        END IF;
        IF NOT FOUND THEN RETURN changed; END IF;
    END LOOP;

    INSERT INTO offers(organization_id,token,title,lead_id,agent_id,client_name,client_phone,
                       client_email,note,discount_pct,discount_note,payment_plan,valid_until,status)
    VALUES (org,p_offer->>'token',p_offer->>'title',prospect,actor,p_offer->>'client_name',
            p_offer->>'client_phone',p_offer->>'client_email',p_offer->>'note',discount,
            p_offer->>'discount_note',COALESCE(p_offer->'payment_plan','[]'::jsonb),deadline,'draft')
    RETURNING * INTO saved;

    INSERT INTO offer_items(organization_id,offer_id,listing_id,offplan_id,snapshot,sort_order)
    SELECT org,saved.id,(item->>'listing_id')::uuid,(item->>'offplan_id')::uuid,item->'snapshot',pos-1
      FROM jsonb_array_elements(p_items) WITH ORDINALITY AS entries(item,pos);
    RETURN to_jsonb(saved);
END $$;
