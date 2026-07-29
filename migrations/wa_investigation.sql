-- ═══════════════════════════════════════════════════════════════════
--  الوصول التحقيقي لمحادثات الواتساب
-- ═══════════════════════════════════════════════════════════════════
--  ثلاث قطع:
--    ١. صلاحية wa.investigate — للمالك لوحده، مش لكل أدمن
--    ٢. wa_access_log — مين فتح محادثة مين وإمتى وليه
--    ٣. wa_holds — حجز تحقيقي: تسجيل كامل لموظف معيّن من لحظة محددة
--
--  ليه سجل الوصول؟ مش عشان نراقبك — عشان **يحميك**. لما توصل
--  لنزاع، السؤال الأول هيكون "إمتى شفت الشات ده؟". سجل بيقول إنك
--  فتحته يوم التحقيق مش قبله بشهور بيفرق في المصداقية.
--
--  آمن لإعادة التشغيل.

-- ── ١. الصلاحية ──────────────────────────────────────────────────
INSERT INTO permissions (code, description) VALUES
  ('wa.investigate', 'الوصول الكامل لمحادثات الواتساب وتصديرها كدليل'),
  ('wa.hold.manage', 'تفعيل وإنهاء الحجز التحقيقي على موظف')
ON CONFLICT (code) DO NOTHING;

-- ⚠️ مش بنربطها بدور `admin` عن قصد.
-- الصلاحية دي بتتدّي لدور مخصّص (owner) أو لحسابك إنت بس. أي أدمن
-- تاني في النظام مايقدرش يقرا محادثات الناس لمجرد إنه أدمن.
-- بعد الترحيل، شغّل ده مرة واحدة بدور حسابك:
--
--   INSERT INTO role_permissions (role, permission)
--   VALUES ('owner', 'wa.investigate'), ('owner', 'wa.hold.manage')
--   ON CONFLICT DO NOTHING;
--   UPDATE employees SET role = 'owner' WHERE email = 'أيميلك هنا';

-- ── ٢. سجل الوصول ────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS wa_access_log (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id     UUID REFERENCES employees(id) ON DELETE SET NULL,
    action       TEXT NOT NULL,          -- view_chat | export | hold_start | hold_end
    chat_id      UUID,                   -- من غير FK: السجل يفضل حتى لو المحادثة اتمسحت
    subject_id   UUID,                   -- الموظف محل التحقيق
    reason       TEXT,                   -- سبب مكتوب — مطلوب على التصدير والحجز
    ip_address   TEXT,
    created_at   TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_wa_access_actor   ON wa_access_log(actor_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_wa_access_subject ON wa_access_log(subject_id, created_at DESC);

-- ── ٣. الحجز التحقيقي ────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS wa_holds (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    subject_id   UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    account_id   UUID REFERENCES wa_accounts(id) ON DELETE CASCADE,
    reason       TEXT NOT NULL,
    started_by   UUID REFERENCES employees(id) ON DELETE SET NULL,
    started_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_by     UUID REFERENCES employees(id) ON DELETE SET NULL,
    ended_at     TIMESTAMPTZ,
    active       BOOLEAN NOT NULL DEFAULT true
);
-- حجز نشط واحد بس لكل حساب في المرة
CREATE UNIQUE INDEX IF NOT EXISTS idx_wa_hold_one_active
    ON wa_holds(account_id) WHERE active;
CREATE INDEX IF NOT EXISTS idx_wa_hold_subject ON wa_holds(subject_id, active);

-- ── ٤. سلسلة الهاش على الرسايل ───────────────────────────────────
--  بصمة كل رسالة بتشمل بصمة اللي قبلها في نفس المحادثة. أي تعديل
--  أو حذف لاحق بيكسر السلسلة ويبان في التحقق. مش تشفير — دي كشف
--  عبث، وهي المطلوبة عشان حد ماينفعش يقول "إنت كتبته بإيدك".
ALTER TABLE wa_messages ADD COLUMN IF NOT EXISTS prev_hash TEXT;
ALTER TABLE wa_messages ADD COLUMN IF NOT EXISTS row_hash  TEXT;
CREATE INDEX IF NOT EXISTS idx_wa_messages_hash ON wa_messages(chat_id, ts, row_hash);
