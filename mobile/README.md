# AlSaeb CRM — تطبيق الأندرويد (Capacitor)

تطبيق أندرويد بيفتح السيستم كله (المندوب + الأدمن + اللعبة 3D + الخريطة) من السيرفر بتاعك.
أول تشغيل بيطلب رابط السيرفر وبيتحفظ على الموبايل.

## أول مرة بس — تجهيز جهازك
1. Node.js LTS من https://nodejs.org
2. Android Studio من https://developer.android.com/studio (ومعاه Android SDK)
3. JDK 17 (بييجي مع Android Studio غالباً)

## بناء التطبيق (APK)
افتح PowerShell جوه فولدر `mobile`:

```powershell
npm install
npx cap add android
npx capacitor-assets generate --android   # أيقونة التطبيق (اختياري)
npx cap sync android
```

### الطريقة السهلة — Android Studio
```powershell
npx cap open android
```
ومن Android Studio: **Build → Build APK(s)** — الـ APK هيطلع في
`mobile/android/app/build/outputs/apk/debug/app-debug.apk`

### أو من الترمينال مباشرة
```powershell
cd android
.\gradlew assembleDebug
```

ابعت ملف `app-debug.apk` لأي حد — يسطّبه على الموبايل (فعّل "مصادر غير معروفة").

## ملاحظات
- لو السيرفر `http://` مش `https://` التطبيق هيشتغل برضه (`cleartext: true` متظبطة).
- لعبة الـ 3D ممكن تبقى تقيلة على موبايلات ضعيفة — محرك اللعبة بيقلل الجودة تلقائياً حسب الجهاز.
- للنشر على Google Play هتحتاج توقيع release — قولّي لما توصل للمرحلة دي وأظبطهالك.
