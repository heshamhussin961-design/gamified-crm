# 🗺️ خريطة المشروع — عايز تغيّر إيه؟

> ملف واحد يقولك تروح فين. مفيش تخمين ومفيش لف.

---

## 🖥️ الواجهات (اللي المستخدم بيشوفه)

| عايز تغيّر | روح لـ |
|---|---|
| اللوحة الموحّدة (أدمن + مدير + مندوب) | `templates/admin.html` |
| اللعبة ثلاثية الأبعاد | `templates/world.html` + `static/game/` |
| خريطة المدينة | `templates/map.html` |
| شجرة المهارات | `templates/skills.html` |
| الترجمة عربي/إنجليزي | `static/i18n.js` + `static/i18n_extra.js` |

⚠️ **مفيش `templates/agent.html`.** صفحة المندوب المنفصلة اتشالت والنظام اتوحّد
في `admin.html` (الصلاحيات بتتحكم في اللي بيظهر). مسار `/agent` بيعمل redirect
على `/admin`.

**مفيش خطوة بناء.** تعدّل الملف → تحفظ → تعمل Refresh. خلاص.

---

## ⚙️ الباك إند

كل المسارات (221 مسار) في **`app.py`** — ملف واحد كبير مقسّم ببانرات:

```
# ==================== LEADS ====================
# ==================== ACTIONS ====================
# ==================== QUESTS ====================
```

**عشان تلاقي حاجة بسرعة:** افتح `app.py` واعمل بحث (Ctrl+F) على اسم القسم بالإنجليزي.

| عايز تغيّر | القسم / الملف |
|---|---|
| العملاء (Leads) | بانر `LEADS` في `app.py` |
| النقاط والعملات | بانر `ACTIONS` + دالة `award_xp_and_coins` |
| المهام اليومية | بانر `QUESTS` |
| المتجر | بانر `STORE` |
| لوحة الشرف | بانر `LEADERBOARD` |
| بوت الواتساب | `bot_agents.py` |
| إرسال واتساب | `whatsapp_client.py` + `gateway/` |
| تحويل العملاء للمناديب + التذكير | `escalation.py` |
| التواصل الجماعي | `outreach.py` |
| الذكاء الاصطناعي | `ai_client.py` |
| تقييم الليدز بالـ ML | `ml_scoring.py` |
| رفع الملفات | `storage_local.py` |
| طبقة قاعدة البيانات | `db_client.py` |

---

## 📱 التطبيقات

| التطبيق | المكان | البناء |
|---|---|---|
| موبايل (أندرويد + آيفون) | `apps/mobile/` | `eas build` |
| ويندوز | `apps/desktop/` | تلقائي في GitHub Actions |

**بناء الموبايل:**

```bash
cd apps/mobile
eas build --platform android   # APK / جوجل بلاي
eas build --platform ios       # آبل ستور
```

**أصول المتجر** (أيقونة، غلاف، سياسة الخصوصية، النصوص): `store/`

---

## 🗄️ قاعدة البيانات

| الملف | لإيه |
|---|---|
| `schema_local.sql` | السيرفر (PostgreSQL) — **ده اللي بتعدّل فيه** |
| `schema_complete.sql` | Supabase (النسخة القديمة) |

⚠️ **قاعدة مهمة:** النقاط والعملات والمستويات **مايتعدلوش مباشرة في الجداول**. لازم يعدّوا على دالة `award_xp_and_coins`. لو عدّلت الجدول مباشرة، الترقيات والمهام هتتلخبط.

---

## 🚨 لو حصلت مشكلة في السيرفر

**السيرفر:** `169.58.27.253` — كل حاجة شغالة بـ Docker

```bash
ssh root@169.58.27.253

docker ps                          # إيه الشغّال؟
docker logs alsaeb-crm --tail 50   # إيه الخطأ؟
docker restart alsaeb-crm          # إعادة تشغيل
```

**الكونتينرات الأربعة:**

- `alsaeb-crm` — التطبيق
- `alsaeb-postgres` — قاعدة البيانات
- `alsaeb-postgrest` — طبقة البيانات
- `alsaeb-wa-gateway` — واتساب

**نسخة احتياطية سريعة:**

```bash
docker exec alsaeb-postgres pg_dump -U alsaeb -d alsaeb | gzip > /root/backup-$(date +%F).sql.gz
```

---

## ✅ قبل ما ترفع أي تعديل

```bash
ruff check .    # فحص التنسيق
pytest          # الاختبارات
```

الاتنين لازم يعدّوا، وإلا الـ CI هيفشل.

---

## 📚 التوثيق التفصيلي

كله في `docs/`. الأهم:

- `docs/SYSTEM_DOCUMENTATION.md` — شرح النظام
- `docs/USER_GUIDE.md` — دليل المستخدم
- `CLAUDE.md` — تفاصيل تقنية معمّقة

---

## 🗂️ شكل المشروع

```
CRM/
├─ app.py              ← الباك إند (كل المسارات)
├─ templates/          ← الواجهات
├─ static/             ← CSS / JS / اللعبة
├─ apps/mobile/        ← تطبيق Expo
├─ apps/desktop/       ← تطبيق ويندوز
├─ store/              ← أصول المتجر
├─ docs/               ← التوثيق
├─ scripts/            ← أدوات الاستيراد
├─ tests/              ← الاختبارات
└─ schema_local.sql    ← قاعدة البيانات
```
