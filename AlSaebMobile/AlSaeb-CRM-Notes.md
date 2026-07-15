# AlSaeb CRM — ملاحظات ومتابعة

آخر تحديث: 7 يوليو 2026

## 🌐 البنية والنشر (git / GitHub)

- **الريبو:** https://github.com/heshamhussin961-design/gamified-crm.git (فرع `main`)
- **التطبيق (Flask) بيشتغل من:** `/root/gamified-crm` (خدمة `alsaeb-crm.service`، gunicorn:5000).
- **الملفات الساكنة:** nginx بيقدّمها من `/var/www/alsaeb-crm/static/`.
- **auto-deploy:** كرون كل دقيقتين (`/usr/local/bin/alsaeb-deploy.sh`) بيعمل `git reset --hard origin/main` على `/var/www` + إعادة تشغيل. (بيزامن `/var/www` بس؛ منطق `/root` يدوي.)
- **الكريدنشال محفوظ** (`git config credential.helper store`) → `git push` مايطلبش دخول.
- **رفع أي شغل:** `git add -A && git commit -m "..." && git push origin main`. الأسرار مستبعدة في `.gitignore` (`.env*`, `firebase-key.json`, `.internal_token`, `.apify_token`, `*.bak*`, `backups/`, `*.sql`).
- **الأداء:** HTTP/2 مفعّل + gzip شغّال (الصفحة 664KB→149KB). ⚠️ متحطّش نسخ احتياطية جوّه `/etc/nginx/sites-enabled/`.

## ⏰ الكرون (جدول المهام التلقائية)
- `*/2 * * * *` — auto-deploy.
- `0 18 * * *` (6م إمارات) — **تذكير الانصراف** (`/api/internal/checkout-reminder`).
- `0 6 * * *` (6ص إمارات) — **توليد المهام اليومية** (`POST http://127.0.0.1:3000/rpc/generate_daily_quests`).
- (توقيت الإمارات عبر `CRON_TZ=Asia/Dubai`.)

## 📱 تحديثات التطبيق (OTA) — طريقة الإصدار
1. زوّد `versionCode` (+`versionName`) في `app/build.gradle.kts`.
2. ابنِ APK ووّقعه، وارفعه: `/var/www/alsaeb-crm/static/app/alsaeb-<v>.apk`.
3. حدّث ملف النسخة على السيرفر:
   ```bash
   cat > /root/gamified-crm/app_version.json <<'JSON'
   {"version_code": 2, "version_name": "1.1", "apk_url": "/static/app/alsaeb-2.apk", "notes": "الجديد", "mandatory": false}
   JSON
   ```
4. كل الموبايلات أول ما تفتح → دايالوج «تحديث متاح» بزرار ينزّل ويثبّت.
- Endpoint: `GET /api/app/version` (يقرأ `app_version.json`). كود التطبيق: `data/Updater.kt` + `ui/AppUpdateChecker.kt` + FileProvider في الـManifest.
- **مهم:** الميزة دي بتشتغل من **النسخة الجاية** — لازم تبني وتوزّع نسخة واحدة فيها الكود ده الأول.

## ✅ مميزات الجلسة الأخيرة (كلها مرفوعة على GitHub)

### السيستم (الويب)
- **صفحة الملاك** كاملة (فلاتر/تصدير/تحديد/تفاصيل) + فتح تفاصيل المالك من العقارات/المعاملات/صف الملاك.
- **مودال العملية:** شيل العقار/الليد، **طرفين** (أول/ثاني)، تبويب **البروكر** يختار **سيلز خارجي**، تبويب **المستندات** (جواز/هوية/عقد/أخرى + رفع متعدد + ملاحظة لكل ملف + عامة + رفع بعد الحفظ + **حذف الملفات**). التعديل بيعمل PATCH على نفس العملية (مش إنشاء جديد).
- **صفحة السيلز الخارجي** (تحت العقارات) + CRUD (`/api/external-sales`).
- **تبويب الأرشيف** ظهر في قسم العقارات.
- تقرير الحضور الشهري + عمودي الانصراف · تسجيل الليد باسم صاحبه · دبوس الملاحظات.

### التطبيق (الأندرويد)
- **إضافة ليدز من التطبيق:** زرار «+» في تبويب الليدز (`POST /api/leads`).
- **عدد الليدز/العقارات/المشاريع** يظهر فوق القوائم.
- **المهام:** توليد تلقائي 6ص + زرار «+ مهمة» يدوي (`POST /api/quests`).
- **الاسم:** «الصائب CRM».

### التفاعل اللحظي
- helper `_public_feed(...)` بيكتب في `activity_feed` (is_public=True) عند: **مكالمة / واتساب / تغيير حالة** → تظهر فوراً في نشاط الأدمن (`/api/feed` بيعمل poll).

## 🔐 الأمان (~70%)
- **كويس:** HTTPS · JWT + تجديد توكن · صلاحيات أدوار · أسرار مستبعدة من git · CSRF.
- **ثغرات مفتوحة (لازم تتقفل):**
  1. 🔴 **مفتاح Firebase المسرّب لسه ماتدوّرش** — Firebase Console → Service accounts → Generate new key → استبدل `/root/gamified-crm/firebase-key.json` + عطّل القديم + restart.
  2. 🟠 **توكن GitHub اللي ظهر في الشات** — ألغِه.
  3. نسخ احتياطي منتظم للـDB + مراجعة صلاحيات PostgREST.

## ⏸️ متوقّف مؤقتاً
- **تجميع مشاريع الأوف-بلان:** جرّبنا Apify (actor للعقارات شغّال، وactor للمشاريع ضعيف/بدون صور). الأنظف = **Reelly** (منصّة أوف-بلان بالصور، تسجيل مجاني للوسطاء + API). لو رجعنا للموضوع، نبدأ من Reelly.

## ملاحظات فنية
- تعديلات `app.py`: backup → `py_compile` → restart → فحص `/api/health`.
- الإشعار الداخلي = صف في `activity_feed`. الـpush = `fcm.send_fcm(...)` + جدول `device_tokens`.
- تعديلات ملفات static (زي `txn-edit-docs.js`): تتنسخ لـ`/var/www/.../static/` + cache-bust (`?v=`) في admin.html.
- تعديلات الأندرويد محتاجة **بناء APK** جديد (مش بتنزل على السيرفر).
- snapshot آمن: `/root/gc_SNAPSHOT_2026-07-07_092516.tar.gz`.
