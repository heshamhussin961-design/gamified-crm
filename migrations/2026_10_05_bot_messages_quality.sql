-- أعمدة قياس جودة البوت اللي بيكتبها bot_agents._save_message وبيقراها /api/bot/quality.
-- ⚠️ كانت متضافة على قاعدة الصائب بالإيد ومش في أي هجرة — فأول سيرفر جديد (الياسمين،
-- ٥ أكتوبر) طلع من غيرها: /api/bot/quality بيرجّع 500، وحفظ ردود البوت بالأعمدة دي بيفشل.
ALTER TABLE bot_messages ADD COLUMN IF NOT EXISTS is_fallback boolean DEFAULT false;
ALTER TABLE bot_messages ADD COLUMN IF NOT EXISTS handoff     boolean DEFAULT false;
ALTER TABLE bot_messages ADD COLUMN IF NOT EXISTS delivered   boolean;
