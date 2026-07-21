#!/bin/bash
# ═══════════════════════════════════════════════════════════
#  بناء تطبيق الأندرويد على السيرفر ونشره للتحميل المباشر
#  آمن: مايلمسش الـ CRM الشغّال خالص
# ═══════════════════════════════════════════════════════════
set -e
SDK=/opt/android-sdk
REPO=/root/gamified-crm
APP=$REPO/AlSaebMobile
KS=/root/alsaeb-release.jks
DOMAIN=al-saeb-crm.online

echo "════════ 1) الأدوات الأساسية ════════"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq openjdk-17-jdk unzip wget >/dev/null
export JAVA_HOME=$(dirname $(dirname $(readlink -f $(which javac))))
echo "   ✅ JDK: $(java -version 2>&1 | head -1)"

echo "════════ 2) Android SDK ════════"
if [ ! -d "$SDK/cmdline-tools/latest" ]; then
  mkdir -p $SDK/cmdline-tools
  wget -q -O /tmp/cmdt.zip https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip
  unzip -q -o /tmp/cmdt.zip -d /tmp/cmdt
  mv /tmp/cmdt/cmdline-tools $SDK/cmdline-tools/latest
  echo "   ✅ اتحمّلت أدوات السطر"
else
  echo "   ✅ موجودة قبل كده"
fi
export ANDROID_HOME=$SDK
export PATH=$SDK/cmdline-tools/latest/bin:$SDK/platform-tools:$PATH
yes | sdkmanager --licenses >/dev/null 2>&1 || true
sdkmanager "platform-tools" "platforms;android-34" "build-tools;34.0.0" >/dev/null 2>&1
echo "   ✅ SDK 34 + build-tools جاهزين"

echo "════════ 3) آخر نسخة من الكود ════════"
cd $REPO && git pull --ff-only 2>&1 | tail -2

echo "════════ 4) إصلاح تعارض Gradle ════════"
# AGP 8.5.2 مايشتغلش مع Gradle 9 — بنثبّت 8.9
sed -i 's|gradle-9\.[0-9.]*-bin\.zip|gradle-8.9-bin.zip|' \
  $APP/gradle/wrapper/gradle-wrapper.properties
echo "   ✅ $(grep distributionUrl $APP/gradle/wrapper/gradle-wrapper.properties)"

echo "════════ 5) مفتاح التوقيع ════════"
if [ ! -f "$KS" ]; then
  PW=$(head -c 18 /dev/urandom | base64 | tr -d '/+=' | head -c 20)
  keytool -genkeypair -v -keystore $KS -alias alsaeb \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -storepass "$PW" -keypass "$PW" \
    -dname "CN=AlSaeb CRM, O=AlSaeb, C=AE" >/dev/null 2>&1
  echo "STORE_PW=$PW" > /root/.alsaeb-keystore.env
  chmod 600 /root/.alsaeb-keystore.env $KS
  echo "   ✅ اتعمل مفتاح جديد — محفوظ في /root/.alsaeb-keystore.env"
  echo "   ⚠️  خد نسخة احتياطية من $KS — من غيره مش هتقدر تنزّل تحديثات"
else
  echo "   ✅ المفتاح موجود"
fi
source /root/.alsaeb-keystore.env

echo "════════ 6) ضبط التوقيع في إعدادات البناء ════════"
python3 - <<'PY'
import re, os
p = "/root/gamified-crm/AlSaebMobile/app/build.gradle.kts"
s = open(p, encoding="utf-8").read()

# رقم النسخة +1
m = re.search(r'versionCode\s*=\s*(\d+)', s)
vc = int(m.group(1)) + 1
s = re.sub(r'versionCode\s*=\s*\d+', 'versionCode = %d' % vc, s)
s = re.sub(r'versionName\s*=\s*"[^"]*"', 'versionName = "1.%d"' % vc, s)

if "signingConfigs" not in s:
    sign = '''    signingConfigs {
        create("rel") {
            storeFile = file(System.getenv("KS_PATH") ?: "/root/alsaeb-release.jks")
            storePassword = System.getenv("KS_PW")
            keyAlias = "alsaeb"
            keyPassword = System.getenv("KS_PW")
        }
    }
'''
    s = s.replace("    buildTypes {", sign + "    buildTypes {", 1)
    s = s.replace("        release {",
                  '        release {\n            signingConfig = signingConfigs.getByName("rel")', 1)

open(p, "w", encoding="utf-8").write(s)
open("/tmp/vc.txt", "w").write(str(vc))
print("   ✅ نسخة رقم %d، التوقيع متظبط" % vc)
PY
VC=$(cat /tmp/vc.txt)

echo "════════ 7) البناء (ممكن ياخد 5-10 دقايق أول مرة) ════════"
cd $APP
export KS_PATH=$KS KS_PW=$STORE_PW
chmod +x gradlew
./gradlew --no-daemon assembleRelease 2>&1 | tail -20

APK=$(find $APP/app/build/outputs/apk/release -name "*.apk" | head -1)
[ -z "$APK" ] && { echo "❌ البناء فشل — ابعتلي آخر 20 سطر فوق"; exit 1; }
echo "   ✅ اتبنى: $(du -h "$APK" | cut -f1)"

echo "════════ 8) النشر للتحميل ════════"
mkdir -p /root/apk
cp "$APK" /root/apk/AlSaeb-$VC.apk
cp "$APK" /root/apk/AlSaeb-latest.apk
chmod 644 /root/apk/*.apk

CONF=/etc/nginx/sites-available/alsaeb.conf
if ! grep -q "location /apk/" $CONF; then
  cp $CONF ${CONF}.bak
  python3 - <<'PY'
p="/etc/nginx/sites-available/alsaeb.conf"
s=open(p).read()
block='''    location /apk/ {
        alias /root/apk/;
        default_type application/vnd.android.package-archive;
        add_header Content-Disposition "attachment";
    }
'''
i=s.rindex("    location / {")
s=s[:i]+block+s[i:]
open(p,"w").write(s)
PY
  if nginx -t >/dev/null 2>&1; then
    systemctl reload nginx; echo "   ✅ رابط التحميل اتفعّل"
  else
    mv ${CONF}.bak $CONF; systemctl reload nginx
    echo "   ⚠️ nginx رفض — رجّعت القديم. الـ APK في /root/apk/"
  fi
else
  echo "   ✅ الرابط متفعّل قبل كده"
fi
chmod o+x /root 2>/dev/null || true

cat > $REPO/app_version.json <<EOF
{"version_code": $VC, "version_name": "1.$VC",
 "apk_url": "https://$DOMAIN/apk/AlSaeb-$VC.apk",
 "notes": "نسخة محدّثة متوافقة مع السيرفر الجديد", "mandatory": false}
EOF
echo "   ✅ نظام التحديث الذاتي اتظبط"

echo ""
echo "════════ اختبار ════════"
CODE=$(curl -s -o /dev/null -w "%{http_code}" -I https://$DOMAIN/apk/AlSaeb-$VC.apk)
echo "   رابط الـ APK -> $CODE"
curl -s https://$DOMAIN/api/app/version | head -c 200; echo
echo ""
echo "══════════════════════════════════════════"
echo " ✅ خلاص. افتح اللينك ده من الموبايل:"
echo ""
echo "    https://$DOMAIN/apk/AlSaeb-$VC.apk"
echo ""
echo " ⚠️ امسح التطبيق القديم الأول (التوقيع اتغيّر)"
echo "══════════════════════════════════════════"
