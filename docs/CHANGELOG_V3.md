# 🆕 تحديثات AlSaeb CRM — إصلاحات + Gamification V3

> توثيق كامل لكل الشغل الجديد اللي اتعمل في الجلسة دي.
> التاريخ: 2026-05-29

---

## 📋 ملخص سريع

| # | الميزة | الحالة | ملفات |
|---|--------|--------|-------|
| 1 | استيراد ليدز Excel فعلي (`/api/admin/import`) | ✅ مكتمل + اختبارات | `app.py`, `import_leads.py` |
| 2 | استبدال متغيرات القوالب `{{project}}` / `{{phone}}` / `{{agent}}` | ✅ مكتمل + اختبارات | `app.py` |
| 3 | OpenAPI 3.0 + Swagger UI | ✅ مكتمل + اختبارات | `app.py` |
| 4 | نسخ احتياطي Storage متعدد الـ buckets | ✅ مكتمل + اختبارات | `scripts/backup_storage.py` |
| 5 | شجرة Skills | ✅ Backend + RPC + Endpoints + UI + اختبارات | `schema_complete.sql`, `app.py`, `agent.html` |
| 6 | المواسم (Seasons) | ✅ Backend + RPC + Endpoints + اختبارات | `schema_complete.sql`, `app.py` |
| 7 | تبادل العناصر (Trading) | ✅ Backend + RPC + Endpoints + اختبارات | `schema_complete.sql`, `app.py` |
| 8 | توسيع i18n + مترجم الحالات | ✅ مكتمل | `static/i18n.js` |

**التحقق:** 169 اختبار ناجح (132 أصلية + 37 جديدة) · `ruff` نضيف · SQL متحقَّق هيكلياً · JS متحقَّق بـ `node --check`.

---

## 1) استيراد ليدز Excel فعلي

كان الـ endpoint مجرد stub بيرجّع `"Import started"` من غير ما يعمل حاجة. دلوقتي:

- بيحفظ الملف المرفوع مؤقتاً (آمن via `tempfile`)
- بيستخدم نفس منطق `import_leads.py`: `read_excel` → تنظيف الأرقام → كشف كود الدولة → إزالة المكرر
- بيدخل الليدز على Supabase بعميل الـ service key بتاع السيرفر (batch من 50)
- بيرجّع إحصائيات مفصّلة

**Endpoint:**
```
POST /api/admin/import        (Admin فقط)
Content-Type: multipart/form-data
  file: <ملف .xlsx أو .xlsm>
  ad_campaign_id, utm_source, utm_medium, utm_campaign  (اختياري — لربط الليدز بحملة)

Response:
{
  "filename": "...", "parsed": 120, "inserted": 118, "projects": 4,
  "skipped_no_phone": 3, "duplicates_in_file": 9, "batch_errors": []
}
```

**جديد في `import_leads.py`:** دالة `insert_with_client(client, leads, projects, ad_tags=None, quiet=False)` لإعادة الاستخدام من السيرفر (بدل ما تعمل عميل Supabase جديد).

---

## 2) متغيرات القوالب

دالة جديدة `_render_template_vars(text, lead)` بتستبدل:

| المتغير | المصدر |
|---------|--------|
| `{{name}}` | اسم الليد (افتراضي: «عميلنا الكريم») |
| `{{phone}}` | `phone` أو `phone_clean` |
| `{{project}}` | اسم المشروع من جدول `projects` عبر `lead.project_id` (افتراضي: «مشروعنا») |
| `{{agent}}` | اسم الموظف الحالي (افتراضي: «فريق المبيعات») |

> لاحظ: اسم المشروع بيتجاب من قاعدة البيانات **بس لو** `{{project}}` موجود في القالب — عشان نتجنب query زيادة.

---

## 3) OpenAPI / Swagger UI

توثيق API يتولّد تلقائياً من خريطة الـ routes + الـ docstrings — من غير أي dependency جديدة.

```
GET /api/openapi.json     # مواصفة OpenAPI 3.0 لكل الـ endpoints
GET /api/docs             # واجهة Swagger UI تفاعلية (CDN)
```

- بيغطّي كل الـ routes اللي بتبدأ بـ `/api/`
- بيستنتج الـ tags من مسار الـ endpoint، والـ summary من أول سطر docstring
- security scheme: `bearerAuth` (Supabase JWT)
- servers: `/api/v1` (مُوصى به) و `/api` (deprecated)

**مهم لتطبيق الموبايل** — تقدر تعمل client codegen من `/api/openapi.json`.

---

## 4) نسخ احتياطي Storage

`scripts/backup_storage.py` بقى يدعم أكتر من bucket:

```bash
python scripts/backup_storage.py --bucket alsaeb-docs       # bucket واحد
python scripts/backup_storage.py --bucket all               # كل الـ buckets (auto-discover)
python scripts/backup_storage.py --bucket docs,images       # قائمة صريحة
python scripts/backup_storage.py --bucket all --keep 14     # + حذف النسخ الأقدم من 14 يوم
```

- مع أكتر من bucket → أرشيف واحد، كل ملف متسمّى بـ `bucket/path`
- جدولة cron (مثال موجود في رأس الملف): كل يوم 3 صباحاً

---

## 5) 🌳 شجرة Skills

### الجداول
- `skill_nodes` — كتالوج المهارات: `key`, `name`, `branch` (closer/hunter/social/core), `tier`, `coin_cost`, `xp_required`, `requires_key` (مهارة سابقة مطلوبة), `effect` (JSONB)
- `employee_skills` — مين فتح إيه (unique على employee + skill)

### نموذج التكلفة
- بتصرف `syb_coins` (تتخصم)
- مشروطة بحد أدنى `xp_required` (عتبة فقط — الـ XP **مايتخصمش** عشان مايبوظش الـ leveling)
- prerequisite اختياري

### RPC
`unlock_skill(p_employee_id, p_skill_key)` — ذرّي، بيتحقق من: التوفّر، عدم الفتح المسبق، المهارة السابقة، الـ XP، العملات → يخصم ويسجّل في `activity_feed`.

### Endpoints
```
GET  /api/skills              # كل المهارات + اللي فتحتها + flags (can_unlock / prereq_ok)
POST /api/skills/unlock       { skill_key }
```

### الواجهة
تبويب جديد «المهارات 🌳» في `agent.html` — بيعرض المهارات مجمّعة بالفروع، مع حالة كل واحدة (مفتوحة / جاهزة للفتح / مقفولة) وزر فتح.

### بذور جاهزة
7 مهارات مبدئية في 3 فروع (closer / hunter / social) بتتزرع تلقائياً مع الـ schema.

---

## 6) 📅 المواسم (Seasons)

### الجداول
- `seasons` — `name`, `slug`, `theme`, `starts_at`, `ends_at`, `is_active`, `reward` (JSONB)
- `season_participants` — نقاط كل موظف في الموسم (`season_xp`, `season_coins`)

### RPC
- `get_active_season()` — يرجّع الموسم النشِط (لو `now()` بين البداية والنهاية)
- `add_season_xp(p_employee_id, p_xp, p_coins)` — upsert ذرّي لنقاط الموسم

### Endpoints
```
GET  /api/seasons/active      # الموسم النشِط + توب 10 + نقاطي
GET  /api/seasons             # كل المواسم
POST /api/admin/seasons       (Admin)  { name, slug, ends_at, theme?, starts_at?, reward? }
```

---

## 7) 🔁 تبادل العناصر (Trading)

موظف يعرض عنصر مملوك (من `employee_purchases`) على موظف تاني مقابل عملات.

### الجدول
- `trade_offers` — `from_employee`, `to_employee`, `purchase_id`, `request_coins`, `status` (pending/accepted/declined/cancelled)

### RPCs (كلها ذرّية مع `FOR UPDATE` لمنع الـ race)
- `create_trade(...)` — يتحقق من ملكية العنصر، عدم انتهائه، وعدم عرضه مرتين
- `accept_trade(...)` — يعيد التحقق، يحوّل العملات (مشتري→بائع) والعنصر (بائع→مشتري) في عملية واحدة
- `respond_trade(..., p_action)` — رفض (المستقبِل) أو إلغاء (المُرسِل)

### Endpoints
```
GET  /api/trades                    # الواردة + الصادرة
POST /api/trades/create             { to_employee, purchase_id, request_coins }
POST /api/trades/<id>/accept
POST /api/trades/<id>/respond       { action: "decline" | "cancel" }
```

---

## 8) 🌐 i18n

- توسيع القاموس (عربي/إنجليزي) بكل مفاتيح الميزات الجديدة: `skills`, `skill_tree`, `seasons`, `trades`, الفروع، إلخ.
- helper جديد `tStatus(status, lang)` — بيترجم قيم الحالة الجايّة من قاعدة البيانات (مثال: `closed_won` → «فاز 🏆») مع fallback آمن.
- متاح globally: `window.tStatus`.

---

## 🚀 خطوات التفعيل (Deployment)

1. **شغّل الـ schema** على Supabase (idempotent — آمن تعيد تشغيله):
   ```
   schema_complete.sql
   ```
   ده هيضيف جداول ودوال Gamification V3 ويزرع المهارات المبدئية.

2. **(اختياري) أنشئ موسم أول** من لوحة الأدمن أو:
   ```
   POST /api/admin/seasons { "name": "موسم رمضان", "slug": "ramadan-2026", "ends_at": "2026-07-01" }
   ```

3. **جدول النسخ الاحتياطي** (cron):
   ```
   0 3 * * * python scripts/backup_storage.py --bucket all --keep 14
   ```

4. **شوف توثيق الـ API**: افتح `/api/docs`.

---

## ✅ الاختبارات

ملفات اختبار جديدة:
- `tests/test_admin_import.py` — استيراد الليدز (5)
- `tests/test_template_vars.py` — متغيرات القوالب (5)
- `tests/test_openapi.py` — OpenAPI/Swagger (4)
- `tests/test_backup_storage.py` — النسخ الاحتياطي (6)
- `tests/test_gamification_v3.py` — skills/seasons/trading (18)

```bash
pytest          # 169 passed
ruff check .    # All checks passed
```
