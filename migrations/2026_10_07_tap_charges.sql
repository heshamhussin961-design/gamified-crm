-- عمليات الدفع عبر Tap (كروت/تابي/تمارا). idempotency + سجل.
-- ⚠️ لازم public صراحةً — الدور app search_path بتاعه بيبدأ بسكيمته،
--    وPostgREST بيعرض public بس.
CREATE TABLE IF NOT EXISTS public.tap_charges (
    id              TEXT PRIMARY KEY,            -- chg_... من Tap
    organization_id UUID,                        -- للعزل متعدد الشركات (بيتملّى تلقائي)
    status          TEXT,                        -- INITIATED / CAPTURED / FAILED ...
    amount          NUMERIC,
    currency        TEXT,
    metadata        JSONB DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_tap_charges_status ON public.tap_charges(status);
