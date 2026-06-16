-- ════════════════════════════════════════════════════════════════
--  إصلاح شامل: Realtime للإشعارات + حسابات بلا حد — AlSaeb CRM
--
--  المشاكل اللي بيحلها:
--   1) لما ليد يتحوّل لموظف مش بيوصله إشعار/صوت — لأن جداول الـ Realtime
--      مش مضافة لنشر Supabase Realtime.
--   2) رسالة «وصلت للحد الأقصى من الموظفين» عند إضافة حساب جديد.
--
--  شغّله مرة واحدة في:  Supabase → SQL Editor
--  آمن تعيد تشغيله (EXCEPTION + idempotent).
-- ════════════════════════════════════════════════════════════════

-- ─── (1) تفعيل Realtime على كل الجداول اللي الواجهات بتسمعها ───
DO $$ BEGIN ALTER PUBLICATION supabase_realtime ADD TABLE activity_feed;   EXCEPTION WHEN others THEN NULL; END $$;
DO $$ BEGIN ALTER PUBLICATION supabase_realtime ADD TABLE leads;           EXCEPTION WHEN others THEN NULL; END $$;
DO $$ BEGIN ALTER PUBLICATION supabase_realtime ADD TABLE quests;          EXCEPTION WHEN others THEN NULL; END $$;
DO $$ BEGIN ALTER PUBLICATION supabase_realtime ADD TABLE hot_lead_events; EXCEPTION WHEN others THEN NULL; END $$;
DO $$ BEGIN ALTER PUBLICATION supabase_realtime ADD TABLE power_hours;     EXCEPTION WHEN others THEN NULL; END $$;

-- خلّي تحديثات UPDATE تبعت الصف القديم (عشان نعرف إن الليد اتحوّل لموظف جديد)
ALTER TABLE leads         REPLICA IDENTITY FULL;
ALTER TABLE activity_feed REPLICA IDENTITY FULL;
ALTER TABLE quests        REPLICA IDENTITY FULL;

-- ─── (2) إلغاء حد المقاعد (0 = عدد غير محدود من الموظفين) ───
UPDATE organizations SET seats_limit = 0;

-- ─── (3) تأكيدات ───
SELECT tablename AS realtime_tables
FROM   pg_publication_tables
WHERE  pubname = 'supabase_realtime'
  AND  tablename IN ('activity_feed','leads','quests','hot_lead_events','power_hours')
ORDER  BY tablename;

SELECT seats_limit FROM organizations;
