# نشر تطبيق iOS — الحالة والخطوات

آخر تحديث: ١٣ أغسطس ٢٠٢٦

---

## اللي جاهز فعلاً ✅

| | |
|---|---|
| `expo-doctor` | **١٨/١٨ فحص عدّى** — صفر مشاكل |
| `bundleIdentifier` | `com.alsaeb.crm` |
| `ITSAppUsesNonExemptEncryption` | `false` — بيوفّر سؤال التشفير في كل رفعة |
| EAS `projectId` | `f9efa611-bb2a-45f2-82d5-dbc08b13c1c6` |
| `owner` | `etch.2002` |
| الأيقونة | `1024×1024` — المقاس اللي App Store بيطلبه |
| نصوص الأذونات | الموقع والصور بالعربي ✅ — **آبل بترفض** التطبيق لو النص ناقص أو افتراضي |
| الشاشات | ٦ شاشات + ٦ مكونات، والـAPI على الإنتاج |
| `eas.json` | ملف `development` و`preview` و`production` + `submit.ios` |

---

## ✅ الإشعارات — اتصلّحت في الكود، ناقصها ملفين منك

الكود خلص. الناقص **حاجتين إنت بس اللي تقدر تجيبهم**:

### ١. `GoogleService-Info.plist`

[Firebase Console](https://console.firebase.google.com) ← مشروعك ←
⚙️ Project settings ← Your apps ← **Add app** ← iOS

- **Bundle ID:** `com.alsaeb.crm` (لازم يطابق بالحرف)
- نزّل `GoogleService-Info.plist`
- حطه في `apps/mobile/GoogleService-Info.plist`

⚠️ الملف ده فيه مفاتيح مشروعك — متحطوش في مستودع عام.
(`app.json` بيشاور عليه من `ios.googleServicesFile` خلاص.)

### ٢. مفتاح APNs في Firebase

من غيره Firebase مش هيعرف يوصل لأجهزة آبل، والتوكن هيتولّد بس
الإشعار مايوصلش:

1. [Apple Developer](https://developer.apple.com/account/resources/authkeys/list)
   ← Keys ← **+** ← علّم **Apple Push Notifications service (APNs)**
2. نزّل ملف `.p8` — ⚠️ **بيتنزّل مرة واحدة بس، محصلش تاني**
3. سجّل **Key ID** (١٠ خانات) و**Team ID** (من Membership)
4. Firebase Console ← Project settings ← **Cloud Messaging**
   ← Apple app configuration ← **APNs Authentication Key** ← ارفع الـ`.p8`

### اللي اتغيّر في الكود

| الملف | التغيير |
|---|---|
| `package.json` | `@react-native-firebase/app` + `messaging` + `expo-build-properties` |
| `app.json` | `ios.googleServicesFile` · `useFrameworks: "static"` (شرط RNFirebase على iOS) |
| `lib/push.js` | iOS بياخد التوكن من `messaging().getToken()` بدل `getDevicePushTokenAsync()` |

**أندرويد ماتغيّرش ولا حرف** — عن قصد. هو شغّال ومتحقّق منه في
الإنتاج (٤ أجهزة مسجّلة)، ومفيش سبب نحطّه في طريق التغيير.

⚠️ **Expo Go مش هيشتغل بعد التغيير ده** — RNFirebase كود أصلي.
لازم development build:
```bash
npx eas-cli@latest build -p ios --profile development
```

---

## 🔴 العطل الأصلي (للتوثيق — اتصلّح فوق)

**ده مش تخمين — ده تتبّع للكود:**

```
lib/push.js       →  Notifications.getDevicePushTokenAsync()
                     على أندرويد بيرجّع توكن FCM ✅
                     على iOS   بيرجّع توكن APNs الخام ❌

core.py:1134      →  firebase_client.send_fcm_push(device_token=…)
firebase_client   →  messaging.Message(token=device_token)
                     Firebase Admin SDK **بيطلب توكن FCM**،
                     وبيرفض توكن APNs بـ Invalid registration token
```

ودليل تاني: `app.json` فيه `android.googleServicesFile` بس — **مفيش
`ios.googleServicesFile`** (`GoogleService-Info.plist`). يعني Firebase
على iOS مش متظبّط من الأصل.

والقاعدة دلوقتي فيها ٤ توكنات، **كلهم `android`** — فمحدش جرّب iOS بعد.

### الحل — اختار واحد

**(أ) Firebase على iOS كمان** — التطبيق يفضل زي ما هو والسيرفر مايتغيّرش
```bash
npx expo install @react-native-firebase/app @react-native-firebase/messaging
```
+ نزّل `GoogleService-Info.plist` من Firebase Console وحطه في `apps/mobile/`
+ ضيف في `app.json`:
```json
"ios": { "googleServicesFile": "./GoogleService-Info.plist" },
"plugins": ["@react-native-firebase/app", …]
```
+ ارفع **مفتاح APNs** (`.p8`) في Firebase Console ← Cloud Messaging
⚠️ بعد كده لازم `development build` — Expo Go مش هيشغّل الـnative ده.

**(ب) خدمة Expo للإشعارات** — أخف، بس السيرفر بيتغيّر
- `lib/push.js`: `getDevicePushTokenAsync()` → `getExpoPushTokenAsync({ projectId })`
- السيرفر: بدل Firebase Admin، `POST https://exp.host/--/api/v2/push/send`
- بتشتغل على النظامين بنفس الكود، ومحتاجة مفتاح APNs برضه (EAS بيتولّاه)

**رأيي:** (أ) لو أندرويد شغّال كويس ومش عايز تلمس السيرفر. (ب) لو
بتبدأ من نضيف وعايز كود واحد للنظامين.

---

## اللي محتاج منك (مش قادر أعمله)

### ١. حساب Apple Developer
٩٩ دولار/سنة من [developer.apple.com](https://developer.apple.com/programs/).
من غيره مفيش بناء ولا رفع.

### ٢. تسجيل الدخول في EAS
```bash
cd apps/mobile
npx eas-cli@latest login        # تفاعلي — لازم إنت
npx eas-cli@latest whoami       # المفروض يقول etch.2002
```

### ٣. تعبئة `eas.json`
حط القيم الحقيقية مكان الأماكن الفاضية في `submit.production.ios`:

| المفتاح | تجيبه منين |
|---|---|
| `appleId` | إيميل حساب آبل بتاعك |
| `appleTeamId` | Apple Developer ← Membership ← Team ID (١٠ خانات) |
| `ascAppId` | App Store Connect ← التطبيق ← App Information ← Apple ID |

⚠️ `ascAppId` مش هيبقى موجود غير بعد ما تعمل التطبيق في App Store
Connect. لو لسه، اعمل بناء الأول وسيب `eas submit` يسألك.

---

## الخطوات بالترتيب

```bash
cd apps/mobile

# ١. تجربة سريعة على تليفونك — من غير أي حساب
npx expo start                      # امسح الـQR بـExpo Go
# ⚠️ الإشعارات مش هتشتغل هنا (محتاجة بناء حقيقي)

# ٢. الشهادات — EAS بيولّدها لوحده
npx eas-cli@latest credentials -p ios

# ٣. أول بناء — للتجربة على جهازك
npx eas-cli@latest build -p ios --profile preview

# ٤. بناء الإنتاج
npx eas-cli@latest build -p ios --profile production

# ٥. الرفع لـTestFlight
npx eas-cli@latest submit -p ios --profile production
```

---

## حاجات صغيرة تستاهل قبل الرفع

- **`splash` مالهاش `image`** — لون خلفية بس (`#0D1126`). شغّال، بس شاشة
  البداية هتبقى لون سادة من غير لوجو.
- **مفيش `updates` ولا `runtimeVersion`** — يعني تحديثات OTA مقفولة. أي
  تعديل = بناء جديد ومراجعة آبل. لو عايز تعدّل من غير مراجعة، شغّل
  EAS Update.
- **`ios.supportsTablet: true`** — يعني آبل هتراجع التطبيق على iPad
  كمان، ولازم يبقى شكله مظبوط هناك. لو مش مستهدف iPad، خليها `false`
  ووفّر دورة رفض.
