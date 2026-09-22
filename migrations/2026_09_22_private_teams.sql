-- الفرق الخاصة — ٢٢ سبتمبر ٢٠٢٦ (الشرح الكامل في core.py)
--
-- فريق خاص: ليدز أعضائه مايشوفهاش ولا يوزّع عليها غير المالك.
ALTER TABLE teams ADD COLUMN IF NOT EXISTS is_private BOOLEAN NOT NULL DEFAULT false;

-- ⚠️ التوزيع التلقائي (زرار «وزّع» وصائب) كان بيلف على **كل**
-- المندوبين النشطين. عضو الفريق الخاص مندوب نشط، فكان هيستلم ليدز
-- من غير المالك — عكس الطلب بالظبط. بقى مستبعد من اللفة.
CREATE OR REPLACE FUNCTION public.distribute_leads_to_agents(p_project_id uuid DEFAULT NULL::uuid, p_limit integer DEFAULT 1000)
 RETURNS jsonb
 LANGUAGE plpgsql
AS $function$
DECLARE v_agent_ids UUID[]; v_num_agents INT; v_updated_count INT := 0;
BEGIN
    SELECT ARRAY_AGG(e.id) INTO v_agent_ids FROM employees e
    WHERE e.role = 'sales_agent' AND e.is_active = true
      AND NOT EXISTS (SELECT 1 FROM teams t WHERE t.id = e.team_id
                      AND t.is_private AND t.is_active);
    v_num_agents := array_length(v_agent_ids, 1);
    IF v_num_agents IS NULL OR v_num_agents = 0 THEN
        RETURN jsonb_build_object('error', 'No active agents found');
    END IF;
    WITH leads_to_assign AS (
        SELECT id, ROW_NUMBER() OVER (ORDER BY created_at) as row_num
        FROM leads WHERE assigned_to IS NULL AND is_active = true
        AND (p_project_id IS NULL OR project_id = p_project_id) LIMIT p_limit
    )
    UPDATE leads l SET assigned_to = v_agent_ids[((sub.row_num - 1) % v_num_agents) + 1], updated_at = now()
    FROM leads_to_assign sub WHERE l.id = sub.id;
    GET DIAGNOSTICS v_updated_count = ROW_COUNT;
    RETURN jsonb_build_object('success', true, 'leads_assigned', v_updated_count, 'agents_involved', v_num_agents);
END;
$function$;
