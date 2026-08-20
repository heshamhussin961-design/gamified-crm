-- بوت التأهيل (٦ أسئلة) — تخزين حالة المحادثة لكل رقم.
-- state = {step, answers, done}. سطر واحد لكل رقم عميل.
CREATE TABLE IF NOT EXISTS wa_qual_sessions (
    phone       TEXT PRIMARY KEY,
    account_id  TEXT,
    state       JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- تنضيف الجلسات القديمة العالقة (لو العميل سكت) — اختياري يدوي:
--   DELETE FROM wa_qual_sessions WHERE updated_at < now() - interval '3 days';
CREATE INDEX IF NOT EXISTS idx_wa_qual_sessions_updated
    ON wa_qual_sessions (updated_at);
