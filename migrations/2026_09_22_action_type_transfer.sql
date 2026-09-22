-- أنواع أكشن ناقصة من action_type — ٢٢ سبتمبر ٢٠٢٦
--
-- ⚠️ الكود بيكتب في actions_log بالأنواع دي، والإدخال كان بيفشل
-- **كل مرة** من غير أي رسالة (ملفوف في quiet()). النتيجة: ولا تحويل
-- ليد واحد اتسجّل في النشاط — لما أميرة سألت «الليدز راحت فين؟»
-- الإجابة اتجابت من لوجات nginx، مش من السيستم.
--
--   lead_transferred  ← POST /api/leads/<id>/transfer
--   lead_returned     ← رجوع الليد للبول
--   minigame          ← ألعاب المكتب
--
-- ADD VALUE IF NOT EXISTS آمن يتعاد، وماينفعش يتشال — ده المقصود.
ALTER TYPE action_type ADD VALUE IF NOT EXISTS 'lead_transferred';
ALTER TYPE action_type ADD VALUE IF NOT EXISTS 'lead_returned';
ALTER TYPE action_type ADD VALUE IF NOT EXISTS 'minigame';
