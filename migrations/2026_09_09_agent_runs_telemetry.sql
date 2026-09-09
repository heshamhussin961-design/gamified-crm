-- ══════════════════════════════════════════════════════════════════
--  قياس الوكيل — كل نداء يتسجّل
-- ══════════════════════════════════════════════════════════════════
--
--  ⚠️ المشكلة اللي بيحلها:
--
--  الوكيل (صائب) مبني ومظبوط وشغّال، ومفيش **ولا رقم واحد** عن
--  أدائه: لا زمن استجابة، لا توكنز، لا تكلفة، لا نسبة نجاح، لا
--  أي أداة بتتنده أكتر من غيرها.
--
--  فحص ٩ سبتمبر طلّع إن الوكيل اتندهش صفر مرة في ٤٨ ساعة — ومحدش
--  كان يعرف. مفيش مقياس يقول «الاستخدام نزل» لأن مفيش مقياس أصلاً.
--
--  ومن غير خط أساس، أي تحسين بعد كده تخمين: تغيّر البرومبت أو
--  الموديل ومفيش حاجة تقولك بقى أحسن ولا أوحش.
--
--  الجدول ده هو خط الأساس.
--
--  ⚠️ **السؤال والرد بيتخزنوا مقصوصين.** الغرض قياس مش أرشيف —
--  والمحادثة الكاملة موجودة في `agent_messages`. القص بيقلل حجم
--  الجدول وبيقلل البيانات الشخصية المخزّنة من غير داعي.

CREATE TABLE IF NOT EXISTS agent_runs (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id       UUID REFERENCES employees(id) ON DELETE SET NULL,
    role              TEXT,

    question          TEXT,          -- مقصوص
    reply             TEXT,          -- مقصوص
    lang              TEXT,

    model             TEXT,
    rounds            INT,           -- كام لفّة أدوات
    tools_used        JSONB DEFAULT '[]'::jsonb,
    tool_count        INT DEFAULT 0,

    latency_ms        INT,
    prompt_tokens     INT,
    completion_tokens INT,
    total_tokens      INT,

    ok                BOOLEAN DEFAULT TRUE,
    error             TEXT,
    degraded          BOOLEAN DEFAULT FALSE,   -- رد من غير موديل

    created_at        TIMESTAMPTZ DEFAULT now()
);

-- الاستعلام الغالب: «آخر أسبوع، مرتّب بالأحدث» و«لكل موظف».
CREATE INDEX IF NOT EXISTS idx_agent_runs_created
    ON agent_runs (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_agent_runs_employee
    ON agent_runs (employee_id, created_at DESC);

-- ⚠️ الجدول ده بيكبر مع كل سؤال. التنظيف بيمسح اللي عدّى عليه
-- ٩٠ يوم — القياس بيهم قيمة على مدى شهور مش سنين، والتاريخ
-- الأطول محلّه `agent_messages`.
COMMENT ON TABLE agent_runs IS
    'قياس كل نداء للوكيل. التنظيف: أقدم من ٩٠ يوم يتمسح.';
