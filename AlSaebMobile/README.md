# السائب CRM — تطبيق أندرويد (Native · Kotlin + Jetpack Compose)

تطبيق موبايل native مركّز على 3 أقسام بس:

1. **حسابي** — عرض وتعديل البيانات الشخصية: الاسم، الصورة، وكلمة السر.
2. **الليدز والعقارات** — تبويبات: الليدز المتعيّنة للموظف · العقارات · المشاريع.
3. **الحضور** — تسجيل حضور/انصراف بالـ GPS (السيرفر بيتحقق إنك داخل نطاق المكتب).

بيتكلّم مع نفس الباك‌إند الحالي (`https://al-saeb-crm.online`) — مفيش سيرفر جديد.

---

## المتطلبات
- **Android Studio** (آخر إصدار — Koala أو أحدث).
- JDK 17 (بيجي مع Android Studio).
- موبايل أندرويد (API 26 / أندرويد 8 فأحدث) أو محاكي.

## خطوات البناء والتشغيل
1. افتح **Android Studio** → `Open` → اختار مجلد `AlSaebMobile`.
2. استنى **Gradle Sync** يخلّص لوحده (هيحمّل المكتبات وأول مرة بياخد وقت). لو سألك يعمل Gradle Wrapper وافق.
3. وصّل موبايلك بالـ USB (وفعّل **USB Debugging**) أو شغّل محاكي.
4. اضغط زرّ **Run ▶** (Shift+F10) — التطبيق هيتركّب ويفتح على الجهاز.

### عمل ملف APK للتوزيع
- من القائمة: **Build → Build App Bundle(s) / APK(s) → Build APK(s)**.
- الملف بيطلع في: `app/build/outputs/apk/debug/app-debug.apk` — تنقله لأي موبايل وتثبّته.
- لنسخة موقّعة للنشر: **Build → Generate Signed Bundle / APK**.

## الدخول
بنفس إيميل وكلمة سر الموظف على النظام (مثلاً `abd@al-saeb-crm.online`).
التطبيق بيجيب إعدادات Supabase من `/api/config` ويسجّل دخول ويخزّن التوكن.

## تغيير عنوان السيرفر
لو السيرفر اتغيّر، عدّل السطر ده في `app/build.gradle.kts`:
```
buildConfigField("String", "BASE_URL", "\"https://al-saeb-crm.online\"")
```

## أذونات
- **الموقع (GPS):** مطلوب لتسجيل الحضور — بيتطلب الإذن أول مرة.
- **الصور:** لاختيار صورة شخصية (بتتضغط تلقائياً قبل الرفع).

## بنية المشروع
```
app/src/main/java/com/alsaeb/crm/
  MainActivity.kt          نقطة البداية (RTL + ثيم)
  data/                    Models · Network(Retrofit) · Repo · Session(التوكن)
  location/LocationHelper  قراءة الموقع (FusedLocation)
  ui/
    LoginScreen            تسجيل الدخول
    RootScreen             الشريط السفلي (3 أقسام)
    AttendanceScreen       الحضور بالـ GPS
    RealEstateScreen       الليدز + العقارات + المشاريع
    ProfileScreen          حسابي (تعديل الاسم/الصورة/كلمة السر)
    theme/                 ألوان السائب الذهبية
```

## ملاحظات تقنية
- الشبكة: Retrofit + Moshi + OkHttp (interceptor بيحط التوكن تلقائياً).
- الحضور: التطبيق يبعت `latitude/longitude/accuracy` لـ `/api/attendance/checkin` والسيرفر يقرّر داخل/خارج المكتب (إحداثياتك مش بتتخزن).
- الواجهة كلها RTL وبخط عربي افتراضي للنظام.
