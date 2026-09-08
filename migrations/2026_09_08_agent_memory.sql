-- ذاكرة صائب — المحادثة بتتخزّن على السيرفر مش في التاب.
--
-- ⚠️ قبل كده الشات كان محفوظ في `_agentHistory` في المتصفح: آخر ٨
-- رسايل، وبتتبعت مع كل سؤال. أول refresh أو فتح من موبايل تاني،
-- صائب بينسى كل حاجة. وكمان مكانش فيه أي أثر لأي محادثة، يعني
-- مفيش طريقة نعرف الناس بتسأله إيه ولا فين بيفشل.

CREATE TABLE IF NOT EXISTS agent_messages (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id  uuid NOT NULL,
    role         text NOT NULL CHECK (role IN ('user', 'assistant')),
    content      text NOT NULL,
    tools_used   jsonb DEFAULT '[]'::jsonb,
    created_at   timestamptz DEFAULT now()
);

-- الاستعلام الوحيد: آخر N رسالة لموظف واحد.
CREATE INDEX IF NOT EXISTS idx_agent_messages_emp
    ON agent_messages (employee_id, created_at DESC);

-- التنضيف: المحادثات مالهاش قيمة بعد شهر، والجدول ده بيكبر بسرعة
-- لأن كل سؤال ورد بيتخزّنوا.
CREATE OR REPLACE FUNCTION prune_agent_messages()
RETURNS integer AS $$
DECLARE removed integer;
BEGIN
    DELETE FROM agent_messages WHERE created_at < now() - interval '30 days';
    GET DIAGNOSTICS removed = ROW_COUNT;
    RETURN removed;
END;
$$ LANGUAGE plpgsql;

-- صريحة مش اعتماد على ALTER DEFAULT PRIVILEGES — لو المهاجرة اتشغّلت
-- بدور تاني، الجدول بيتعمل وPostgREST مايقدرش يقراه، والشات بيفشل
-- في صمت.
DO $$
BEGIN
    GRANT SELECT, INSERT, UPDATE, DELETE ON agent_messages TO alsaeb_api;
EXCEPTION WHEN undefined_object THEN
    -- تنصيب جديد لسه ماعملش الدور المحدود — مافيش مشكلة
    NULL;
END $$;
