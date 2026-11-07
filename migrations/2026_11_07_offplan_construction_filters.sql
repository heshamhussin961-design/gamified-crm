-- Source construction dates/status stay distinct from import timestamps and sale status.
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS source_construction_start date;
ALTER TABLE offplan_projects ADD COLUMN IF NOT EXISTS source_construction_status text;
DO $$
DECLARE item record; started date;
BEGIN
 FOR item IN
  SELECT p.id,p.organization_id,d.original#>>'{sections,project,data,status}' AS construction_status,
    d.original#>>'{sections,project,data,construction_start_date}' AS construction_start
  FROM offplan_projects p JOIN offplan_source_data d ON d.project_id=p.id AND d.organization_id=p.organization_id
  WHERE p.source='reelly_chrome'
 LOOP
  started := NULL;
  IF item.construction_start ~ '^\d{4}-\d{2}-\d{2}$' THEN
   BEGIN started := item.construction_start::date;
   EXCEPTION WHEN invalid_datetime_format OR datetime_field_overflow THEN started := NULL;
   END;
  END IF;
  UPDATE offplan_projects SET source_construction_start=started,source_construction_status=item.construction_status
  WHERE id=item.id AND organization_id=item.organization_id;
 END LOOP;
END $$;
CREATE INDEX IF NOT EXISTS offplan_construction_start_idx ON offplan_projects(organization_id,source_construction_start,id);
CREATE INDEX IF NOT EXISTS offplan_handover_idx ON offplan_projects(organization_id,handover_date,id);
