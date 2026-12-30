-- Keep prior session history intact, including rows without a confirmed tenant.
-- The active employee, request and new/continued session must agree on the tenant.
CREATE OR REPLACE FUNCTION public.touch_work_session(
  p_employee uuid, p_gap_min integer DEFAULT 30
) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $session$
DECLARE
  v_org uuid := app.current_org();
  v_id bigint;
BEGIN
  IF p_employee IS NULL OR p_gap_min IS NULL OR p_gap_min < 1 OR p_gap_min > 1440 THEN
    RAISE EXCEPTION 'Invalid session parameters';
  END IF;
  IF v_org IS NULL THEN
    RETURN false;
  END IF;
  PERFORM 1 FROM public.employees
    WHERE id = p_employee AND organization_id = v_org AND is_active
    FOR SHARE;
  IF NOT FOUND THEN
    RETURN false;
  END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('work-session:' || p_employee::text, 0));
  SELECT id INTO v_id FROM public.work_sessions
    WHERE employee_id = p_employee AND organization_id = v_org
      AND last_seen_at > now() - make_interval(mins => p_gap_min)
      AND NOT ended_notified
    ORDER BY last_seen_at DESC, id DESC LIMIT 1 FOR UPDATE;
  IF v_id IS NOT NULL THEN
    UPDATE public.work_sessions SET last_seen_at = greatest(last_seen_at, now()),
      requests = requests + 1
      WHERE id = v_id AND employee_id = p_employee AND organization_id = v_org;
    RETURN false;
  END IF;
  INSERT INTO public.work_sessions (employee_id, organization_id) VALUES (p_employee, v_org);
  RETURN true;
END;
$session$;
