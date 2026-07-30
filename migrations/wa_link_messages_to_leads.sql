-- ═══════════════════════════════════════════════════════════════════
--  ربط محادثات الجيتواي بالليدز — أثر رجعي
-- ═══════════════════════════════════════════════════════════════════
--  الجيتواي كان بيكتب في `wa_messages` (مربوطة بـ`wa_chats`) والـCRM
--  بيقرا من `whatsapp_messages` (مربوطة بـ`leads`). الجدولين عايشين
--  جنب بعض ومش بيتكلموا. النتيجة:
--
--    • صفحة الليد مابتوريش محادثته
--    • ai_client.analyze_lead(lead, messages) بيحلّل قايمة فاضية
--    • خصيصة «الرسائل الواردة» في موديل التقييم وزنها 0.000
--    • كاشف «العميل رد ومحدش ردّ عليه» في الحارس أعمى تماماً
--
--  الكود بقى بيكتب في الاتنين من دلوقتي. الملف ده بينقل اللي فات.
--
--  آمن لإعادة التشغيل (بيتخطى المنقول بالفعل عبر wa_message_id).

-- ── ١. اربط المحادثات بالليدز بمطابقة الرقم ──────────────────────
UPDATE wa_chats c
   SET lead_id = l.id
  FROM leads l
 WHERE c.lead_id IS NULL
   AND c.is_group = false
   AND l.is_active
   AND l.phone_clean = c.phone;

-- ── ٢. انقل الرسايل للجدول المربوط بالليد ────────────────────────
-- `wa_message_id` بيمنع التكرار لو الملف اتشغّل تاني.
INSERT INTO whatsapp_messages
       (lead_id, direction, message_text, message_type, media_url,
        wa_message_id, created_at)
SELECT c.lead_id,
       m.direction,
       m.body,
       COALESCE(m.type, 'text'),
       m.media_url,
       m.wa_msg_id,
       m.ts
  FROM wa_messages m
  JOIN wa_chats c ON c.id = m.chat_id
 WHERE c.lead_id IS NOT NULL
   AND m.wa_msg_id IS NOT NULL
   AND NOT EXISTS (
        SELECT 1 FROM whatsapp_messages w
         WHERE w.wa_message_id = m.wa_msg_id
       );

-- ── ٣. حدّث آخر تواصل على الليد ──────────────────────────────────
-- مهم للحارس: ليد فيه محادثة أمس مش «ساكت ٣٠ يوم». من غير الخطوة
-- دي الحارس هيرجّع للبول ليدز فيها كلام حديث.
UPDATE leads l
   SET last_contact_at = GREATEST(COALESCE(l.last_contact_at, 'epoch'::timestamptz), x.mx)
  FROM (SELECT lead_id, MAX(created_at) AS mx
          FROM whatsapp_messages
         WHERE lead_id IS NOT NULL
         GROUP BY lead_id) x
 WHERE l.id = x.lead_id;

-- ── ٤. تحقق ──────────────────────────────────────────────────────
SELECT count(*) AS محادثات_مربوطة FROM wa_chats WHERE lead_id IS NOT NULL;
SELECT count(*) AS رسايل_في_تايملاين_الليد FROM whatsapp_messages;
SELECT direction, count(*) FROM whatsapp_messages GROUP BY 1;
