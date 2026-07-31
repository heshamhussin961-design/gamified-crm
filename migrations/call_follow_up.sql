-- موعد المتابعة الجاي على الليد.
--
-- ليه عمود مش ملاحظة نصية: المندوب بيقول «كلّمني بكرة» وبيكتبها في
-- الملاحظات، وبعدين محدش بيقرا الملاحظات. عمود بتاريخ يقدر الحارس
-- يستعلم عليه ويفكّر الناس بيه.
--
-- آمن لإعادة التشغيل.

ALTER TABLE leads ADD COLUMN IF NOT EXISTS next_follow_up TIMESTAMPTZ;

-- فهرس جزئي: الاستعلام الوحيد المتوقّع هو «مين متابعته فاتت»،
-- والصفوف اللي مالهاش موعد مالهاش لازمة في الفهرس.
CREATE INDEX IF NOT EXISTS idx_leads_next_follow_up
  ON leads (next_follow_up)
  WHERE next_follow_up IS NOT NULL;
