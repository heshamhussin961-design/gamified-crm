-- Dedicated company installations enable scoped PostgREST queries. Older
-- app_settings schemas had no organization_id, so those reads silently fell
-- back to defaults. Preserve values and assign legacy rows only when their
-- owner is unambiguous; never turn off the application or database fence.
ALTER TABLE public.app_settings
 ADD COLUMN IF NOT EXISTS organization_id uuid REFERENCES public.organizations(id);

DO $$
DECLARE company_id uuid;
BEGIN
 IF EXISTS (SELECT 1 FROM public.app_settings WHERE organization_id IS NULL) THEN
  IF (SELECT count(*) FROM public.organizations) <> 1 THEN
   RAISE EXCEPTION 'Legacy settings need explicit company ownership before migration';
  END IF;
  SELECT id INTO company_id FROM public.organizations LIMIT 1;
  UPDATE public.app_settings SET organization_id=company_id WHERE organization_id IS NULL;
 END IF;
END $$;

ALTER TABLE public.app_settings ALTER COLUMN organization_id SET DEFAULT app.current_org();
ALTER TABLE public.app_settings ALTER COLUMN organization_id SET NOT NULL;
ALTER TABLE public.app_settings ENABLE ROW LEVEL SECURITY;
DO $$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public'
                AND tablename='app_settings' AND policyname='company_settings_scope') THEN
  CREATE POLICY company_settings_scope ON public.app_settings
   FOR ALL TO alsaeb_api
   USING (organization_id=app.current_org())
   WITH CHECK (organization_id=app.current_org());
 END IF;
END $$;
