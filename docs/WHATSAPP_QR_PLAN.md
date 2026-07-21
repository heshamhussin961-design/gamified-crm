# 📱 خطة ربط واتساب بـ QR (متعدد الحسابات) — AlSaeb CRM

> الطريقة: **QR غير رسمي عبر Baileys** (زي واتساب ويب)
> الهدف: ربط أكتر من حساب واتساب، فصلهم في الـ CRM، عرض كل المحادثات، وتحليل كل الشاتات والأرقام أول ما الحساب يتربط.

---

## ⚠️ تحذير لازم تعرفه قبل ما نبدأ

ربط الواتساب بـ QR طريقة **غير رسمية** وبتخالف شروط WhatsApp. المخاطر:

- **خطر حظر الرقم** — خصوصاً مع رسائل آلية كتير أو إرسال جماعي. استخدم رقم مخصّص (مش رقمك الشخصي).
- مكتبة Baileys بتعتمد على بروتوكول واتساب ويب — ممكن يتغير أي وقت ويكسر الربط.
- لازم **سيرفر Node منفصل دايماً شغّال** (الـ gateway) — لو وقف، الربط بيقع.

**مخفّفات الخطر** هنطبّقها: warm-up تدريجي، حدود إرسال (rate limits)، تأخير بشري بين الرسائل، وتعطيل الإرسال الجماعي.

---

## 🏗️ المعمارية العامة

```
   هاتف واتساب  ◄──QR / WhatsApp Web──►  Node Gateway (Baileys)
   (حساب 1، 2)                            - socket لكل حساب
                                          - أحداث QR / connection
                                          - استقبال/إرسال الرسائل
                                          - سحب تاريخ المحادثات
                                                  │  HTTP داخلي موقّع (secret)
                                                  ▼
                                          Flask CRM (app.py)
                                          - /api/wa/* endpoints
                                          - توجيه للبوتات (bot_agents)
                                                  │
                                                  ▼
                                          Supabase (Postgres)
                                          - wa_accounts / wa_chats / wa_messages
```

**ليه gateway منفصل؟** لأن Baileys مكتبة Node (مش Python)، وبتحتاج تحافظ على اتصال socket حيّ لكل حساب طول الوقت — ده مينفعش جوه Flask request/response.

---

## 🗄️ قاعدة البيانات (جداول جديدة)

### `wa_accounts` — حسابات الواتساب المربوطة
| العمود | النوع | الوصف |
|--------|------|-------|
| id | UUID PK | |
| label | TEXT | اسم الحساب في الـ CRM (مثلاً «مبيعات دبي») |
| phone | TEXT | رقم الحساب (يتعبّى بعد الربط) |
| status | TEXT | `qr` / `connecting` / `connected` / `disconnected` |
| team_id | UUID FK | الفريق اللي الحساب بتاعه (الفصل في الـ CRM) |
| session | JSONB | بيانات الجلسة (مشفّرة) — عشان الربط يفضل بعد restart |
| last_seen | TIMESTAMPTZ | |
| created_by | UUID FK | الأدمن اللي ربطه |

### `wa_chats` — المحادثات
| العمود | النوع | الوصف |
|--------|------|-------|
| id | UUID PK | |
| account_id | UUID FK → wa_accounts | الحساب التابع له |
| chat_jid | TEXT | معرّف المحادثة في واتساب |
| name | TEXT | اسم جهة الاتصال |
| phone | TEXT | الرقم |
| is_group | BOOL | |
| lead_id | UUID FK → leads | ربط بليد في الـ CRM (اختياري) |
| ai_summary | TEXT | ملخص الذكاء للمحادثة |
| ai_score | INT | تقييم الـ lead (0-100) |
| last_message_at | TIMESTAMPTZ | |
| UNIQUE(account_id, chat_jid) | | |

### `wa_messages` — الرسائل
| العمود | النوع | الوصف |
|--------|------|-------|
| id | UUID PK | |
| account_id | UUID FK | |
| chat_id | UUID FK → wa_chats | |
| direction | TEXT | `inbound` / `outbound` |
| body | TEXT | نص الرسالة |
| type | TEXT | text / image / document / audio |
| media_url | TEXT | |
| wa_msg_id | TEXT | معرّف الرسالة في واتساب |
| ts | TIMESTAMPTZ | |

> جدول منفصل عن `whatsapp_messages` الحالي (بتاع الـ API الرسمي) عشان منخلطش الطريقتين.

---

## 🔌 الـ Node Gateway (مجلد `gateway/`)

- `package.json`: `@whiskeysockets/baileys`, `express`, `pino`, `qrcode`, `axios`
- `server.js`: Express + إدارة map من `account_id → socket`
- **حفظ الجلسة**: `useMultiFileAuthState` لكل حساب (مجلد) أو في Supabase (للـ multi-instance).
- **المصادقة** بين الـ gateway والـ Flask: هيدر `X-Gateway-Secret`.

### Endpoints على الـ gateway (بينده عليها الـ Flask)
| Method | Path | الوظيفة |
|--------|------|---------|
| POST | `/accounts/:id/start` | يبدأ جلسة جديدة → يطلّع QR |
| GET | `/accounts/:id/qr` | يرجّع الـ QR الحالي (data URL) + الحالة |
| POST | `/accounts/:id/send` | يبعت رسالة `{to, text \| media}` |
| POST | `/accounts/:id/logout` | يفصل الحساب |
| GET | `/accounts/:id/status` | حالة الاتصال |

### أحداث الـ gateway (بيبعتها للـ Flask)
- `connection.update` (qr / open / close) → `POST /api/wa/gateway/status`
- `messages.upsert` (رسالة واردة) → `POST /api/wa/gateway/inbound`
- أول `open` للحساب → يسحب قائمة الشاتات + آخر الرسائل → `POST /api/wa/gateway/history` (للتحليل)

---

## 🐍 Flask Endpoints (في `app.py`)

### للأدمن (واجهة الـ CRM)
| Method | Path | الوظيفة |
|--------|------|---------|
| POST | `/api/wa/accounts` | إنشاء حساب جديد (label, team) ويبدأ الربط |
| GET | `/api/wa/accounts` | كل الحسابات + حالتها (مفصولة بالفريق) |
| GET | `/api/wa/accounts/<id>/qr` | يجيب الـ QR للمسح |
| POST | `/api/wa/accounts/<id>/logout` | فصل |
| DELETE | `/api/wa/accounts/<id>` | حذف |
| GET | `/api/wa/accounts/<id>/chats` | محادثات حساب معيّن |
| GET | `/api/wa/chats/<id>/messages` | رسائل محادثة |
| GET | `/api/wa/conversations` | **كل المحادثات عبر كل الحسابات** |
| POST | `/api/wa/send` | إرسال يدوي من موظف |

### داخلية (الـ gateway بينده عليها — محميّة بـ secret)
| Method | Path | الوظيفة |
|--------|------|---------|
| POST | `/api/wa/gateway/status` | تحديث حالة الحساب + حفظ الـ QR |
| POST | `/api/wa/gateway/inbound` | رسالة واردة → تخزين + توجيه للبوت + رد |
| POST | `/api/wa/gateway/history` | سحب الشاتات والأرقام → تخزين + جدولة تحليل |

---

## 🔍 «تحليل كل الشاتات والأرقام أول ما الحساب يتربط»

1. أول ما الحساب يتربط، الـ gateway يسحب قائمة الشاتات + آخر ~20 رسالة لكل شات.
2. يبعتهم لـ `/api/wa/gateway/history`.
3. الـ Flask:
   - يخزّن كل شات في `wa_chats` وكل رقم كـ **lead** (مع dedupe بالرقم).
   - لكل شات: يشغّل `ai_client.analyze_chat()` (دالة جديدة) → يطلّع `ai_summary` + `ai_score` + الحالة المقترحة.
   - التحليل **في خلفية (background thread / batches)** عشان ميعطّلش.
4. النتيجة بتظهر في الـ CRM: كل رقم بقى lead، وكل محادثة عندها ملخص وتقييم ذكي.

---

## 🤖 ربط البوتات

- الرسائل الواردة من الـ gateway بتعدي على نفس `handle_incoming_message` (مع `account_id` في السياق).
- الرد بيتبعت **عبر الـ gateway** (مش الـ API الرسمي) — هنعمل **provider switch**: كل حساب ليه نوع (`baileys` / `cloud_api`) والإرسال بيروح للمكان الصح.
- كل حساب ممكن يكون ليه بوت مختلف أو نفس البوتات.

---

## 🖥️ واجهة الأدمن (قسم جديد «واتساب»)

- **شبكة الحسابات**: كل حساب كارت فيه الاسم، الرقم، حالة (badge)، وزر ربط. لما يكون `connecting` يظهر **الـ QR للمسح**.
- **اضغط على حساب** → قائمة محادثاته (مع ملخص وتقييم الذكاء لكل واحدة).
- **تبويب «كل المحادثات»** → قائمة موحّدة عبر كل الحسابات.
- **الفصل في الـ CRM**: كل حساب مربوط بفريق؛ الموظف يشوف محادثات حساب فريقه بس.

---

## 🚀 النشر (Deployment)

- `docker-compose.yml`: نضيف خدمة `wa-gateway` (Node) جنب الـ Flask.
- الـ gateway محتاج **volume دائم** لجلسات الحسابات (أو Supabase Storage).
- متغيرات جديدة:
  - على Flask: `WA_GATEWAY_URL`, `WA_GATEWAY_SECRET`
  - على الـ gateway: `FLASK_URL`, `WA_GATEWAY_SECRET`

---

## 📅 مراحل البناء (بالترتيب)

| المرحلة | المحتوى | يتجرّب هنا؟ |
|---------|---------|------------|
| **1. الباك-إند** | جداول `wa_accounts/wa_chats/wa_messages` + endpoints الـ Flask + اختبارات (mocked) | ✅ pytest |
| **2. الـ Gateway** | خدمة Node بـ Baileys: QR، تعدد حسابات، إرسال/استقبال، سحب التاريخ | ❌ محتاج أرقام حقيقية |
| **3. واجهة الأدمن** | قسم واتساب: حسابات + QR + محادثات كل حساب + كل المحادثات | جزئياً (HTML) |
| **4. التحليل** | `analyze_chat()` + وظيفة خلفية تحلّل كل الشاتات عند الربط | ✅ pytest (mocked) |
| **5. ربط البوتات** | provider switch + سياق الحساب في البوت | ✅ pytest |
| **6. النشر** | خدمة gateway في docker-compose + توثيق + checklist تجربة حيّة | — |

---

## ✅ اللي أقدر أعمله هنا vs اللي محتاج تجربة حيّة

**أقدر أبنيه وأختبره (mocked):** كل الباك-إند (جداول، endpoints، تحليل، اختبارات)، كود الـ gateway كامل، واجهة الأدمن، إعداد docker.

**محتاج تجربة حيّة على جهازك (مش هنا):** مسح الـ QR فعلياً بأرقام واتساب حقيقية، والتأكد إن الربط والرسائل شغّالة end-to-end.

---

## 🟢 الخطوة الجاية

لو الخطة دي تمام، أبدأ بـ **المرحلة 1 (الباك-إند + الاختبارات)** لأنها الأساس وأقدر أختبرها بالكامل — وبعدها الـ gateway فالواجهة.

> **تنبيه أخير:** خلّي توقعاتك إن الميزة دي مش هتبقى «جاهزة للتسليم مجرّبة» في الأسبوع ده زي باقي المشروع، لأنها محتاجة تجربة حيّة بأرقام واتساب + سيرفر Node شغّال. الباقي من المشروع جاهز للتسليم.
