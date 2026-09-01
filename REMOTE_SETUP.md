# دليل الشغل من أي مكان (سفر / لاب توب تاني)

الملف ده فيه كل اللي محتاجه عشان تشتغل على المشروع من أي جهاز، من غير
ما تفك الهارد ولا تنقل ملفات بإيدك.

> **القاعدة الأساسية:** الكود كله على GitHub. الحاجة الوحيدة اللي **مش**
> على GitHub هي ملفات كلمات السر — ودي بتتسحب من السيرفر مباشرة.

---

## أول مرة بس — تجهيز الجهاز الجديد

### ١. البرامج المطلوبة

نزّلهم بالترتيب ده:

| البرنامج | الرابط | ليه |
|---|---|---|
| **Git** | https://git-scm.com/download/win | تنزيل الكود ورفعه |
| **Node.js** (نسخة LTS) | https://nodejs.org | الواجهة وبناء التطبيق |
| **Python 3.11+** | https://www.python.org/downloads/ | السيرفر |
| **VS Code** | https://code.visualstudio.com | محرر الكود |

> ⚠️ وقت تثبيت Python، **علّم على `Add Python to PATH`** في أول شاشة.
> لو نسيت، الأوامر مش هتشتغل ولازم تعيد التثبيت.

### ٢. نزّل الكود

افتح PowerShell واكتب:

```powershell
cd C:\
git clone https://github.com/heshamhussin961-design/gamified-crm.git
cd gamified-crm
```

### ٣. اسحب ملفات كلمات السر من السيرفر

دي **٣ ملفات** مش موجودة على GitHub عن قصد (فيها مفاتيح حساسة).
اسحبهم من السيرفر مباشرة:

```powershell
# ملف الإعدادات الرئيسي (مفاتيح قاعدة البيانات وواتساب والذكاء الاصطناعي)
scp root@169.58.27.253:/root/gamified-crm/.env .

# بيانات اختبارات المتصفح (اختياري — لو مش هتشغّل الاختبارات سيبه)
scp root@169.58.27.253:/root/gamified-crm/.env.e2e .

# مفتاح الرفع على Google Play
scp root@169.58.27.253:/root/gamified-crm/apps/mobile/play-service-account.json apps/mobile/
```

هيطلب منك باسورد السيرفر. لو الأمر `scp` مش شغال، افتح **Git Bash**
(بيتثبت مع Git) واكتب نفس الأوامر منه.

**اتأكد إنهم وصلوا:**

```powershell
Test-Path .env, .env.e2e, apps\mobile\play-service-account.json
```

المفروض يطلع `True` تلات مرات.

### ٤. ثبّت المكتبات

```powershell
pip install -r requirements.txt
npm install
cd apps\mobile
npm install
cd ..\..
```

### ٥. سجّل دخول على EAS (لبناء التطبيق)

```powershell
npx eas-cli login
```

الحساب: **etch.2002**

> لو ظهرلك خطأ `running scripts is disabled`، شغّل ده مرة واحدة:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```

---

## الشغل اليومي

### قبل ما تبدأ — دايمًا

```powershell
git pull
```

بيجيب آخر التعديلات. **ماتنساهاش**، وإلا هتشتغل على نسخة قديمة.

### بعد ما تخلص — دايمًا

```powershell
git add .
git commit -m "وصف التعديل"
git push
```

### تشغيل السيرفر محليًا للتجربة

```powershell
python app.py
```

بعدها افتح المتصفح على: `http://localhost:5000`

### فحص الواجهة قبل الرفع

```powershell
npm run check
```

بيتشغّل تلقائيًا مع `git push` كمان. لو طلّع أخطاء، **صلّحها قبل ما ترفع**.

---

## النشر على السيرفر الحقيقي

⚠️ **الترتيب ده مهم — ماتقلبوش:**

```powershell
# 1) ارفع الكود على GitHub من جهازك
git push
```

```bash
# 2) ادخل السيرفر ونفّذ النشر
ssh root@169.58.27.253
bash /root/deploy.sh
```

```bash
# 3) لو فيه تعديل على قاعدة البيانات (SQL) — نفّذه دلوقتي
docker exec -i alsaeb-postgres psql -U alsaeb -d alsaeb < ملف.sql

# 4) وبعدها بس
docker restart alsaeb-postgrest
```

> خطوات ٣ و٤ مش محتاجينهم إلا لو فيه تعديل على جداول قاعدة البيانات.

---

## بناء تطبيق الموبايل

```powershell
cd apps\mobile
```

| المطلوب | الأمر |
|---|---|
| نسخة APK للتجربة السريعة | `npx eas-cli build -p android --profile preview` |
| نسخة Google Play | `npx eas-cli build -p android --profile production` |
| رفعها على Google Play | `npx eas-cli submit -p android --latest` |
| نسخة آيفون | `npx eas-cli build -p ios --profile production` |
| رفعها على App Store | `npx eas-cli submit -p ios --latest` |

**قبل أي بناء، شغّل ده وتأكد إنه بيقول 18/18:**

```powershell
npx expo-doctor
```

> ⚠️ **درس اتعلمناه بالطريقة الصعبة:** مرة التطبيق فضل يكرش على الأندرويد
> والآيفون ٣ بناءات ورا بعض، والسبب كان مكتبة سحبت معاها نسخ من SDK 57
> جوه مشروع شغال على SDK 54. `expo-doctor` كان هيكشفها في ثانية.
> **شغّله بعد أي `npm install` في مجلد التطبيق.**

لو ظهرت مشكلة نسخ، الحل:

```powershell
npx expo install --fix
```

---

## معلومات السيرفر

| الحاجة | القيمة |
|---|---|
| الآي بي | `169.58.27.253` |
| المستخدم | `root` |
| مجلد المشروع | `/root/gamified-crm` |
| أمر النشر | `bash /root/deploy.sh` |
| الموقع | https://al-saeb-crm.online |

### أوامر مفيدة على السيرفر

```bash
# تشوف الكونتينرات شغالة ولا لأ
docker ps

# تشوف أخطاء السيرفر
docker logs alsaeb-crm --tail 100

# تشوف أخطاء التطبيقات والمتصفحات (مفيد جدًا لو حد اشتكى)
docker exec alsaeb-crm tail -50 /app/uploads/clienterr.log

# تعيد تشغيل السيرفر
cd /root/gamified-crm && docker compose up -d --force-recreate app
```

---

## الطريقة التانية: تشتغل على السيرفر مباشرة من VS Code

مفيدة لو عايز تعدّل حاجة سريعة من أي جهاز من غير تجهيز.

1. في VS Code، نزّل إضافة **Remote - SSH**
2. `Ctrl+Shift+P` → اكتب `Remote-SSH: Connect to Host`
3. اكتب: `root@169.58.27.253`
4. افتح فولدر `/root/gamified-crm`

**⚠️ خد بالك:** ده السيرفر الحقيقي اللي الفريق شغال عليه. أي غلطة
تظهر للكل على طول. ومش هتقدر تبني التطبيق من هناك (البناء محتاج
حساب EAS على جهازك).

---

## لو حصلت مشكلة

| المشكلة | الحل |
|---|---|
| `python` مش متعرّف | ثبّت Python تاني وعلّم على "Add to PATH" |
| `npx` بيقول scripts disabled | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `scp` مش شغال | استخدم **Git Bash** بدل PowerShell |
| السيرفر المحلي مش بيشتغل | اتأكد إن ملف `.env` موجود في الفولدر الرئيسي |
| `git push` مرفوض | اعمل `git pull` الأول وبعدين `push` |
| التطبيق بيكرش بعد تعديل | `cd apps\mobile && npx expo-doctor` |

---

## قائمة تأكيد قبل السفر ✈️

- [ ] `git push` — كل الشغل مرفوع
- [ ] جرّبت `git clone` على اللاب توب **وانت لسه هنا**
- [ ] سحبت الـ٣ ملفات من السيرفر ونسختها في مكان آمن
- [ ] `python app.py` اشتغل على اللاب توب
- [ ] `npx eas-cli login` نجح
- [ ] باسورد السيرفر معاك
