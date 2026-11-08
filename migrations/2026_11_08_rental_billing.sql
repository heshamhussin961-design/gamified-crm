-- No prices or subscriptions are seeded. Existing internal companies are unchanged.
CREATE TABLE IF NOT EXISTS crm_rental_plans (
 id uuid PRIMARY KEY, organization_id uuid NOT NULL REFERENCES organizations(id),
 name text NOT NULL, amount numeric(12,2), currency text NOT NULL DEFAULT 'AED',
 months integer NOT NULL CHECK(months BETWEEN 1 AND 36),
 seats integer NOT NULL CHECK(seats BETWEEN 1 AND 10000),
 active boolean NOT NULL DEFAULT false, version integer NOT NULL DEFAULT 1,
 created_by uuid NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(id,organization_id), CHECK(amount IS NULL OR amount>0),
 CHECK(NOT active OR amount IS NOT NULL), CHECK(currency IN ('AED','USD','EUR','SAR','GBP'))
);
CREATE TABLE IF NOT EXISTS crm_rental_orders (
 id uuid PRIMARY KEY, organization_id uuid NOT NULL REFERENCES organizations(id),
 plan_id uuid NOT NULL, actor_id uuid NOT NULL, request_id uuid NOT NULL,
 plan_name text NOT NULL, amount numeric(12,2) NOT NULL CHECK(amount>0),
 currency text NOT NULL, months integer NOT NULL, seats integer NOT NULL,
 state text NOT NULL DEFAULT 'creating' CHECK(state IN ('creating','pending','uncertain','paid','failed')),
 provider_charge text UNIQUE, checkout_url text,
 created_at timestamptz NOT NULL DEFAULT now(), paid_at timestamptz,
 UNIQUE(organization_id,actor_id,request_id),
 FOREIGN KEY(plan_id,organization_id) REFERENCES crm_rental_plans(id,organization_id)
);
CREATE TABLE IF NOT EXISTS crm_rental_subscriptions (
 organization_id uuid PRIMARY KEY REFERENCES organizations(id),
 plan_id uuid NOT NULL, seats integer NOT NULL CHECK(seats BETWEEN 1 AND 10000),
 ends_at timestamptz NOT NULL,
 last_order uuid NOT NULL REFERENCES crm_rental_orders(id), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS crm_rental_events (
 id bigserial PRIMARY KEY, organization_id uuid NOT NULL REFERENCES organizations(id),
 actor_id uuid, kind text NOT NULL, details jsonb NOT NULL DEFAULT '{}',
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE OR REPLACE FUNCTION crm_rental_seat_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE allowed integer; used integer;
BEGIN
 IF coalesce(NEW.is_active,true)=false THEN RETURN NEW; END IF;
 IF TG_OP='UPDATE' THEN
  IF OLD.organization_id=NEW.organization_id AND coalesce(OLD.is_active,true)=true THEN RETURN NEW; END IF;
 END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(NEW.organization_id::text,714));
 SELECT seats INTO allowed FROM crm_rental_subscriptions WHERE organization_id=NEW.organization_id;
 IF allowed IS NULL THEN RETURN NEW; END IF;
 SELECT count(*) INTO used FROM employees WHERE organization_id=NEW.organization_id
  AND coalesce(is_active,true)=true AND id<>NEW.id;
 IF used>=allowed THEN RAISE EXCEPTION 'rental_seat_limit' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS crm_rental_seats ON employees;
CREATE TRIGGER crm_rental_seats BEFORE INSERT OR UPDATE OF is_active,organization_id ON employees
 FOR EACH ROW EXECUTE FUNCTION crm_rental_seat_guard();
