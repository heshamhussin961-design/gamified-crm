-- Concurrent initial page requests must create one session, not one per tab.
-- Preserve the RPC signature and all historical activity/session rows.
BEGIN;
CREATE OR REPLACE FUNCTION public.touch_work_session(
  p_employee uuid, p_gap_min integer DEFAULT 30
) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE v_id bigint;
BEGIN
  IF p_employee IS NULL OR p_gap_min < 1 OR p_gap_min > 1440 THEN
    RAISE EXCEPTION 'Invalid session parameters';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM employees
    WHERE id = p_employee AND is_active
      AND (app.current_org() IS NULL OR organization_id = app.current_org())
  ) THEN
    RETURN false;
  END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('work-session:' || p_employee::text, 0));
  SELECT id INTO v_id FROM work_sessions
    WHERE employee_id = p_employee
      AND last_seen_at > now() - make_interval(mins => p_gap_min)
      AND NOT ended_notified
    ORDER BY last_seen_at DESC LIMIT 1;
  IF v_id IS NOT NULL THEN
    UPDATE work_sessions SET last_seen_at = greatest(last_seen_at, now()),
      requests = requests + 1 WHERE id = v_id;
    RETURN false;
  END IF;
  INSERT INTO work_sessions (employee_id) VALUES (p_employee);
  RETURN true;
END;
$$;
REVOKE ALL ON FUNCTION public.touch_work_session(uuid, integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.touch_work_session(uuid, integer) TO alsaeb_api;

CREATE UNIQUE INDEX IF NOT EXISTS activity_feed_presence_session_once
  ON public.activity_feed (employee_id, event_type, (metadata->>'session_id'))
  WHERE event_type IN ('employee_signed_in', 'employee_session_ended')
    AND metadata->>'session_id' IS NOT NULL;
COMMIT;
