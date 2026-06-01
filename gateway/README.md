# 📲 AlSaeb WhatsApp Gateway (Baileys)

سيرفر Node منفصل بيمسك جلسة WhatsApp-Web لكل حساب مربوط، وبيبرّدج الرسائل للـ Flask CRM.

> ⚠️ **غير رسمي** — بيستخدم بروتوكول واتساب ويب (Baileys). استخدم رقم مخصّص؛ في خطر حظر الرقم مع الأتمتة الكثيفة.

---

## التشغيل محلياً

```bash
cd gateway
cp .env.example .env        # واملأ WA_GATEWAY_SECRET (لازم يطابق اللي في Flask .env)
npm install
npm start                   # يشتغل على :8088
```

## التشغيل بـ Docker

```bash
docker build -t alsaeb-wa-gateway ./gateway
docker run -d --name wa-gateway \
  -p 8088:8088 \
  -e FLASK_URL=http://host.docker.internal:5000 \
  -e WA_GATEWAY_SECRET=نفس-السر \
  -v $(pwd)/wa-sessions:/app/sessions \
  alsaeb-wa-gateway
```

> الـ volume على `/app/sessions` مهم — من غيره الربط بيضيع مع كل restart.

---

## كيف يشتغل

1. الـ CRM ينده `POST /accounts/:id/start` → الـ gateway يبدأ جلسة ويطلّع QR.
2. الأدمن يجيب الـ QR من `GET /accounts/:id/qr` ويمسحه من واتساب الموبايل (الأجهزة المرتبطة).
3. أول ما يتربط: يبعت `status=connected` + الرقم للـ Flask، ويسحب كل الشاتات → `/api/wa/gateway/history` للتحليل.
4. أي رسالة واردة → `/api/wa/gateway/inbound` (الـ Flask يوجّهها للبوت ويرد).
5. الإرسال: `POST /accounts/:id/send {to, text | media}`.

## الـ API

| Method | Path | الوظيفة |
|--------|------|---------|
| GET | `/health` | فحص (عام، بدون secret) |
| POST | `/accounts/:id/start` | بدء جلسة |
| GET | `/accounts/:id/qr` | الـ QR + الحالة |
| GET | `/accounts/:id/status` | الحالة |
| POST | `/accounts/:id/send` | إرسال `{to, text \| media}` |
| POST | `/accounts/:id/logout` | فصل |

كل المسارات (ما عدا `/health`) محميّة بهيدر `X-Gateway-Secret`.

---

## متغيرات البيئة

| المتغير | الوصف |
|--------|-------|
| `PORT` | منفذ السيرفر (افتراضي 8088) |
| `FLASK_URL` | عنوان الـ CRM |
| `WA_GATEWAY_SECRET` | سر مشترك مع Flask |
| `WA_SESSIONS_DIR` | مجلد جلسات الحسابات |
| `LOG_LEVEL` | مستوى الـ logs |

## تنبيهات للإنتاج
- خلي رقم مخصّص (مش شخصي)، وابدأ بإرسال خفيف (warm-up).
- متعملش إرسال جماعي — أكبر سبب للحظر.
- خلي الـ `sessions/` على volume دائم + backup.
