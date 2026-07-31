# 📘 AL SAEB CRM — التوثيق الشامل للسيستم

> **المشروع:** AL SAEB CRM — نظام إدارة عملاء عقاري مع جيمفيكشن وذكاء اصطناعي
> **الموقع:** [al-saeb-crm.online](https://al-saeb-crm.online)
> **آخر تحديث:** ٢٤ مايو ٢٠٢٦
> **الإصدار:** v1.1.0 — Gold Edition

---

## 📑 جدول المحتويات

1. [نظرة عامة](#1-نظرة-عامة)
2. [المعمارية التقنية](#2-المعمارية-التقنية)
3. [الأدوار في السيستم](#3-الأدوار-في-السيستم)
4. [الميزات الكاملة](#4-الميزات-الكاملة)
5. [دليل الاستخدام](#5-دليل-الاستخدام)
6. [Keyboard Shortcuts](#6-keyboard-shortcuts)
7. [الـ API Endpoints](#7-الـ-api-endpoints)
8. [اللغات والترجمة](#8-اللغات-والترجمة)
9. [ما هو الناقص](#9-ما-هو-الناقص)
10. [خريطة التطوير المستقبلية](#10-خريطة-التطوير-المستقبلية)

---

# ١. نظرة عامة

## 🎯 الهدف من السيستم

AL SAEB CRM هو **سيستم متكامل لإدارة عملاء العقارات** بنكهة **جيمفيكشن (Gamification)** عشان يحفز فريق المبيعات. السيستم بيدمج:

- 🏢 **CRM تقليدي** — ليدز، عقارات، عمليات، عمولات
- 🎮 **عناصر لعبية** — XP، Levels، Coins، Badges، Quests، Leaderboard
- 🤖 **ذكاء اصطناعي** — Gemini AI لتحليل الليدز وبوتات WhatsApp
- 📱 **PWA + Web** — يشتغل على الموبايل والكمبيوتر
- 🌐 **عربي + إنجليزي** مع dark/light mode

## 👥 الفئة المستهدفة

- شركات وساطة عقارية في الإمارات (٥-١٠٠ موظف)
- فرق مبيعات بحاجة لمتابعة دقيقة للأداء
- مديري شركات يبغوا dashboards وتقارير

## 🏆 ما يميز السيستم

1. **جيمفيكشن حقيقي**: ليس مجرد points — في عالم 3D و map تفاعلية
2. **AI integrated**: تحليل ليدز + بوتات واتساب + AI Coach
3. **متعدد المنصات**: Web (Admin) + PWA (Agent) + Game 3D + Journey Map
4. **عربي/إنجليزي ديناميكي**: تبديل فوري لكل النصوص
5. **براند موحّد**: ذهبي/أسود مطابق للوجو AL SAEB

---

# ٢. المعمارية التقنية

## 🔧 Tech Stack

### Backend
| المكون | التقنية |
|--------|---------|
| API Framework | **Flask** (Python 3.10) — ملف واحد، 221 مسار |
| WSGI Server | **Gunicorn** (4 workers, 8 threads) داخل Docker |
| قاعدة البيانات | **PostgreSQL محلي على الـ VPS** عبر **PostgREST** — كل داتا الـ CRM |
| المصادقة | **Supabase Auth** (JWT) — دي حاجة Supabase الوحيدة المتبقية |
| Realtime | **Supabase Realtime** (WebSocket) |
| Storage | **ملفات محلية** (`storage_local.py`) — Nginx بيقدّمها في الإنتاج |
| AI Provider | **Gemini → Claude → OpenAI** (سلسلة أولويات + fallback heuristic) |
| WhatsApp | **Meta Business API** (Graph v25.0) + **بوابة Baileys QR** (Node) للحسابات المتعددة |
| Push Notifications | **Web Push (VAPID)** + **FCM** (`fcm.py` / `firebase_client.py`) |
| Reverse Proxy | **Nginx** + Let's Encrypt SSL |

> ⚠️ **معمارية Dual-DB.** `db.table(...)` و`db.rpc(...)` بيروحوا على PostgreSQL المحلي،
> و`supabase.auth.*` بس اللي بيروح على Supabase. **متستخدمش `supabase.table()`** في كود جديد.
> لو `LOCAL_POSTGREST_URL` مش متظبّط، كل حاجة بترجع لـ Supabase (الوضع القديم) — عشان
> النظام يفضل قابل للنشر من غير VPS.

### Frontend
| المكون | التقنية |
|--------|---------|
| Framework | **Vanilla JS** + Tailwind CSS (CDN) |
| 3D Engine | **Three.js** (r160) |
| 2D Map | **SVG** (custom) |
| Charts | **Chart.js** |
| PWA | Service Worker + Manifest |
| State | LocalStorage (لغة، theme، JWT) |

### Hosting
- **VPS:** `169.58.27.253` (`root@vmi3444248`، المشروع في `/root/gamified-crm`)
- **Domain:** `al-saeb-crm.online` (SSL محصّن)
- **كل حاجة بتشتغل بـ Docker** — 4 كونتينرات:
  `alsaeb-crm` (التطبيق) · `alsaeb-postgres` (قاعدة البيانات) ·
  `alsaeb-postgrest` (طبقة البيانات) · `alsaeb-wa-gateway` (واتساب)

## 📦 الـ Codebase

```
gamified-crm/
├── app.py                    # Flask app (~8,900 سطر، 221 مسار)
├── db_client.py              # طبقة Dual-DB (PostgREST محلي + Supabase fallback)
├── storage_local.py          # رفع الملفات محلياً
├── ai_client.py              # سلسلة مزوّدي الذكاء (Gemini→Anthropic→OpenAI)
├── bot_agents.py             # منطق الـ 3 بوتات
├── escalation.py             # تحويل العملاء للمناديب + التذكير
├── outreach.py               # حصاد الأرقام + التواصل الجماعي
├── ml_scoring.py             # تقييم الليدز بالـ ML
├── whatsapp_client.py        # WhatsApp Graph API
├── wa_gateway.py             # عميل بوابة Baileys
├── schema_local.sql          # سكيما السيرفر (PostgreSQL) ← ده اللي بتعدّل فيه
├── schema_complete.sql       # سكيما Supabase (الوضع القديم، بـ RLS)
├── templates/
│   ├── admin.html            # اللوحة الموحّدة — أدمن + مدير + مندوب (~13,750 سطر)
│   ├── world.html            # العالم ثلاثي الأبعاد (Three.js)
│   ├── map.html              # خريطة الرحلة (AL SAEB Tower)
│   ├── skills.html           # شجرة المهارات
│   └── privacy.html          # سياسة الخصوصية (مطلوبة لجوجل بلاي)
├── static/
│   ├── i18n.js               # قاموس الترجمة + applyI18n()
│   ├── i18n_extra.js         # خريطة عربي→إنجليزي (بتتدمج تلقائياً)
│   ├── game/                 # محرّك Three.js (engine/ world/ player/)
│   ├── game3d/assets/        # موديلات GLB
│   ├── manifest.json, sw.js  # PWA
│   └── logo.png
├── gateway/                  # بوابة واتساب Node (Baileys)
├── apps/mobile/              # تطبيق Expo (أندرويد + آيفون)
├── apps/desktop/             # تطبيق Electron (ويندوز)
├── scripts/                  # استيراد + migration + نسخ احتياطي
└── tests/                    # 40+ ملف اختبار (FakeSupabase)
```

> ⚠️ **مفيش `templates/agent.html`.** صفحة المندوب المنفصلة اتشالت والنظام اتوحّد في
> `admin.html`؛ الصلاحيات هي اللي بتتحكم في اللي بيظهر. مسار `/agent` بيعمل redirect
> على `/admin`. متعملهاش تاني.

## 💰 التكلفة التشغيلية الشهرية

| البند | التكلفة |
|------|--------|
| VPS Hostinger/Contabo | ~$5-10 |
| Supabase (Free tier) | $0 |
| Gemini API | $0 (free tier) |
| WhatsApp Business | $0 (free 1000 conv/mo) |
| Domain + SSL | $0 (Let's Encrypt) |
| **المجموع** | **~$5-10/شهر** |

---

# ٣. الأدوار في السيستم

## 👔 Admin
- صلاحيات كاملة: إدارة موظفين، حذف، تعديل، تقارير
- يدخل عبر `/admin`
- يقدر يقفل/يفتح أي موظف

## 👨‍💼 Manager
- يدير فريق محدد
- يشوف أداء الفريق فقط
- يقدر يعتمد العمليات

## 🎯 Sales Agent
- موظف مبيعات
- يدخل عبر `/agent`
- يشتغل على ليداته فقط
- يكسب XP/Coins من كل action

## 🔒 Locked Employee
- موظف مقفول (banned مؤقتاً)
- مايقدرش يدخل السيستم لحد ما الأدمن يفتحه

---

# ٤. الميزات الكاملة

## 🎯 ٤.١ إدارة الليدز (Leads Management)

### ✅ في الـ Admin Panel
- **عرض كل الليدز** (admin يشوف الكل، agent يشوف بتاعه فقط)
- **إضافة ليد يدوياً** عبر فورم متكامل (اسم، موبايل، مصدر، ميزانية، نوع عقار، إلخ)
- **استيراد Excel** (bulk import مع dedupe)
- **تصدير CSV/PDF**
- **بحث متقدم** بالاسم، الموبايل، الإيميل، الـ AI Summary
- **فلتر بالحالة** (جديد، اتواصل، مهتم، ميتنج، تفاوض، فاز، خسارة)
- **توزيع تلقائي** على الفريق (round-robin، random، حسب الأداء)
- **حذف بـ soft delete**

### ✅ في الـ Agent App
- **قائمة ليدزي** مع status chips
- **بحث + فلتر**
- **تفاصيل الليد** مع تاريخ المحادثة كاملاً
- **Actions:** call, whatsapp, meeting, close deal, note
- **AI Analysis** — Gemini يحلل الليد ويقترح خطوة
- **Lead Lock** — قفل الليد بحيث لا يتعامل عليه موظف تاني
- **تغيير الحالة** عبر الـ state machine
- **Status History** — كل تغيير حالة بيتسجل

### 🎮 الـ XP من Actions
| الإجراء | XP | Coins |
|---------|-----|-------|
| WhatsApp مبعوت | +10 | +1 |
| WhatsApp مستقبل | +5 | +0 |
| مكالمة | +15 | +2 |
| اجتماع | +50 | +10 |
| إغلاق صفقة | +100-500 | +50-100 |
| ملاحظة | +5 | +0 |
| استخدام AI hint | +5 | +0 |

---

## 🏢 ٤.٢ نظام العقارات (Listings)

- **إضافة عقار** مع تفاصيل (نوع، سعر، غرف، حمامات، مساحة، عنوان، إمارة)
- **ربط بالمالك** (Owner)
- **حالة:** متاح، مباع، إيجار، خارج السوق
- **صور** (يتم رفعها للـ Archive)
- **Off-Plan** قسم منفصل للمشاريع تحت الإنشاء
- **خريطة العقارات** (Leaflet map) مع pins

---

## 💰 ٤.٣ نظام العمليات (Transactions)

### تفاصيل العملية الكاملة (٤ Tabs):

**Tab 1: الأساسيات**
- العقار من القائمة
- المشتري/المستأجر (ليد)
- نوع العملية (بيع/إيجار)
- المبلغ + نسبة العمولة + العمولة المحسوبة
- تاريخ العقد
- ملاحظات

**Tab 2: تفاصيل العقار**
- نوع العقار (شقة/فيلا/تاون هاوس/مكتب/أرض/تجاري)
- عنوان العقار + العنوان الكامل
- الإمارة
- المساحة (sqft)
- غرف نوم + حمامات
- مفروشة (Y/N)

**Tab 3: الطرف الآخر (المالك/المشتري/المستأجر)**
- الدور (مالك/بائع/مشتري/مستأجر/مؤجر)
- الاسم الكامل
- الموبايل + الإيميل
- رقم الهوية/الإقامة
- الجنسية

**Tab 4: البروكر**
- اسم الشركة + اسم الوكيل
- الموبايل + الإيميل
- رقم رخصة RERA
- حصة العمولة (%)

### Workflow الاعتماد
- agent → ينشئ العملية
- manager/admin → يعتمدها
- تتسجل في إجمالي الصفقات للموظف

---

## 👥 ٤.٤ إدارة الفريق (Team)

- **عرض الفريق** ككروت مع avatar + XP + level + deals + coins
- **إضافة موظف** (يخلق Supabase Auth user تلقائياً)
- **تعديل** بيانات الموظف (اسم، إيميل، دور، title، password)
- **حذف** (مع cascade على كل الجداول المرتبطة)
- **🔒 قفل/فتح** الموظف بضغطة واحدة
- **🎮 تبديل** بين وضع احترافي / وضع لعب
- **👤 بروفايل تفصيلي** عند الضغط على أي موظف:
  - Level + XP + Coins + Deals + Rank
  - Sparkline 14 يوم
  - الـ Badges المكتسبة
  - آخر 5 ليدز
  - إحصائيات 30 يوم

---

## 📅 ٤.٥ نظام الحضور (Attendance)

### للموظف
- **Check-in** بضغطة "وصلت" + GPS تحقق من الموقع
- **Check-out** بضغطة "مشيت"
- **Live Timer** يعد وقت العمل
- **تسجيل تلقائي** لساعات العمل + موقع GPS

### للأدمن
- **Daily View** — كل موظف وحالته اليوم (حاضر/غائب/منصرف)
- **Monthly Report** — تقرير شهري بساعات كل موظف
- **Filtering** حسب التاريخ والفريق

---

## 🎮 ٤.٦ الجيمفيكشن (Gamification)

### الأساسيات
- **XP & Levels** — نظام تقدم
- **Coins** — عملة افتراضية تشترى بها cosmetics
- **Badges** — شارات الإنجاز
- **Daily Streak** — متابعة يومية + بونص
- **Stamina** — طاقة تنفد، تشحن في غرفة الاستراحة

### الـ Quests
- مهام يومية تتولد تلقائياً (مثلاً: "اقفل 3 صفقات اليوم")
- مكافآت XP/Coins عند الإنجاز
- بتظهر في الـ Home + 3D World

### الـ Leaderboard
- Top 10 لاعبين
- Filter (أسبوعي/شهري/كل الوقت)
- يظهر للموظفين + الأدمن
- Big TV في 3D Office تعرضه live

### الـ Store
- شراء items بالـ Coins
- Cosmetics (ألوان أفاتار، items للمكتب)
- يتم عرضها في الـ 3D World على مكتبك

### الـ Special Events (في 3D)
- **🔥 Hot Lead** — ليد ساخن يظهر، أول واحد يصل ياخده
- **👔 CEO Visit** — XP × 2 لمدة دقيقتين
- **☕ Morning Meeting** — كل الـ NPCs بيتجمعوا
- **🎉 Party Mode** — موسيقى + ألوان متغيرة
- **🚨 Fire Drill** — تنبيه

### الـ Achievements Popup
- لما تكسب badge جديدة → cinematic popup ذهبي
- مع confetti + صوت

---

## 🎮 ٤.٧ العالم 3D (Game3D)

### الـ Scenes الـ 3
1. **🏠 البيت** — غرفة نوم + مطبخ + صالة
2. **🌆 المدينة** — شوارع متقاطعة + 30 مبنى + إشارات مرور
3. **🏢 المكتب** — 20 مكتب + zones + أرضية رخامية

### الميكانيكا
- **تحكم WASD/أسهم** + Shift للجري
- **Mouse/Touch** للكاميرا
- **Joystick** على الموبايل
- **🚗 سواقة العربية** في المدينة:
  - W تسارع، S فرامل، A/D ستيرنغ
  - عداد سرعة
  - الموتور صوته بيتغير مع السرعة

### الـ GPS النظام
- بانر فوق الشاشة بيوجهك (يمين/شمال/مستقيم)
- محطات تصل لها

### الـ Traffic Lights
- 4 إشارات في التقاطع
- State machine: أحمر → أخضر → أصفر → أحمر
- صوت بيب لما تتغير

### الـ Interaction Zones
- 💼 افتح CRM (يفتح iframe لـ `/agent`)
- 🏆 لوحة المتصدرين
- ☕ غرفة الاستراحة (يشحن stamina)
- 🎯 المهام
- 🏠 الذهاب للبيت
- 🚗 اركب العربية

### الـ Multiplayer
- لاعبين تانيين بيظهروا كـ ghost characters
- اسم فوق رأس كل واحد
- 🤝 Hi-Five (مفتاح H)
- 💃 Emotes (مفاتيح 1-5)
- Position broadcast كل 100ms عبر Supabase Realtime

### الـ Mini-games (في المكتب)
- 🏀 **Basketball** — حلقة في الـ break room
- 🎯 **Darts** — على الحائط الشرقي

### الـ AI Coach
- بوت AI بيظهر فوق رأسك كل 90 ثانية
- نصايح ذكية من Gemini مبنية على أداءك

### الـ NPCs
- زمايل افتراضيين على المكاتب الفاضية
- ٢٠ مكتب، حوالي ١٤ منهم فيهم NPCs
- أنيميشن تنفس + رأس بتلف (typing)
- تكلمهم بمفتاح **T** → Gemini chatbot

### الـ Boss / Villain
- كل 4-8 دقايق يظهر "خصم" أحمر
- تهزمه بإقفال صفقات في الـ CRM (3 hits)
- مكافأة +100 XP + Achievement

### الـ Camera Modes
- **F1** متابعة (default)
- **F2** Orbit
- **F3** Top-down
- **F4** FPS

### الـ Day/Night Cycle
- دورة 5 دقائق
- شروق → ظهر → غروب → ليل
- السماء بتغير لونها
- ٣ scenes بإضاءة مختلفة

### الـ Photo Mode (مفتاح P)
- يوقف اللعبة
- 5 filters (عادي، دافي، بارد، أبيض/أسود، sepia)
- 📸 يحفظ screenshot

### الـ Pet 🐶
- robot صغير ذهبي بيلحقك
- antenna أحمر بيلمع

### الـ Shop
- مبنى محل في المدينة، تدخله، تفتح المتجر
- 🚁 **Drone Delivery** — لما تشتري، drone بيطير من السما ويوصل المنتج لمكتبك

### الـ Quick Travel (مفتاح M)
- خريطة تختار: 🏠 / 🌆 / 🏢
- ضغطة → fade transition

### الـ Customization (مفتاح C)
- 8 ألوان للأورا حوالين شخصيتك
- slider للسرعة (1.5-4 م/ث)

### الـ Big TV
- شاشة 6×3.5 متر في المكتب
- Top 5 leaderboard live (يتحدث كل 45 ثانية)

### الـ Trophy Room
- 6 plinths في الـ NE corner
- الـ badges المكتسبة بتظهر ذهبية، المقفولة رمادية

### الـ Cinematic Recap
- عند الغروب → overlay سينمائي بإحصائيات اليوم
- XP، صفقات، رسايل، مكالمات
- رسالة تشجيع حسب أداءك

### الـ Weather
- مطر random كل ١-٣ دقائق احتمال 35%

---

## 🗺️ ٤.٨ خريطة AL SAEB Tower

### المفهوم
**برج ذهبي عمودي** يمثل رحلتك. كل ما تكسب XP، تتقدم في البرج.

### الـ 10 محطات (مناطق دبي حقيقية)
| # | المنطقة | اللقب | XP المطلوب |
|---|---------|------|------------|
| 1 | 🌅 ديرة | مبتدئ | 0 |
| 2 | 🕌 بر دبي | متدرب | 200 |
| 3 | 🏘️ الكرامة | باحث | 500 |
| 4 | 🎯 القوز | صياد ليدز | 1,000 |
| 5 | 🏢 الخليج التجاري | محترف | 2,000 |
| 6 | 🛥️ دبي مارينا | خبير | 3,500 |
| 7 | ✨ وسط مدينة دبي | بائع نجم | 5,500 |
| 8 | 🏖️ شاطئ جميرا | نخبة | 8,000 |
| 9 | 🌴 نخلة جميرا | ملك المبيعات | 11,000 |
| 10 | 👑 برج خليفة | الأسطورة | 15,000 |

### كل محطة فيها:
- **شوارع حقيقية** (Sheikh Zayed Road، Marina Walk، Mohammed Bin Rashid Blvd، إلخ)
- **3 كافيهات/مطاعم حقيقية** (Arabian Tea House، % Arabica، Tom & Serg، إلخ)
- **كافأة** (XP بونس + Coins)

### الـ Skill Branches (٥ فروع)
- 📞 فرع المكالمات (اعمل 10 مكالمات)
- 💬 فرع واتساب (50 رسالة)
- 🤝 فرع الاجتماعات (20 اجتماع)
- 💎 فرع الصفقات الكبيرة (صفقة 1M+)

### الـ UI
- Progress Header كامل (Lv + XP + Coins + Deals + المحطات المفتوحة)
- Next Milestone Preview (إيه اللي جاي)
- زرار "روح لمحطتي" عائم
- Modal تفاصيل لكل محطة
- Help Banner شرح للاستخدام

---

## 🤖 ٤.٩ الـ AI Bots (٣ بوتات WhatsApp)

### 👨‍💼 خالد (المدير العام) — 30 سنة، مصري
**دور:** يستقبل كل الرسائل ويوزع.
- لو عميل بيسأل عن عقار → يحول ليوسف
- لو حد بيقدم على وظيفة → يحول لسارة
- لو خارج التخصص → يرفض بأدب

### 👔 يوسف (مندوب مبيعات) — 25 سنة، مصري
**دور:** يجمع تفاصيل العميل ويحول لسيلز بشري.
- يسأل: نوع العقار، الغرض، المنطقة، الميزانية، التايم لاين
- لما يجمع 4 معلومات → handoff تلقائي لسيلز متاح
- ينشئ ليد في الـ CRM + push notification للسيلز

### 👩‍💼 سارة (HR) — 27 سنة، مصرية
**دور:** فحص المتقدمين للوظائف.
- تسأل: الاسم، سنوات الخبرة، الراتب المتوقع، التوافر
- تقيم AI Score (0-100)
- لو **مفيد** (Score ≥ 70) → handoff لعمر (الأدمن) + إشعار + يحفظ application
- لو **مش مفيد** → رفض بأدب + يحفظ في الأرشيف

### القاعدة الذهبية
كل بوت **يرد فقط** على تخصصه. لو سُئل عن أي شيء آخر، يقول: "أنا متخصص في X فقط".

### الـ AI Provider
- **Gemini Flash** (مجاناً)
- Fallback: Anthropic Claude → OpenAI GPT → Heuristic

### الـ Admin Monitoring
- صفحة 🤖 **محادثات البوتات** — كل المحادثات النشطة/المحولة
- صفحة 💼 **طلبات التوظيف** — كل المتقدمين بـ AI score + خيار قبول/رفض

---

## 📁 ٤.١٠ نظام الأرشيف (Documents)

- **رفع مستندات** (صور، PDF، Word، Excel، حد أقصى 10MB)
- **ربط بـ entity**: موظف، ليد، عملية، عقار، عقد، عام
- **فئات**: صورة، عقد، هوية، فاتورة، أخرى
- **بحث + فلتر**
- **تنزيل** بضغطة
- **حذف** (soft delete)
- يتخزن في **Supabase Storage bucket: `alsaeb-docs`**

---

## 🎯 ٤.١١ Webhooks النظام

- استقبال ليدز من Facebook Lead Ads
- استقبال ليدز من Custom webhook URL (لـ Property Finder، Bayut، إلخ)
- توقيع HMAC للأمان
- توزيع تلقائي على الفريق

---

## 📊 ٤.١٢ التقارير والتحليلات (KPI)

- **Dashboard Charts**:
  - ترند الصفقات (آخر 7 أيام)
  - توزيع الأنشطة (7 أيام)
  - أداء الفريق
  - توزيع تقييم الليدز (باردة/دافئة/ساخنة)
  
- **KPI Page**:
  - مؤشرات الأداء التفصيلية
  - مقارنات شهرية
  
- **AI Reports** — تحليل ذكي من Gemini للفريق

---

## 🏆 ٤.١٣ المسابقات (Competitions)

- إنشاء مسابقات داخلية
- جوائز XP/Coins
- ترتيب المشاركين

---

## 🔐 ٤.١٤ الأمان (Security)

- **JWT Authentication** عبر Supabase
- **Rate Limiting** in-memory (60 req/min بـ default)
- **CSRF Protection** عبر Bearer/X-Requested-With headers
- **CORS Whitelisting** للـ origins المعتمدة
- **Security Headers** (HSTS، X-Frame-Options، X-XSS-Protection)
- **HTTPS** عبر Let's Encrypt
- **Password Hash** عبر Supabase (bcrypt)
- **Lock Employee** لمنع الدخول
- **Audit Log** لكل actions الأدمن

---

## 📱 ٤.١٥ PWA (Progressive Web App)

- **Add to Home Screen** على Android + iOS
- **Service Worker** للـ offline cache
- **Push Notifications** عبر VAPID
- **Manifest** مع لوجو AL SAEB
- **Theme Color**: ذهبي `#D4A847`

---

## 🌗 ٤.١٦ Dark/Light Mode

- زرار **🌙/☀️** في كل صفحة
- يتحفظ في localStorage
- بيغير:
  - الخلفية
  - الـ cards
  - النصوص
  - الـ borders
  - الـ scrollbar
- **اللوجو الذهبي ثابت** في الـ 2 modes

---

## 🌐 ٤.١٧ الترجمة (i18n)

- **عربي ↔ إنجليزي** instant toggle
- يتحفظ في localStorage
- يغير direction: RTL ↔ LTR
- **١٢٤ مفتاح** مترجم جاهز
- إعادة رسم العناصر الديناميكية عند التبديل

---

# ٥. دليل الاستخدام

## 🚪 الدخول الأول

1. روح [al-saeb-crm.online](https://al-saeb-crm.online)
2. اختار:
   - **📊 لوحة التحكم** (للأدمن)
   - **🎯 صفحة الموظف** (للسيلز)
   - **🎮 العالم 3D** (تجربة لعبية)
   - **🗺️ الخريطة** (رحلة الإنجاز)

## 👔 سير عمل الأدمن

### اليوم الأول
1. ادخل `/admin` بحساب الـ admin
2. اضغط **➕ إضافة موظف** لكل سيلز
3. اضبط **قواعد توزيع الليدز** (التدوير التلقائي)
4. اضبط **Webhooks** لو هتستقبل ليدز من Facebook
5. ارفع **Logo** والـ branding (اللوجو موجود)

### يومياً
- شوف **Dashboard** للنظرة العامة
- راجع **🟢 الأونلاين** widget
- تابع **📅 الحضور**
- اعتمد **العمليات** المعلقة
- راجع **🤖 محادثات البوتات** و **💼 طلبات التوظيف**

### أسبوعياً
- **تقرير KPI**
- **AI Report** للفريق
- **Audit Log** للمراجعة

## 🎯 سير عمل الموظف

### الصباح
1. ادخل `/agent`
2. اضغط **📍 وصلت** (Check-in)
3. شوف **🎯 مهماتك اليوم** + **🔔 الإشعارات**
4. ابدأ الشغل على الليدز

### خلال اليوم
- اضغط **WhatsApp** عشان تبعت رسالة (+10 XP)
- اضغط **Call** للمكالمة (+15 XP)
- **Meeting** لما تحجز ميتنج (+50 XP)
- **Close Deal** لما تقفل (+100-500 XP)
- استخدم **AI Hint** لاقتراحات

### الـ Gamification
- شوف **ترتيبك** في الـ leaderboard
- اشتري **items** من المتجر بالـ coins
- العب في **🎮 العالم 3D** وقت الـ break
- استكشف **🗺️ الخريطة** لتشوف رحلتك

### نهاية اليوم
- اضغط **👋 مشيت** (Check-out)
- شوف **ملخص اليوم** السينمائي

## 🤖 إعداد بوتات الواتساب

### قبل البدء
1. تأكد إن `GEMINI_API_KEY` في `.env`
2. تأكد إن `WHATSAPP_TOKEN` + `WHATSAPP_PHONE_ID` مظبوطين
3. الـ webhook لازم يكون مظبوط في Meta Developer

### كيف يشتغلوا
- أي رسالة جاية على WhatsApp Business → الـ webhook يستقبل
- يمر بالـ orchestrator (خالد)
- خالد يحدد: عقار → يوسف، توظيف → سارة
- يوسف/سارة يجمعوا معلومات + يحولوا لإنسان حقيقي

### مراقبة البوتات
- `/admin#bot-chats` — كل المحادثات
- اضغط أي محادثة لتقرأ السجل الكامل
- `/admin#job-apps` — كل المتقدمين للوظائف

---

# ٦. Keyboard Shortcuts

## 🎮 في الـ Game 3D
| المفتاح | الوظيفة |
|---------|--------|
| `WASD` / أسهم | حركة |
| `Shift` | جري |
| `Space` | تفاعل / Hi-5 |
| `الماوس` (drag) | الكاميرا |
| `1` | 👋 تحية |
| `2` | 💃 رقص |
| `3` | 👏 تشجيع |
| `4` | 👉 إشارة |
| `5` | 🧘 استرخاء |
| `H` | 🤝 Hi-Five لزميل قريب |
| `T` | 🤖 كلم زميل NPC |
| `M` | 🗺️ خريطة سفر سريع |
| `C` | 🎨 تخصيص شخصية |
| `P` | 📸 Photo Mode |
| `F1` | كاميرا متابعة |
| `F2` | كاميرا Orbit |
| `F3` | كاميرا Top-down |
| `F4` | كاميرا FPS |
| `E` | نزول من العربية |

## 📱 على الموبايل
- **Joystick** اليمين تحت — حركة
- **زرار ⚡** — تشغيل/إيقاف الجري
- **زرار ✨** — Space (تفاعل)
- **زرار 🎮** — قائمة الـ actions الإضافية (Hi-5، Chat، Map، Customize، Photo، Camera)
- **شريط emotes** فوق

---

# ٧. الـ API Endpoints

> **Total:** 150+ endpoint
> **Auth:** JWT Bearer token في `Authorization` header

## 🔐 Auth
```
POST /api/auth/* (handled by Supabase SDK)
GET  /api/me                       # بروفايل المستخدم الحالي
GET  /api/me/stats                 # إحصائيات تفصيلية
PATCH /api/me/mode                 # تبديل وضع احترافي/لعب
GET  /api/me/permissions           # الصلاحيات
GET  /api/config                   # public config (anon key, VAPID)
```

## 🎯 Leads
```
GET    /api/leads                  # list (مع filters)
GET    /api/leads/:id              # detail
POST   /api/leads                  # create
PATCH  /api/leads/:id              # update
POST   /api/leads/:id/lock         # lock للموظف
POST   /api/leads/:id/unlock
PATCH  /api/leads/:id/status       # change status
POST   /api/leads/:id/notes        # add note
POST   /api/leads/:id/ai-analyze   # Gemini analysis
GET    /api/leads/:id/messages     # WhatsApp messages
GET    /api/leads/:id/history      # status history
DELETE /api/leads/:id              # soft delete
```

## 🏢 Listings & Owners
```
GET/POST/PATCH/DELETE  /api/listings/...
GET/POST/PATCH/DELETE  /api/owners/...
GET/POST              /api/projects/...     # off-plan
```

## 💰 Transactions
```
GET   /api/transactions
POST  /api/transactions             # create with full details
PATCH /api/transactions/:id         # update (property/party/broker)
POST  /api/transactions/:id/approve # manager approves
```

## 🎮 Actions (Gamification)
```
POST /api/actions/whatsapp          # log message + XP
POST /api/actions/call              # log call + XP
POST /api/actions/meeting           # log meeting + XP
POST /api/actions/close-deal        # close + big XP
GET  /api/actions/recent
```

## 👥 Admin
```
GET    /api/admin/employees
POST   /api/admin/employees                          # create + Supabase Auth user
PATCH  /api/admin/employees/:id
DELETE /api/admin/employees/:id                      # cascade delete
POST   /api/admin/employees/:id/lock                 # lock account
POST   /api/admin/employees/:id/unlock               # unlock
GET    /api/admin/employees/:id/profile              # full profile with stats
GET    /api/admin/online-users                       # who's online (last 5 min)
GET    /api/admin/dashboard/stats
GET    /api/admin/audit-log
```

## 🤖 AI Bots
```
GET   /api/admin/bot/conversations              # list all bot chats
GET   /api/admin/bot/conversations/:id/messages # messages in a chat
GET   /api/admin/job-applications               # HR bot applications
PATCH /api/admin/job-applications/:id/status    # change app status
```

## 🤖 AI Endpoints
```
GET  /api/ai/coach          # daily tip from Gemini
POST /api/ai/npc-chat       # chat with office NPC
```

## 📁 Documents (Archive)
```
GET    /api/documents              # list with filters
POST   /api/documents              # save metadata (after Storage upload)
DELETE /api/documents/:id          # soft delete
```

## 📱 Push Notifications
```
POST /api/push/subscribe           # save device subscription
POST /api/push/unsubscribe
```

## 🪝 Webhooks
```
POST /api/webhooks/whatsapp        # incoming WA messages
POST /webhook/lead/:project_id     # custom lead intake
POST /webhook/facebook             # FB Lead Ads
```

## 🏆 Gamification
```
GET  /api/leaderboard              # top players
GET  /api/badges/mine              # my badges
GET  /api/quests/me                # active quests
POST /api/quests/:id/complete
GET  /api/store/items              # store catalog
POST /api/store/buy/:item_id
GET  /api/employees/me/inventory   # purchases
POST /api/hot-lead/claim           # claim hot lead event
POST /api/stamina/regen            # in break room
```

## 📅 Attendance
```
GET  /api/attendance/status        # my current status
POST /api/attendance/checkin
POST /api/attendance/checkout
GET  /api/attendance/monthly       # monthly report
```

---

# ٨. اللغات والترجمة

## 🌐 المدعومة
- 🇸🇦 **العربية** (default)
- 🇬🇧 **English**

## 📊 الإحصائيات
- **١٢٤ مفتاح ترجمة** جاهز في `static/i18n.js`
- **١,٢٢٩ نص عربي** في كل الصفحات
- **١١٥ نص إنجليزي**
- **~٢٠٠ نص رئيسي** اتعمل لهم data-i18n attributes (NAV + main labels)

## 🔧 طريقة الإضافة
لإضافة كلمة جديدة للترجمة:

1. افتح `static/i18n.js`
2. أضف الـ key في `ar` و `en` blocks:
```js
ar: { ..., my_new_key: 'النص بالعربي' },
en: { ..., my_new_key: 'Text in English' },
```
3. في الـ HTML، أضف الـ attribute:
```html
<span data-i18n="my_new_key">النص بالعربي</span>
```

---

# ٩. ما هو الناقص

> **بصراحة كاملة.** القايمة دي اتراجعت بند بند مقابل الكود الفعلي (يوليو ٢٠٢٦).
> معظم اللي كان مكتوب هنا قبل كده **اتعمل خلاص** — مسيبهوش عشان يبان الفرق.

## ✅ اتقفل خلاص (كان مكتوب ناقص وبقى موجود)

| البند | اتعمل فين |
|------|-----------|
| CI/CD pipeline | `.github/workflows/` — `ci.yml`، `deploy.yml`، `build-apps.yml`، `desktop.yml` |
| OpenAPI / Swagger | `/api/docs` + `/api/openapi.json` |
| API Versioning | `/api/v1/...` (القديم شغّال بـ header `Deprecation`) |
| Logging + error tracking | `logging.getLogger('alsaeb')` + Sentry (بيتفعّل مع `SENTRY_DSN`) |
| Backup strategy | `scripts/backup_local.py` (ملفات + `pg_dump`) و`backup_storage.py` |
| البوت: كشف اللغة | `bot_agents.py:_detect_lang` |
| البوت: قراءة CV بالصورة | Gemini Vision في `ai_client.py` |
| البوت: الرسائل الصوتية | `ai_client.py:transcribe_audio` + `bot_agents.py:_transcribe_media` |
| البوت: إرسال ملفات | `whatsapp_client.py:send_document` / `download_media` |
| Email integration | `email_client.py` |
| Calendar sync | `calendar_client.py` |
| SMS notifications | `sms_client.py` (Twilio) |
| Invoicing | endpoints الفواتير في `app.py` |
| APNs + FCM | `fcm.py` · `firebase_client.py` · جدول `device_tokens` |
| Voice chat (WebRTC) | `static/game/engine/multiplayer.js` — `RTCPeerConnection` + spatial audio |
| مكاتب حسب حجم الفريق | `static/game/world/office.js` — مكاتب ديناميكية من الـ leaderboard |
| شجرة Skills | جداول + `unlock_skill` RPC + `/skills` |
| Seasons | `seasons` / `season_participants` + `get_active_season` |
| Trading items | `trade_offers` + RPCs ذرّية |
| Lead scoring بالـ ML | `ml_scoring.py` + `/api/admin/ml/train` |
| الترجمة عربي/إنجليزي | مكتملة — `i18n_extra.js` بيستبدل نصوص الواجهة كلها، مش بس `data-i18n` |
| هيكلة Pixxi للواجهة | متنفّذة — `static/css/tokens.css` (design tokens)، سايدبار وتوب بار بتقسيمة Pixxi، كروت KPI، بروفايل الليد ٣ أعمدة، Kanban لليدز والملاك، `components.css` |

## 🟠 الناقص الحقيقي المتبقّي

### 1. الـ Onboarding — مفيش خالص
- ❌ مفيش tutorial للموظف الجديد
- ❌ مفيش tour للأدمن
- ❌ مفيش tooltips على الأزرار المعقدة

**التحقق:** صفر نتيجة لـ `onboard|tour|tutorial` في `templates/admin.html`.

### 2. الـ Accessibility — ضعيفة جداً
- ❌ **٥ سمات `aria-` بس** في ١٣,٧٥٤ سطر
- ❌ مفيش keyboard navigation كامل
- ❌ مفيش high-contrast mode

### 3. تطبيقات الموبايل — مبنية بس مش منشورة
- ✅ `apps/mobile/` (Expo) و`apps/desktop/` (Electron) موجودين وبيتبنوا في GitHub Actions
- ❌ **النشر الفعلي** على جوجل بلاي / آب ستور لسه ماتمّش — محتاج حسابات المطوّر

### 4. الأداء
- ✅ Caching متعمل (token + rate limit + responses)
- ⚠️ العالم 3D تقيل على موبايلات قديمة (٣ سنين+)
- ⚠️ الـ initial load كبير (Tailwind CDN + Three.js CDN)

## 🟢 إضافات مفيدة (Nice-to-Have)

- **AI Voice assistant** (بدل الشات)
- **Heat map** للمناطق الأكثر مبيعاً
- **Predictive AI** للصفقات اللي هتنجح
- **Dashboard widgets** قابلة للتخصيص
- **White-label** لشركات تانية
- **Multi-tenant** لو هيتباع كـ SaaS

---

# ١٠. خريطة التطوير المستقبلية

## 🔥 الأولوية ١ — تجربة المستخدم الجديد
- [ ] **Onboarding tour** للموظف الجديد وللأدمن
- [ ] **Tooltips** على الأزرار المعقدة

## ♿ الأولوية ٢ — Accessibility
- [ ] `aria-label` على كل الأزرار الأيقونية والحقول
- [ ] Keyboard navigation كامل + focus visible
- [ ] High-contrast mode

## 📱 الأولوية ٣ — نشر التطبيقات
- [ ] `eas build` + `eas submit` لأندرويد وآيفون
- [ ] أصول المتجر (أيقونة، لقطات، وصف) — في `store/`
- [ ] حساب Apple Developer ($99/سنة)

## ⚡ الأولوية ٤ — الأداء
- [ ] استبدال Tailwind CDN ببناء مسبق
- [ ] Lazy-load لأصول الـ 3D حسب قوة الجهاز

---

# 📞 معلومات مهمة

## 🌐 الـ URLs
- **Production:** [al-saeb-crm.online](https://al-saeb-crm.online)
- **Server:** `169.58.27.253` (`root@vmi3444248`) — المشروع في `/root/gamified-crm`
- **GitHub:** [github.com/heshamhussin961-design/gamified-crm](https://github.com/heshamhussin961-design/gamified-crm)

## 🔑 الـ Credentials المطلوبة في `.env`
```bash
# قاعدة البيانات المحلية (الوضع الحالي) — سيبهم فاضيين للرجوع لـ Supabase
LOCAL_POSTGREST_URL=http://postgrest:3000
LOCAL_PG_DSN=postgresql://alsaeb:...@postgres:5432/alsaeb

# Supabase — للمصادقة بس
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_SERVICE_KEY=...
SUPABASE_ANON_KEY=...

# رفع الملفات محلياً
FILE_STORAGE_PATH=/app/uploads
FILE_STORAGE_URL=https://al-saeb-crm.online/files

# الذكاء (واحد على الأقل)
GEMINI_API_KEY=... / ANTHROPIC_API_KEY=... / OPENAI_API_KEY=...

# واتساب الرسمي
WHATSAPP_TOKEN=...
WHATSAPP_PHONE_ID=...
WHATSAPP_VERIFY_TOKEN=...
WHATSAPP_APP_SECRET=...

# بوابة واتساب QR (اختياري)
WA_GATEWAY_URL=http://wa-gateway:8088
WA_GATEWAY_SECRET=...

# إشعارات
VAPID_PUBLIC_KEY=... / VAPID_PRIVATE_KEY=...
VAPID_EMAIL=mailto:admin@al-saeb-crm.online

# مهام مجدولة + مراقبة
CRON_SECRET=...
SENTRY_DSN=...
```
> القايمة الكاملة في `env.example`.

## 📂 Files المهمة للمراجعة
- `MAP.md` — **ابدأ من هنا:** عايز تغيّر إيه → روح فين
- `CLAUDE.md` — المعمارية وقواعد الشغل
- `docs/MOBILE_APP_GUIDE.md` — دليل بناء تطبيق الموبايل
- `docs/USER_GUIDE.md` — دليل المستخدم بالعربي
- `docs/HANDOVER.md` — خطوات النشر
- `README.md` — overview على GitHub

## 🛠️ Commands المهمة
```bash
# Install
pip install -r requirements.txt

# Run dev
python app.py

# Tests
pytest

# Lint
ruff check .

# Docker
docker compose up --build

# Bulk operations
python import_leads.py --file leads.xlsx
python distribute_leads.py
```

---

# 🎯 ملخص نهائي

## ✅ السيستم الحالي

**القوة:**
- ✨ Production-ready ومنشور على HTTPS بـ Docker
- 💪 ٢٢١ endpoint موثّقين بـ Swagger على `/api/docs`
- 🗄️ Dual-DB — PostgreSQL محلي للداتا، Supabase للمصادقة بس
- 🎮 جيمفيكشن كاملة (XP/Coins/Badges/Quests/Leaderboard/Skills/Seasons/Trading)
- 🤖 ٣ بوتات WhatsApp مع AI + تحويل للمناديب وتذكير
- 📲 واتساب متعدد الحسابات بـ QR (بوابة Baileys)
- 🌐 عربي/إنجليزي كاملة + Dark/Light
- 🏢 ٤ واجهات: اللوحة الموحّدة، العالم 3D، الخريطة، شجرة المهارات
- 📱 تطبيقات Expo (موبايل) و Electron (ويندوز) بتتبني آلياً
- 🧪 ٤٠+ ملف اختبار + CI + Sentry + نسخ احتياطي
- 💵 تكلفة شهرية: **~$5-10**

**النواقص الأهم:**
- 🚪 Onboarding / tutorial للمستخدم الجديد — مفيش خالص
- ♿ Accessibility — ٥ سمات `aria-` بس في ١٣,٧٥٤ سطر
- 🏪 نشر التطبيقات على المتاجر (مبنية، بس مش منشورة)

## 🚀 جاهز للتسليم؟

**نعم** — السيستم شغّال في الإنتاج. الباقي تحسينات تجربة مستخدم مش blockers.

---

*آخر تحديث: ٣١ يوليو ٢٠٢٦ — مراجعة كاملة مقابل الكود*
*صاحب المشروع: Hesham Hussin*
*Made with ❤️ by Claude Code*
