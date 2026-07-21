#!/bin/bash
# ═══════════════════════════════════════════════════════════
#  إعداد Flutter وبناء نسخة تجربة من تطبيق الآيفون/الأندرويد
#  بيشتغل على السيرفر — مايلمسش الـ CRM الشغّال
# ═══════════════════════════════════════════════════════════
set -e
FL=/opt/flutter
SRC=/root/AlSaebFlutter        # ارفع مجلد lib + pubspec.yaml هنا

echo "════════ 1) تنزيل Flutter ════════"
if [ ! -d "$FL" ]; then
  apt-get install -y -qq git curl unzip xz-utils >/dev/null
  git clone -q --depth 1 -b stable https://github.com/flutter/flutter.git $FL
fi
export PATH="$FL/bin:$PATH"
git config --global --add safe.directory $FL
flutter --version | head -1

echo "════════ 2) Android SDK ════════"
export ANDROID_HOME=/opt/android-sdk
export PATH="$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$PATH"
export JAVA_HOME=$(dirname $(dirname $(readlink -f $(which javac))))
flutter config --android-sdk $ANDROID_HOME >/dev/null 2>&1 || true
yes | flutter doctor --android-licenses >/dev/null 2>&1 || true

echo "════════ 3) توليد مشروع Flutter ════════"
cd /root
if [ ! -d alsaeb_crm ]; then
  flutter create --org com.alsaeb --project-name alsaeb_crm alsaeb_crm >/dev/null
fi
# انسخ الكود بتاعنا فوق القالب
cp -r $SRC/lib/* alsaeb_crm/lib/ 2>/dev/null
cp $SRC/pubspec.yaml alsaeb_crm/pubspec.yaml
cd alsaeb_crm

echo "════════ 4) الحزم ════════"
flutter pub get 2>&1 | tail -4

echo "════════ 5) صلاحية الإنترنت (أندرويد) ════════"
grep -q "android.permission.INTERNET" android/app/src/main/AndroidManifest.xml || \
  sed -i 's#<application#<uses-permission android:name="android.permission.INTERNET"/>\n    <application#' android/app/src/main/AndroidManifest.xml

echo "════════ 6) بناء APK للتجربة (10 دقايق أول مرة) ════════"
flutter build apk --release 2>&1 | tail -15

APK=build/app/outputs/flutter-apk/app-release.apk
if [ -f "$APK" ]; then
  mkdir -p /var/www/apk
  cp "$APK" /var/www/apk/AlSaeb-Flutter.apk
  chmod 644 /var/www/apk/AlSaeb-Flutter.apk
  echo ""
  echo "══════════════════════════════════════════"
  echo " ✅ نسخة Flutter اتبنت — جرّبها على الموبايل:"
  echo "    https://al-saeb-crm.online/apk/AlSaeb-Flutter.apk"
  echo "══════════════════════════════════════════"
else
  echo "❌ البناء فشل — ابعتلي آخر 15 سطر فوق"
fi
