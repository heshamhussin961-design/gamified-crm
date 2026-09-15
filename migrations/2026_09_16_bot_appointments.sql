-- ══════════════════════════════════════════════════════════════════
--  مواعيد من بوت الواتساب (bot_booking.py)
-- ══════════════════════════════════════════════════════════════════
--
--  ⚠️ آخر محطة في محادثة البوت كانت «زميلي هيكلمك» — وعد من غير وقت
--  ولا صاحب. الجدول ده بيحوّله لميعاد في جدول المندوب، والبوت بيفكّر
--  العميل قبله (مع كرون المتابعة كل ساعة — مفيش كرون جديد).
--
--  `customer_phone` متخزّن هنا مش بس في `leads`: الليد ممكن يتعمل بعد
--  الميعاد أو يتدمج، والتذكير لازم يوصل برضه.

CREATE TABLE IF NOT EXISTS appointments (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id          UUID REFERENCES leads(id) ON DELETE SET NULL,
    conversation_id  UUID REFERENCES bot_conversations(id) ON DELETE SET NULL,
    employee_id      UUID REFERENCES employees(id) ON DELETE SET NULL,
    customer_phone   TEXT NOT NULL,
    starts_at        TIMESTAMPTZ NOT NULL,
    kind             TEXT NOT NULL DEFAULT 'call',      -- call | viewing
    status           TEXT NOT NULL DEFAULT 'booked',    -- booked | done | cancelled | no_show
    source           TEXT NOT NULL DEFAULT 'whatsapp_bot',
    reminded_at      TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    organization_id  UUID DEFAULT '00000000-0000-0000-0000-000000000001'::uuid
);

-- مندوب واحد مايتحجزلوش ميعادين في نفس الدقيقة — حتى لو طلبين وصلوا مع بعض.
CREATE UNIQUE INDEX IF NOT EXISTS uq_appointments_employee_slot
    ON appointments (employee_id, starts_at) WHERE status = 'booked';
CREATE INDEX IF NOT EXISTS idx_appointments_due
    ON appointments (starts_at) WHERE status = 'booked' AND reminded_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_appointments_created ON appointments (created_at DESC);

DO $$ BEGIN
    GRANT SELECT, INSERT, UPDATE, DELETE ON appointments TO alsaeb_api;
EXCEPTION WHEN undefined_object THEN NULL; END $$;
