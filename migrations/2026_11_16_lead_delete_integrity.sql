-- Keep deletion atomic: child rows must not be removed in separate API calls.
ALTER TABLE public.lead_intake_assignments
    DROP CONSTRAINT lead_intake_assignments_lead_id_fkey,
    ADD CONSTRAINT lead_intake_assignments_lead_id_fkey
        FOREIGN KEY (lead_id) REFERENCES public.leads(id) ON DELETE CASCADE;

ALTER TABLE public.actions_log
    DROP CONSTRAINT actions_log_lead_id_fkey,
    ADD CONSTRAINT actions_log_lead_id_fkey
        FOREIGN KEY (lead_id) REFERENCES public.leads(id) ON DELETE CASCADE;

-- Keep task history/rewards while removing the deleted lead reference.
ALTER TABLE public.quests
    DROP CONSTRAINT quests_lead_id_fkey,
    ADD CONSTRAINT quests_lead_id_fkey
        FOREIGN KEY (lead_id) REFERENCES public.leads(id) ON DELETE SET NULL;

-- Feed references live in metadata, not in an activity_feed.lead_id column.
CREATE INDEX IF NOT EXISTS activity_feed_lead_reference
    ON public.activity_feed ((metadata->>'lead_id'), organization_id);

CREATE OR REPLACE FUNCTION public.cleanup_deleted_lead_feed() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, public AS $$
BEGIN
    DELETE FROM public.activity_feed
    WHERE metadata->>'lead_id' = OLD.id::text
      AND organization_id IS NOT DISTINCT FROM OLD.organization_id;
    RETURN OLD;
END;
$$;

DROP TRIGGER IF EXISTS leads_cleanup_feed ON public.leads;
CREATE TRIGGER leads_cleanup_feed AFTER DELETE ON public.leads
    FOR EACH ROW EXECUTE FUNCTION public.cleanup_deleted_lead_feed();
