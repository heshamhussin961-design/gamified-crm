-- Opt-in per company. Old records and existing ownership are never rewritten.
CREATE TABLE IF NOT EXISTS lead_routing_policy (
 organization_id uuid PRIMARY KEY REFERENCES organizations(id),
 fresh_enabled_at timestamptz NOT NULL DEFAULT now(),
 meta_page_ids text[]
);
ALTER TABLE lead_routing_policy ADD COLUMN IF NOT EXISTS excluded_employee_ids uuid[] NOT NULL DEFAULT '{}';
ALTER TABLE lead_routing_policy ENABLE ROW LEVEL SECURITY;
ALTER TABLE leads ADD COLUMN IF NOT EXISTS new_lead_received_at timestamptz;
CREATE INDEX IF NOT EXISTS leads_new_inbound ON leads(organization_id,new_lead_received_at DESC)
 WHERE new_lead_received_at IS NOT NULL AND is_active;
CREATE TABLE IF NOT EXISTS lead_intake_assignments (
 organization_id uuid NOT NULL REFERENCES organizations(id),
 lead_id uuid NOT NULL REFERENCES leads(id),
 employee_id uuid NOT NULL REFERENCES employees(id),
 assigned_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(organization_id,lead_id)
);
CREATE INDEX IF NOT EXISTS lead_intake_employee ON lead_intake_assignments(organization_id,employee_id,assigned_at DESC);
ALTER TABLE lead_intake_assignments ENABLE ROW LEVEL SECURITY;

CREATE OR REPLACE FUNCTION mark_new_lead_intake() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE enabled_at timestamptz;
BEGIN
 SELECT fresh_enabled_at INTO enabled_at FROM public.lead_routing_policy WHERE organization_id=NEW.organization_id;
 -- Spreadsheet/backlog imports and explicitly backdated records are not new enquiries.
 NEW.new_lead_received_at := NULL;
 IF enabled_at IS NOT NULL AND NEW.created_at>=enabled_at AND NEW.is_active
    AND NEW.status::text='new'
    AND lower(coalesce(NEW.source,'')) NOT IN ('excel_import','csv_import','bulk_import','whatsapp_history') THEN
   NEW.new_lead_received_at := clock_timestamp();
 END IF;
 RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS leads_mark_new_intake ON leads;
CREATE TRIGGER leads_mark_new_intake BEFORE INSERT ON leads
 FOR EACH ROW EXECUTE FUNCTION mark_new_lead_intake();
