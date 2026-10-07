# برق — نظام تجهيز الشركات (SaaS Provisioning)

يعمل لكل شركة **نسخة معزولة بالكامل** من برق (قاعدة بيانات + PostgREST + تطبيق +
واتساب + autoheal) في شبكة وفوليوم وسيكرتس خاصين بيها — على سيرفر «عامل» (worker).
شركة واحدة = أمر واحد = ~دقيقة.

## المعمارية
- **عامل (worker):** سيرفر بيستضيف نسخ الشركات. أول عامل: `169.58.206.199`.
  كل نسخة مشروع docker-compose مستقل (`COMPOSE_PROJECT_NAME=<slug>`) ببورت تطبيق فريد
  على `127.0.0.1` وnginx بيوجّه `<slug>.barq360.ae` ليه.
- **صورة مشتركة:** `barq-crm:latest` + `barq-wa:latest` مبنيين مرة واحدة على العامل.
- **عزل حقيقي:** كل شركة قاعدتها وشبكتها وملفاتها منفصلة فيزيائيًا. مفيش shared DB.
- **brain (اختياري):** `fleet.sh` بيشغّل التجهيز على أي عامل عن بُعد عبر SSH.

## متطلّب لمرة واحدة
سجل DNS **wildcard**:  `*.barq360.ae  A  <IP العامل>`
بعد كده أي `<slug>.barq360.ae` بيشتغل فورًا، وTLS بيتفعّل تلقائي في `provision.sh`.

## على العامل (`/srv/_provision/`)
| ملف | وظيفة |
|---|---|
| `provision.sh <slug> "الاسم" [--seed] [--no-tls]` | شركة جديدة كاملة (+ صف الشركة + حساب مالك جاهز للدخول، بيطبع بياناته) |
| `bootstrap_owner.py <email> <pass> "الاسم"` | إنشاء حساب مالك (بيشتغل جوه الكونتينر؛ provision بينده عليه) |
| `deprovision.sh <slug> [--no-backup]` | مسح شركة (بباكب أوتوماتيك) |
| `list.sh` | عرض شركات العامل + حالتها الحية |
| `worker-watchdog.sh` | مراقبة كل نسخ العامل (كرون كل ٥ د) → إنذار ديسكورد |
| `golden-schema.sql` | السكيما الكاملة (٩٨ جدول، من الإنتاج) |
| `compose.tmpl.yml` · `nginx.tmpl.conf` · `shared.env` | قوالب |
| `instances.tsv` | سجل الشركات (slug · اسم · دومين · بورت · تاريخ) |

## أمثلة
```bash
# على العامل:
cd /srv/_provision && ./provision.sh yasmin "الياسمين للعقارات"
./list.sh
./deprovision.sh yasmin

# من الـbrain (fleet):
fleet.sh new worker1 acme "Acme Properties"
fleet.sh list
```

## تجهيز عامل جديد
1. ركّب: docker, docker compose, nginx, certbot, rsync.
2. انسخ `/srv/_template` (كود القالب) + ابنِ `barq-crm:latest` و`barq-wa:latest`.
3. انسخ `/srv/_provision/` (السكريبتات + golden-schema + القوالب + shared.env).
4. حط webhook ديسكورد في `/opt/barq-watchdog/webhook.txt` + كرون `worker-watchdog.sh`.
5. ضيف العامل في `/opt/barq-fleet/workers.tsv` على الـbrain.

## دروس اتعلمناها (مهمة)
- مجلد `uploads` لازم يكون مملوك `1000:1000` (المستخدم `app` جوه الكونتينر) — السكريبت بيعملها.
- `schema_local.sql` **ناقصة جداول** اتضافت بالإيد على الإنتاج — عشان كده بنستخدم
  `golden-schema.sql` (نسخة كاملة من الإنتاج) مش هي.
- PostgREST بيكاش السكيما وقت الإقلاع — لازم يتعمله restart بعد تحميل السكيما.
