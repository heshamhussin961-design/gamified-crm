# 🚀 دليل التسليم النهائي — AlSaeb CRM

> Checklist خطوة بخطوة لنشر المشروع على الإنتاج وتسليمه للعميل.
> آخر تحديث: 2026-05-29

---

## 0) قبل ما تبدأ — متطلبات

- حساب Supabase (مشروع نشِط — مش paused)
- Python 3.11+ و `pip`
- (اختياري) Docker + docker-compose
- مفاتيح: Supabase (URL + service key + anon key)، وWhatsApp/AI لو هتستخدمهم

---

## 1) قاعدة البيانات (Supabase) — 🔴 إجباري

> ⚠️ ملاحظة: لو المشروع متوقّف (paused) على الـ free tier، لازم تشغّله الأول.
> الـ free tier بيسمح بمشروعين نشطين بس — لو وصلت الحد، أوقف/امسح مشروع أو اعمل upgrade.

1. افتح **Supabase → SQL Editor**.
2. شغّل محتوى `schema_complete.sql` بالكامل.
   - الملف **idempotent** (آمن تعيد تشغيله؛ بيستخدم `IF NOT EXISTS` / `OR REPLACE` / `EXCEPTION`).
   - بيضيف كل الجداول والدوال **بما فيها Gamification V3** (skills / seasons / trading) ويزرع المهارات المبدئية.
3. (لو عايز داتا تجريبية) شغّل `seed_demo.sql` بعد الـ schema.
4. **لإعادة ضبط كامل**: شغّل `schema_DROP_ALL.sql` الأول، بعدين `schema_complete.sql`.

**تأكيد النجاح:** لازم تلاقي الجداول دي موجودة:
`skill_nodes`, `employee_skills`, `seasons`, `season_participants`, `trade_offers`
والدوال: `unlock_skill`, `get_active_season`, `add_season_xp`, `create_trade`, `accept_trade`, `respond_trade`.

---

## 2) متغيرات البيئة (.env) — 🔴 إجباري

انسخ `env.example` لـ `.env` واملأ:

| المتغير | إجباري | ملاحظة |
|---------|--------|--------|
| `SUPABASE_URL` | ✅ | من Supabase project settings |
| `SUPABASE_SERVICE_KEY` | ✅ | backend فقط — **متسربهوش للمتصفح** |
| `SUPABASE_ANON_KEY` | ✅ | بيتعرض للمتصفح عبر `/api/config` |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` | ⬜ | للـ AI (بيشتغل fallback من غيرهم) |
| `WHATSAPP_TOKEN` + متعلقاته | ⬜ | بيفشل بأمان لو غايب |
| `SENTRY_DSN` | ⬜ | لتتبّع الأخطاء (اختياري) |

---

## 3) Storage Bucket — 🔴 إجباري لو بتستخدم رفع ملفات

1. Supabase → Storage → أنشئ bucket (مثلاً `alsaeb-docs`) للصور والعقود.
2. اضبط صلاحياته حسب الحاجة (private + RLS).

---

## 4) التشغيل

### محلياً
```bash
pip install -r requirements.txt
python app.py          # http://localhost:5000
```

### Docker (إنتاج)
```bash
docker compose up --build    # gunicorn، 4 workers، healthcheck على /api/config
```

### استضافة جاهزة
الملفات موجودة: `Procfile` (Heroku)، `render.yaml` (Render)، `railway.toml` (Railway).

---

## 5) النسخ الاحتياطي — 🟠 موصى به بشدة

Supabase free tier بياخد backup للـ DB أسبوعياً بس — **مش بياخد backup للـ Storage**.

اعمل cron job يومي:
```bash
0 3 * * * cd /path/to/app && python scripts/backup_storage.py --bucket all --keep 14 >> /var/log/alsaeb-backup.log 2>&1
```
- `--bucket all` بيعمل backup لكل الـ buckets في أرشيف واحد
- `--keep 14` بيمسح النسخ الأقدم من 14 يوم

---

## 6) فحص نهائي (Smoke Test) — 🟠 موصى به

بعد النشر، افتح وجرّب:

| الصفحة | المسار | اتأكد إن |
|--------|--------|---------|
| Landing | `/` | بتفتح |
| Admin | `/admin` | login + الإحصائيات بتظهر |
| Agent | `/agent` | login + الليدز بتظهر |
| المهارات | `/agent` → تبويب 🌳 | الشجرة بتظهر والفتح بيشتغل |
| المواسم | `/agent` → تبويب 📅 | الموسم النشِط + الترتيب |
| المقايضات | `/agent` → تبويب 🔁 | إنشاء/قبول/رفض عرض |
| إنشاء موسم | `/admin` → أحداث اللعبة | الفورم بيتسجّل |
| API Docs | `/api/docs` | Swagger UI بيفتح |
| استيراد ليدز | `/admin` → استيراد | رفع ملف .xlsx بيشتغل |

تأكيد سريع للـ API:
```bash
curl https://YOUR_DOMAIN/api/health
curl https://YOUR_DOMAIN/api/openapi.json | head
```

---

## 7) الاختبارات الآلية

```bash
pytest          # 175 اختبار لازم ينجحوا كلهم
ruff check .    # All checks passed
```

---

## 8) ملاحظات تشغيلية

- **XP/coins**: دايماً عبر RPC `award_xp_and_coins` — ده دلوقتي بيغذّي الموسم النشِط تلقائياً.
- **مضاعِفات المهارات**: بتتطبّق على XP المكالمات (`call_xp_mult`) والصفقات (`deal_xp_mult`).
- **API versioning**: استخدم `/api/v1/...` (المسارات القديمة شغّالة بس بتجيب header `Deprecation`).
- **مفتاح الـ service key**: لازم يفضل على السيرفر بس — متعرضهوش للمتصفح أبداً.

---

## 8.5) ربط واتساب بـ QR (Baileys) — اختياري

> ميزة منفصلة. لو مش هتستخدمها، سيب `WA_GATEWAY_URL` فاضي والـ CRM يشتغل عادي.
> ⚠️ غير رسمي — استخدم رقم مخصّص؛ في خطر حظر الرقم مع الإرسال الكثيف.

**خطوات التفعيل:**

1. شغّل سيرفر الـ gateway (في مجلد `gateway/`):
   ```bash
   cd gateway && cp .env.example .env   # واملأ WA_GATEWAY_SECRET
   npm install && npm start             # أو: docker compose up wa-gateway
   ```
2. في `.env` بتاع الـ Flask، ظبّط:
   ```
   WA_GATEWAY_URL=http://localhost:8088
   WA_GATEWAY_SECRET=نفس-السر-اللي-في-الـ-gateway
   BROCHURE_URL=https://...        # اختياري: بروشور البوت يوسف
   ```
3. شغّل الـ schema المحدّث (فيه جداول `wa_accounts/wa_chats/wa_messages`).
4. في لوحة الأدمن → تبويب **📲 واتساب** → «ربط حساب» → امسح الـ QR من واتساب الموبايل.
5. أول ما يتربط: بيسحب كل المحادثات والأرقام ويحلّلها تلقائياً، وأي رسالة جديدة بتعدي على البوتات.

**Checklist تجربة حيّة (مش بينفع يتجرّب بدون أرقام حقيقية):**
- [ ] الـ gateway شغّال و`/health` بيرد.
- [ ] ربط حساب + ظهور الـ QR + مسحه ينجح (status=connected).
- [ ] رسالة واردة بتظهر في المحادثات + البوت بيرد.
- [ ] حساب تاني منفصل في الـ CRM.
- [ ] تبويب «كل المحادثات» بيجمع الحسابين.
- [ ] الجلسات بتفضل بعد restart (volume `wa-sessions`).

التفاصيل الكاملة في **`WHATSAPP_QR_PLAN.md`** و **`gateway/README.md`**.

---

## 9) المتبقّي للمستقبل (مش blocking للتسليم)

- ✅ **الترجمة (EN/AR) مكتملة 100%** — كل نصوص الواجهات مغطّاة في `static/i18n.js` + `static/i18n_extra.js`. زرار تبديل اللغة بيقلب الواجهة كاملة.
- ✅ **Voice chat (WebRTC) شغّال** — في `static/game/engine/multiplayer.js` (peer connections + spatial audio) وزرّ المايك في `templates/world.html`.
- ✅ **Lead scoring بالـ ML متاح** — endpoint `/api/admin/ml/train` بيدرّب الموديل على الليدز المغلقة (يحتاج 4 ليدز مغلقة على الأقل). شغّله من لوحة الأدمن بعد تجميع داتا كفاية.
- ⬜ تطبيقات iOS/Android native منشورة على الستورات (الـ PWA + غلاف Capacitor/Flutter جاهزين، باقي النشر الفعلي).

### النسخ الاحتياطي

- **Supabase Storage** (الوضع القديم): `python scripts/backup_storage.py --keep 14`
- **التخزين المحلي + PostgreSQL** (الوضع الحالي dual-DB): `python scripts/backup_local.py --keep 14`
  - بيعمل أرشيف واحد فيه ملفات `FILE_STORAGE_PATH` + `pg_dump` للـ `LOCAL_PG_DSN`.
  - cron يومي: `0 3 * * * cd /opt/alsaeb && /opt/alsaeb/.venv/bin/python scripts/backup_local.py --keep 14 >> /var/log/alsaeb-backup.log 2>&1`

التفاصيل الكاملة للميزات الجديدة في **`CHANGELOG_V3.md`**.
