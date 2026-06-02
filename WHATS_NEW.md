# 📋 كل الجديد — AlSaeb CRM

> ملخص كامل بكل اللي **اتضاف** و**اتصلّح** و**اتعدّل** في الدفعة دي.
> الإجمالي: **28 commit** · **24 ملف جديد** · **17 ملف معدّل** · **226 اختبار ناجح** · `ruff` نضيف.
> آخر تحديث: 2026-06-02

---

## ✨ اتضاف (ميزات جديدة)

### Gamification V3
- **شجرة المهارات (Skills Tree)** — جداول + RPC `unlock_skill` (يصرف عملات بأمان مع prerequisites) + endpoints + واجهة في تطبيق المندوب والماب واللعبة 3D.
- **المواسم (Seasons)** — أحداث محدودة بوقت بـ leaderboard خاص؛ XP الفريق بيترحّل للموسم النشِط تلقائياً.
- **تبادل العناصر (Trading)** — الموظفين يقايضوا عناصر المتجر بعملات (RPCs ذرّية آمنة ضد الـ race).

### البوتات والذكاء
- **كشف اللغة** — البوت يرد بنفس لغة العميل (عربي/إنجليزي).
- **قراءة صور الـ CV** — سارة (HR) تقرأ صورة/PDF عبر Gemini Vision وتستخرج البيانات.
- **تفريغ الرسائل الصوتية** — أي بوت بيحوّل الـ voice note لنص.
- **إرسال بروشور** — يوسف (مبيعات) يبعت PDF عند التحويل.

### واتساب-QR متعدد الحسابات (ميزة كاملة جديدة)
- جداول `wa_accounts` / `wa_chats` / `wa_messages`.
- `wa_gateway.py` — عميل للسيرفر، و**سيرفر Node (Baileys)** كامل في مجلد `gateway/`.
- endpoints: ربط حسابات، QR، محادثات كل حساب، كل المحادثات، استقبال/إرسال.
- واجهة أدمن: شبكة حسابات + مسح QR + المحادثات.
- **تحليل كل الشاتات والأرقام تلقائياً** أول ما الحساب يتربط.

### ميزات CRM
- **OpenAPI / Swagger** على `/api/docs` (180 endpoint موثّق تلقائياً).
- **استيراد ليدز Excel** فعلي عبر `/api/admin/import`.
- **نسخ احتياطي** متعدد الـ buckets (`scripts/backup_storage.py --bucket all`).
- **SMS** (Twilio) للأرقام اللي مش على واتساب.
- **تكامل الإيميل** (SMTP) + سجل المراسلات.
- **Google Calendar** — إنشاء اجتماعات.
- **نظام فواتير** — إنشاء/عرض/حالة + فاتورة HTML للطباعة.

### الماب واللعبة (تجربة لعبة)
- الماب بقت **«لعبة في الأول»**: هيرو «العب رحلتك»، شجرة المهارات فوق الأبراج، بانل الموسم.
- اللعبة 3D: قائمة فيها 🌳 مهارات · 📅 مواسم · 🔁 مقايضات، و**مكاتب ديناميكية** حسب حجم الفريق.

### توثيق
- `HANDOVER.md` (دليل النشر) · `CHANGELOG_V3.md` · `WHATSAPP_QR_PLAN.md` · `WHATS_NEW.md` (الملف ده) · **دليل الاختبار (Word)** · `README` محدّث.

---

## 🛠️ اتصلّح (إصلاحات ومتانة)

- **`/api/admin/import`** كان stub فاضي → بقى بيشتغل فعلياً (قراءة Excel + تنظيف + dedupe + إدخال).
- **متغيرات القوالب** `{{project}}` / `{{phone}}` / `{{agent}}` كانت مش بتتعوّض → بقت تتعوّض صح.
- **تقوية البوتات** ضد رد الذكاء الغلط: JSON مش object، رد `null`، حقول بنوع غلط — كله بقى آمن مايكسرش.
- **توصيل الـ XP**: `award_xp_and_coins` بقى يغذّي الموسم النشِط، ومضاعِفات المهارات بتتطبّق على XP المكالمات والصفقات.
- إصلاح مزامنة جعلت بعض التعديلات متوصلش للـ commit (اتصلحت وكله اتأكد).

---

## 🔧 اتعدّل (تحسينات على الموجود)

- **تعريب كامل** لكل الواجهات (المندوب / الأدمن / اللعبة 3D / الماب / العالم) — كل الكلمات الإنجليزية الظاهرة بقت عربي (Dashboard→لوحة التحكم، Webhook→ويب هوك، Pipeline→المسار، LEVEL UP→ترقّيت، Closed Won→فاز... إلخ). **سيبنا** أسماء المنصّات (Facebook/WhatsApp) ورموز العملة (AED) والاختصارات الدولية.
- عناوين التابات (`<title>`) اتعرّبت (الإدارة / برج النجاح / العالم / المندوب).
- **ستايل وأنيميشن بروح Pixxi** على كل الواجهات (دخول سلس، رفع الكروت، أزرار، focus ذهبي).
- `ai_client.py`: أضيف Gemini كأولوية + دوال الرؤية والصوت وتحليل المحادثة.
- `whatsapp_client.py`: أضيف `download_media` و`send_document`.
- توسيع قاموس i18n + مترجم حالات `tStatus()`.
- `docker-compose.yml`: خدمة `wa-gateway` + volume للجلسات. و`env.example` اتحدّث بكل المفاتيح الجديدة.

---

## 🆕 الملفات الجديدة (24)

**كود:** `wa_gateway.py` · `sms_client.py` · `email_client.py` · `calendar_client.py` · `gateway/server.js` · `gateway/package.json` · `gateway/Dockerfile` · `gateway/.env.example` · `gateway/README.md`

**اختبارات (11):** `test_admin_import` · `test_template_vars` · `test_openapi` · `test_backup_storage` · `test_gamification_v3` · `test_skill_multiplier` · `test_bot_agents` · `test_bot_hardening` · `test_wa_gateway` · `test_sms` · `test_crm_extras`

**توثيق:** `HANDOVER.md` · `CHANGELOG_V3.md` · `WHATSAPP_QR_PLAN.md` · `WHATS_NEW.md` · `دليل_اختبار_المشروع.docx`

---

## ✅ الملفات المعدّلة (17)

`app.py` · `ai_client.py` · `bot_agents.py` · `whatsapp_client.py` · `schema_complete.sql` · `import_leads.py` · `scripts/backup_storage.py` · `static/i18n.js` · `templates/admin.html` · `templates/agent.html` · `templates/game3d.html` · `templates/map.html` · `templates/world.html` · `tests/conftest.py` · `docker-compose.yml` · `env.example` · `README.md`

---

## 📜 كل الـ Commits (بالترتيب)

1. `8d867e7` — import endpoint + OpenAPI docs + multi-bucket backup + Gamification V3 (skills/seasons/trading)
2. `aae85d8` — wire season XP + skill multipliers + create-trade/create-season forms + handover doc
3. `f5b2d5b` — fix: season-XP hook + skill multipliers + trade-create form land in tree
4. `1ad5069` — i18n: translate lead status labels via tStatus()
5. `fbe6558` — agent UI: Arabize hardcoded English + Pixxi animations
6. `05a2e74` — admin UI: Arabize labels + Pixxi animations
7. `88035e0` — game3d UI: Arabize + Pixxi animations
8. `8921afa` — map/world UI: Arabize titles + polish
9. `9d6601e` — bots: language detect + CV vision + brochure + 17 tests
10. `dfab5c7` — WhatsApp-QR Phase 1: backend + 15 tests
11. `e93199a` — WhatsApp-QR Phase 2: Node Baileys gateway
12. `873da51` — WhatsApp-QR Phase 3: admin UI
13. `42e349d` — docs: WhatsApp-QR in HANDOVER
14. `711287f` — docs: refresh README
15. `19701c4` — SMS notifications (Twilio) + 5 tests
16. `e6d6c5e` — env: Twilio vars
17. `25c778f` — docs: WhatsApp-QR architecture plan
18. `f5bc876` — email + Google Calendar + invoicing + voice transcription
19. `6167625` — admin UI: Arabize remaining English
20. `b863504` — admin UI: Arabize remaining labels
21. `e9e189e` — map: interactive Skills Tree + game-first hero
22. `1d6de3c` — map: active Season panel
23. `a37ab79` — game3d: Skills + Seasons menu buttons
24. `eebab84` — docs: Arabic testing guide (Word)
25. `bfa1169` — map: move Skills above the tower
26. `4a8a978` — game3d: Trades button + dynamic offices
27. `a2e0a2b` — i18n: Arabize page titles
28. `514c417` — bots: harden against malformed AI output + 9 tests
