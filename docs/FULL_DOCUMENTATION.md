# AlSaeb CRM — Full Documentation

> ملف مدمج بيجمع كل توثيق المشروع في مرجع واحد.
> **متولّد آلياً** بـ `scripts/build_full_docs.py` في 2026-09-09.
> متعدّلوش بالإيد — عدّل الملف المصدر وشغّل السكريبت تاني.

---

## Table of Contents

1. [README](#readme)
2. [خريطة المشروع (MAP)](#خريطة-المشروع-map)
3. [دليل التسليم (Handover)](#دليل-التسليم-handover)
4. [System Documentation](#system-documentation)
5. [User Guide](#user-guide)
6. [Mobile App Guide](#mobile-app-guide)
7. [AlSaeb Pixxi Clone Guide](#alsaeb-pixxi-clone-guide)
8. [Pixxi Structure Guide](#pixxi-structure-guide)
9. [Changelog V3](#changelog-v3)
10. [WhatsApp QR Plan](#whatsapp-qr-plan)
11. [What's New](#whats-new)
12. [Bot Changes](#bot-changes)
13. [الشغل اللي لسه فاضل](#الشغل-اللي-لسه-فاضل)
14. [سجل التغييرات — سبتمبر ٢٠٢٦](#سجل-التغييرات--سبتمبر-٢٠٢٦)
15. [تشديد الأمان — ٧ سبتمبر](#تشديد-الأمان--٧-سبتمبر)
16. [مراجعة الوكيل — ١١ أغسطس](#مراجعة-الوكيل--١١-أغسطس)
17. [مراجعة الأداء — ١٠ أغسطس](#مراجعة-الأداء--١٠-أغسطس)
18. [سياسة الأمان](#سياسة-الأمان)
19. [الشغل من أي مكان](#الشغل-من-أي-مكان)
20. [Gateway README](#gateway-readme)
21. [Mobile README](#mobile-readme)
22. [Desktop README](#desktop-readme)

---

# README

> *المصدر: `README.md`*

<p align="center">
  <img src="https://img.shields.io/badge/Flask-Backend-blue?style=for-the-badge&logo=flask" />
  <img src="https://img.shields.io/badge/PostgreSQL-Database-336791?style=for-the-badge&logo=postgresql" />
  <img src="https://img.shields.io/badge/WhatsApp-API-25D366?style=for-the-badge&logo=whatsapp" />
  <img src="https://img.shields.io/badge/AI-Gemini%20%7C%20Claude%20%7C%20OpenAI-FF6600?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Three.js-3D%20Engine-000000?style=for-the-badge&logo=threedotjs" />
</p>

## AlSaeb CRM - Lead Hunter

> A gamified CRM system that transforms daily sales operations into an RPG experience with XP, levels, coins, quests, leaderboards, and competitions.

**Live:** [https://al-saeb-crm.online](https://al-saeb-crm.online)

---

### Overview

AlSaeb CRM (a.k.a. "Lead Hunter") is a full-featured Customer Relationship Management system designed for real estate sales teams. It combines professional CRM functionality with RPG-style gamification to boost team productivity and engagement.

#### Key Features

**CRM Core:**
- Lead management with full lifecycle tracking (New > Contacted > Interested > Meeting > Negotiation > Won/Lost)
- WhatsApp Business API integration (send/receive messages directly from CRM)
- AI-powered lead analysis and suggestions (Gemini / Claude / OpenAI, with heuristic fallback)
- **AI WhatsApp bots** — Khaled (router), Yusuf (sales), Sara (HR): auto language detect, CV-image reading (Gemini Vision), brochure sending, human handoff
- **WhatsApp-QR multi-account** — link several WhatsApp numbers by QR (Baileys gateway), separated per team, with auto chat+number analysis on link
- **OpenAPI / Swagger** docs at `/api/docs` (auto-generated)
- Excel import/export with duplicate detection
- Automated lead distribution (Round Robin)
- Real-time notifications (sound, vibration, browser push)
- Campaign & ads management with webhooks
- Attendance tracking with GPS geofencing
- PDF reports generation

**Gamification Engine:**
- XP & Coins system for every sales action
- Level progression with titles
- Daily quests with rewards
- Leaderboards (weekly/monthly)
- Achievement badges
- Store to spend coins
- Competitions between agents
- Squads/Alliances
- Power Hours (XP multipliers)
- Hot Lead events (race to claim)
- High Fives (social interactions)
- Daily Highlights cinematic
- Stamina system with break room recovery
- **Skills tree** — unlockable perks that boost XP (closer / hunter / social branches)
- **Seasons** — limited-time events with their own leaderboard (XP auto-feeds the active season)
- **Item trading** — agents trade owned store items for coins (atomic, race-safe)

**Browser-Based UIs:**
- **Unified Panel** (`/admin`) - Single SPA for admins, managers, and sales agents (role-gated). KPIs, analytics, leads, team management, WhatsApp chat.
- **3D Open World** (`/world`, `/game`, `/game3d`) - Three.js Dubai-themed city with a walkable HQ interior, drivable cars, multiplayer, and CRM feature zones
- **NEON CITY Map** (`/map`) - Cyberpunk city journey map with 10 districts, landmarks, fog of war
- **Skills Tree** (`/skills`) - Standalone progression page

> `/agent` used to serve a separate agent PWA. The interfaces were merged into `/admin`; the route now 302-redirects there.

**Real Estate Module:**
- Property listings management
- Owner database with Excel import
- Transactions & commission tracking
- Off-plan project management
- Viewing requests & approvals

---

### Tech Stack

| Component | Technology |
|-----------|-----------|
| Backend | Flask (Python) - Single file architecture (~8,900 lines, 221 routes) |
| Database | **Dual-DB:** local PostgreSQL via PostgREST for all CRM data + Supabase for auth only |
| Auth | Supabase JWT + RBAC decorators (`owner` > `admin` > `manager` > `agent`) |
| Storage | Local filesystem (`storage_local.py`), Nginx-served in production |
| WhatsApp | Meta Business API + Webhooks, plus a Baileys QR gateway (Node) for multi-account |
| AI | Gemini → Anthropic Claude → OpenAI (priority chain, heuristic fallback) |
| Frontend | Vanilla JS + Tailwind CDN + Supabase JS SDK (auth only) |
| 3D Engine | Three.js r160 (ES modules, no build step) |
| Hosting | Ubuntu 22.04 + Docker + Gunicorn + Nginx + SSL |
| Payments | Stripe (optional) |

> **Fallback mode:** if `LOCAL_POSTGREST_URL` is unset, everything routes through Supabase (original single-DB behaviour), so the system stays deployable without a VPS.

---

### Security (9/10)

| Protection | Status |
|-----------|--------|
| HTTPS/SSL (Let's Encrypt) | Enforced |
| JWT Authentication | All endpoints |
| RBAC (Admin/Manager/Agent) | Enforced |
| SQL Injection | Protected (PostgREST / Supabase SDK - no raw SQL string building) |
| XSS | Protected (escaping + headers) |
| CSRF | Protected (JWT + custom headers) |
| CORS | Whitelisted origins only |
| Rate Limiting | Fail-closed |
| Security Headers | HSTS, X-Frame-Options, X-Content-Type-Options |
| Webhook Verification | HMAC-SHA256 |
| File Upload | 10MB limit + extension validation |
| Token Refresh | Auto-refresh via Supabase SDK |
| Audit Logging | All admin actions logged |

---

### Quick Start

#### Prerequisites
- Python 3.10+
- Supabase project for auth (free tier works)
- PostgreSQL + PostgREST for CRM data (or leave `LOCAL_POSTGREST_URL` empty to run Supabase-only)
- `.env` file (see `env.example`)

#### Installation

```bash
# Clone
git clone https://github.com/heshamhussin961-design/gamified-crm.git
cd gamified-crm

# Install dependencies
pip install -r requirements.txt

# Setup database
# VPS mode:      run schema_local.sql on your PostgreSQL instance
# Supabase mode: run schema_complete.sql in the Supabase SQL Editor
# Optionally run seed_demo.sql for demo data

# Configure environment
cp env.example .env
# Edit .env with your Supabase keys

# Run
python app.py
```

#### Docker

```bash
docker compose up --build
```

#### Production Deployment

```bash
# Gunicorn (4 workers, 8 threads)
gunicorn app:app -w 4 --threads 8 -b 0.0.0.0:5003

# With Nginx reverse proxy + Certbot SSL
```

---

### Commands

```bash
# Development server
python app.py

# Tests (uses FakeSupabase - no network)
pytest
pytest tests/test_phase9.py
pytest -k "permissions"

# Lint
ruff check .
ruff check --fix .

# Import leads from Excel
python import_leads.py --file leads.xlsx

# Distribute leads to agents
python distribute_leads.py
```

---

### Project Structure

```
gamified-crm/
  app.py                  # Flask backend (~8,900 lines, 221 routes)
  db_client.py            # Dual-DB layer (local PostgREST + Supabase fallback)
  storage_local.py        # Local file uploads (replaces Supabase Storage)
  ai_client.py            # AI analysis (Gemini/Claude/OpenAI/fallback)
  bot_agents.py           # 3 WhatsApp bots (Khaled / Yusuf / Sara)
  escalation.py           # Lead handoff to agents + reminders
  outreach.py             # Number harvesting + bulk outreach engine
  whatsapp_client.py      # WhatsApp Business API wrapper
  wa_gateway.py           # Client for the Baileys QR gateway
  ml_scoring.py           # Lead-scoring model
  schema_local.sql        # VPS PostgreSQL schema (no RLS)  <- edit this one
  schema_complete.sql     # Supabase schema (with RLS)
  schema_DROP_ALL.sql     # Database reset script
  seed_demo.sql           # Demo data (5 employees, 50 leads)
  templates/
    admin.html            # Unified SPA (admin + manager + agent)
    world.html            # 3D open world (Three.js)
    map.html              # NEON CITY Journey Map
    skills.html           # Skills tree
    privacy.html          # Privacy policy (required for Google Play)
  static/
    game/                 # Three.js engine (engine/ world/ player/)
    game3d/assets/        # GLB models
    i18n.js               # Translation dictionary + applyI18n()
    i18n_extra.js         # Arabic->English text map (auto-merged)
    manifest.json, sw.js  # PWA
  gateway/                # Node WhatsApp gateway (Baileys)
  apps/mobile/            # Expo app (Android + iOS)
  apps/desktop/           # Electron app (Windows)
  scripts/                # Import, migration, backup tooling
  tests/                  # 40+ test suites (FakeSupabase fixture)
  docs/                   # Full documentation
  MAP.md                  # "What do you want to change?" quick index
```

---

### Database Architecture

All CRM data lives in **local PostgreSQL** (accessed through PostgREST); Supabase handles auth only. Critical operations run as **PostgreSQL RPCs**, not app-side logic:

| RPC | Purpose |
|-----|---------|
| `award_xp_and_coins` | Single path for XP/coins/level mutations |
| `change_lead_status` | State machine validator for lead transitions |
| `distribute_leads_to_agents` | Round-robin bulk distribution |
| `acquire_lead_lock` / `release_lead_lock` | Pessimistic locking with TTL |
| `increment_employee_counter` | Atomic counter updates |
| `purchase_store_item` | Transactional store purchases |
| `check_rate_limit` | Per-user rate limiting |
| `claim_hot_lead` | Race-condition safe atomic claim |
| `generate_daily_highlights` | End-of-day cinematic data |

---

### API Endpoints

The backend serves 221 routes organized by `# ==== SECTION ====` banners in `app.py`. Interactive docs at `/api/docs` (Swagger UI), spec at `/api/openapi.json`. Prefer the `/api/v1/...` prefix — legacy `/api/...` paths still work but return a `Deprecation` header.

- **Auth** - Login, signup, password reset, 2FA
- **Leads** - CRUD, import, distribute, lock, status transitions
- **Actions** - WhatsApp, calls, meetings, deals, notes
- **Gamification** - XP, quests, leaderboard, badges, store, competitions
- **Game** - Positions, stamina, break room, hot leads, high fives, power hours
- **Admin** - Employees, teams, KPIs, analytics, audit log
- **Real Estate** - Listings, owners, transactions, off-plan
- **WhatsApp** - Send/receive messages, webhook handler
- **AI** - Lead analysis, weekly reports
- **Ads** - Campaigns, webhooks, lead capture

---

### License

Copyright (c) 2026 **Hesham Hussin** - All Rights Reserved.

This software is proprietary. See [LICENSE](LICENSE) for details.

---

### Author

**Hesham Hussin**
- GitHub: [@heshamhussin961-design](https://github.com/heshamhussin961-design)
- Project: AlSaeb Construction CRM

---

<p align="center">
  <strong>AlSaeb CRM</strong> - Turn your sales team into heroes
</p>


---

### Documentation

| File | Contents |
|------|----------|
| `MAP.md` | **Start here.** One-page index: "what do you want to change → go here" (Arabic) |
| `CLAUDE.md` | Architecture deep-dive + working conventions for AI assistants |
| `docs/SYSTEM_DOCUMENTATION.md` | Full system reference (Arabic) |
| `docs/USER_GUIDE.md` | End-user guide (Arabic) |
| `docs/HANDOVER.md` | Step-by-step production deployment + go-live checklist |
| `docs/CHANGELOG_V3.md` | V3 features (import, OpenAPI, backup, skills/seasons/trading) |
| `docs/BOT_CHANGES.md` | WhatsApp bots, escalation, bulk outreach |
| `docs/WHATSAPP_QR_PLAN.md` | Architecture of the QR multi-account WhatsApp integration |
| `docs/MOBILE_APP_GUIDE.md` | Mobile app plan and API surface |
| `docs/PIXXI_*.md` | UI design-system spec (implemented — see `static/css/tokens.css`) |
| `gateway/README.md` | Running the Node (Baileys) WhatsApp gateway |

### Tests

```bash
pytest          # 40+ suites, all green
ruff check .    # clean
```

---

# خريطة المشروع (MAP)

> *المصدر: `MAP.md`*

## 🗺️ خريطة المشروع — عايز تغيّر إيه؟

> ملف واحد يقولك تروح فين. مفيش تخمين ومفيش لف.

---

### 🖥️ الواجهات (اللي المستخدم بيشوفه)

| عايز تغيّر | روح لـ |
|---|---|
| اللوحة الموحّدة (أدمن + مدير + مندوب) | `templates/admin.html` |
| اللعبة ثلاثية الأبعاد | `templates/world.html` + `static/game/` |
| خريطة المدينة | `templates/map.html` |
| شجرة المهارات | `templates/skills.html` |
| الترجمة عربي/إنجليزي | `static/i18n.js` + `static/i18n_extra.js` |

⚠️ **مفيش `templates/agent.html`.** صفحة المندوب المنفصلة اتشالت والنظام اتوحّد
في `admin.html` (الصلاحيات بتتحكم في اللي بيظهر). مسار `/agent` بيعمل redirect
على `/admin`.

**مفيش خطوة بناء.** تعدّل الملف → تحفظ → تعمل Refresh. خلاص.
(فيه دمج اختياري للملفات الصغيّرة: `npm run build:assets`.)

---

### ⚙️ الباك إند

كل المسارات (221 مسار) في **`app.py`** — ملف واحد كبير مقسّم ببانرات:

```
# ==================== LEADS ====================
# ==================== ACTIONS ====================
# ==================== QUESTS ====================
```

**عشان تلاقي حاجة بسرعة:** افتح `app.py` واعمل بحث (Ctrl+F) على اسم القسم بالإنجليزي.

| عايز تغيّر | القسم / الملف |
|---|---|
| العملاء (Leads) | بانر `LEADS` في `app.py` |
| النقاط والعملات | بانر `ACTIONS` + دالة `award_xp_and_coins` |
| المهام اليومية | بانر `QUESTS` |
| المتجر | بانر `STORE` |
| لوحة الشرف | بانر `LEADERBOARD` |
| بوت الواتساب | `bot_agents.py` |
| إرسال واتساب | `whatsapp_client.py` + `gateway/` |
| تحويل العملاء للمناديب + التذكير | `escalation.py` |
| التواصل الجماعي | `outreach.py` |
| الذكاء الاصطناعي | `ai_client.py` |
| تقييم الليدز بالـ ML | `ml_scoring.py` |
| رفع الملفات | `storage_local.py` |
| طبقة قاعدة البيانات | `db_client.py` |

---

### 📱 التطبيقات

| التطبيق | المكان | البناء |
|---|---|---|
| موبايل (أندرويد + آيفون) | `apps/mobile/` | `eas build` |
| ويندوز | `apps/desktop/` | تلقائي في GitHub Actions |

**بناء الموبايل:**

```bash
cd apps/mobile
eas build --platform android   # APK / جوجل بلاي
eas build --platform ios       # آبل ستور
```

**أصول المتجر** (أيقونة، غلاف، سياسة الخصوصية، النصوص): `store/`

---

### 🗄️ قاعدة البيانات

| الملف | لإيه |
|---|---|
| `schema_local.sql` | السيرفر (PostgreSQL) — **ده اللي بتعدّل فيه** |
| `schema_complete.sql` | Supabase (النسخة القديمة) |

⚠️ **قاعدة مهمة:** النقاط والعملات والمستويات **مايتعدلوش مباشرة في الجداول**. لازم يعدّوا على دالة `award_xp_and_coins`. لو عدّلت الجدول مباشرة، الترقيات والمهام هتتلخبط.

---

### 🚨 لو حصلت مشكلة في السيرفر

**السيرفر:** `169.58.27.253` — كل حاجة شغالة بـ Docker

```bash
ssh root@169.58.27.253

docker ps                          # إيه الشغّال؟
docker logs alsaeb-crm --tail 50   # إيه الخطأ؟
docker restart alsaeb-crm          # إعادة تشغيل
```

**الكونتينرات الأربعة:**

- `alsaeb-crm` — التطبيق
- `alsaeb-postgres` — قاعدة البيانات
- `alsaeb-postgrest` — طبقة البيانات
- `alsaeb-wa-gateway` — واتساب

**نسخة احتياطية سريعة:**

```bash
docker exec alsaeb-postgres pg_dump -U alsaeb -d alsaeb | gzip > /root/backup-$(date +%F).sql.gz
```

---

### ✅ قبل ما ترفع أي تعديل

**الباك إند:**
```bash
ruff check .    # فحص التنسيق
pytest          # الاختبارات (٨٩ ملف)
```

**الواجهة** — دي جديدة، وموجودة لسبب: كل باگ وصل من الفريق في
أغسطس ٢٠٢٦ كان **زرار ساكت** — بيتداس ومايحصلش حاجة، من غير أي
خطأ في الكونسول ولا في اللوج. مفيش اختبار بايثون بيشوف ده.

```bash
npm run check      # ثواني، من غير متصفح — بيشتغل تلقائي قبل الدفع
npm run verify     # الكامل: check + ٢٧ شاشة بالمتصفح + مسار الليد كامل
```

| الأمر | بيسأل إيه |
|---|---|
| `lint:frontend` | سمة `onclick=` في ماركب الـJS؟ مفتاح متكرر؟ مراقب DOM غير محمي؟ |
| `typecheck` | فيه اسم بيتنادى وهو مش موجود؟ (ReferenceError وقت الضغط) |
| `csp:check-handlers` | كل دالة معالج لسه معرّفة؟ |
| `csp:verify-all` | معالجات الست صفحات لسه مربوطة بكودها؟ |
| `test:e2e` | ٢٧ شاشة في /admin: بتفتح؟ أزرارها موصولة؟ فيها قفلة؟ |
| `test:pages` | /map · /skills · /world · /privacy: مخالفة CSP؟ زرار ميت؟ |
| `test:flows` | الليدز + العمليات + الحضور: الشغل بيتم فعلاً؟ |

- الكريدنشيالز في `.env.e2e` (متجاهَل في git).
- `E2E_CPU=6` بيحاكي جهاز ضعيف — الحد ١٥٠٠ملي لكل شاشة.
- `E2E_SELFTEST=1` بيزرع أعطال ويتأكد إن الفحص بيشوفها.
- الهوك: `git config core.hooksPath .githooks` (مرة واحدة).

⚠️ `static/js/app/` = ٦ أجزاء **ترتيبها مهم** — كانت ملف واحد
واتقسمت بـ`tools/split_app_admin.js`. متقلبش ترتيبهم في
`admin.html`، وشغّل `npm run split:check` لو لمست الترتيب.

---

### 📚 التوثيق التفصيلي

كله في `docs/`. الأهم:

- `docs/SYSTEM_DOCUMENTATION.md` — شرح النظام
- `docs/USER_GUIDE.md` — دليل المستخدم
- `docs/HARDENING_2026_09_07.md` — تقسية العزل بين الشركات: اللي اتعمل، اللي فاضل، وخطوات النشر
- `CLAUDE.md` — تفاصيل تقنية معمّقة

---

### 🗂️ شكل المشروع

```
CRM/
├─ app.py              ← الباك إند (كل المسارات)
├─ templates/          ← الواجهات
├─ static/             ← CSS / JS / اللعبة
├─ apps/mobile/        ← تطبيق Expo
├─ apps/desktop/       ← تطبيق ويندوز
├─ store/              ← أصول المتجر
├─ docs/               ← التوثيق
├─ scripts/            ← أدوات الاستيراد
├─ tests/              ← الاختبارات
└─ schema_local.sql    ← قاعدة البيانات
```

---

# دليل التسليم (Handover)

> *المصدر: `docs/HANDOVER.md`*

## 🚀 دليل التسليم النهائي — AlSaeb CRM

> Checklist خطوة بخطوة لنشر المشروع على الإنتاج وتسليمه للعميل.
> آخر تحديث: 2026-05-29

---

### 0) قبل ما تبدأ — متطلبات

- حساب Supabase (مشروع نشِط — مش paused)
- Python 3.11+ و `pip`
- (اختياري) Docker + docker-compose
- مفاتيح: Supabase (URL + service key + anon key)، وWhatsApp/AI لو هتستخدمهم

---

### 1) قاعدة البيانات (Supabase) — 🔴 إجباري

> ⚠️ ملاحظة: لو المشروع متوقّف (paused) على الـ free tier، لازم تشغّله الأول.
> الـ free tier بيسمح بمشروعين نشطين بس — لو وصلت الحد، أوقف/امسح مشروع أو اعمل upgrade.

1. افتح **Supabase → SQL Editor**.
2. شغّل محتوى `schema_complete.sql` بالكامل.
   - الملف **idempotent** (آمن تعيد تشغيله؛ بيستخدم `IF NOT EXISTS` / `OR REPLACE` / `EXCEPTION`).
   - بيضيف كل الجداول والدوال **بما فيها Gamification V3** (skills / seasons / trading) ويزرع المهارات المبدئية.
3. (لو عايز داتا تجريبية) شغّل `seed_demo.sql` بعد الـ schema.
4. **لإعادة ضبط كامل**: شغّل `schema_DROP_ALL.sql` الأول، بعدين `schema_complete.sql`.

**تأكيد النجاح:** لازم تلاقي الجداول دي موجودة:
`skill_nodes`, `employee_skills`, `seasons`, `season_participants`, `trade_offers`
والدوال: `unlock_skill`, `get_active_season`, `add_season_xp`, `create_trade`, `accept_trade`, `respond_trade`.

---

### 2) متغيرات البيئة (.env) — 🔴 إجباري

انسخ `env.example` لـ `.env` واملأ:

| المتغير | إجباري | ملاحظة |
|---------|--------|--------|
| `SUPABASE_URL` | ✅ | من Supabase project settings |
| `SUPABASE_SERVICE_KEY` | ✅ | backend فقط — **متسربهوش للمتصفح** |
| `SUPABASE_ANON_KEY` | ✅ | بيتعرض للمتصفح عبر `/api/config` |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` | ⬜ | للـ AI (بيشتغل fallback من غيرهم) |
| `WHATSAPP_TOKEN` + متعلقاته | ⬜ | بيفشل بأمان لو غايب |
| `SENTRY_DSN` | ⬜ | لتتبّع الأخطاء (اختياري) |

---

### 3) Storage Bucket — 🔴 إجباري لو بتستخدم رفع ملفات

1. Supabase → Storage → أنشئ bucket (مثلاً `alsaeb-docs`) للصور والعقود.
2. اضبط صلاحياته حسب الحاجة (private + RLS).

---

### 4) التشغيل

#### محلياً
```bash
pip install -r requirements.txt
python app.py          # http://localhost:5000
```

#### Docker (إنتاج)
```bash
docker compose up --build    # gunicorn، 4 workers، healthcheck على /api/config
```

#### استضافة جاهزة
الملفات موجودة: `Procfile` (Heroku)، `render.yaml` (Render)، `railway.toml` (Railway).

---

### 5) النسخ الاحتياطي — 🟠 موصى به بشدة

Supabase free tier بياخد backup للـ DB أسبوعياً بس — **مش بياخد backup للـ Storage**.

اعمل cron job يومي:
```bash
0 3 * * * cd /path/to/app && python scripts/backup_storage.py --bucket all --keep 14 >> /var/log/alsaeb-backup.log 2>&1
```
- `--bucket all` بيعمل backup لكل الـ buckets في أرشيف واحد
- `--keep 14` بيمسح النسخ الأقدم من 14 يوم

---

### 6) فحص نهائي (Smoke Test) — 🟠 موصى به

بعد النشر، افتح وجرّب:

| الصفحة | المسار | اتأكد إن |
|--------|--------|---------|
| Landing | `/` | بتفتح |
| Admin | `/admin` | login + الإحصائيات بتظهر |
| Agent | `/agent` | login + الليدز بتظهر |
| المهارات | `/agent` → تبويب 🌳 | الشجرة بتظهر والفتح بيشتغل |
| المواسم | `/agent` → تبويب 📅 | الموسم النشِط + الترتيب |
| المقايضات | `/agent` → تبويب 🔁 | إنشاء/قبول/رفض عرض |
| إنشاء موسم | `/admin` → أحداث اللعبة | الفورم بيتسجّل |
| API Docs | `/api/docs` | Swagger UI بيفتح |
| استيراد ليدز | `/admin` → استيراد | رفع ملف .xlsx بيشتغل |

تأكيد سريع للـ API:
```bash
curl https://YOUR_DOMAIN/api/health
curl https://YOUR_DOMAIN/api/openapi.json | head
```

---

### 7) الاختبارات الآلية

```bash
pytest          # 175 اختبار لازم ينجحوا كلهم
ruff check .    # All checks passed
```

---

### 8) ملاحظات تشغيلية

- **XP/coins**: دايماً عبر RPC `award_xp_and_coins` — ده دلوقتي بيغذّي الموسم النشِط تلقائياً.
- **مضاعِفات المهارات**: بتتطبّق على XP المكالمات (`call_xp_mult`) والصفقات (`deal_xp_mult`).
- **API versioning**: استخدم `/api/v1/...` (المسارات القديمة شغّالة بس بتجيب header `Deprecation`).
- **مفتاح الـ service key**: لازم يفضل على السيرفر بس — متعرضهوش للمتصفح أبداً.

---

### 8.5) ربط واتساب بـ QR (Baileys) — اختياري

> ميزة منفصلة. لو مش هتستخدمها، سيب `WA_GATEWAY_URL` فاضي والـ CRM يشتغل عادي.
> ⚠️ غير رسمي — استخدم رقم مخصّص؛ في خطر حظر الرقم مع الإرسال الكثيف.

**خطوات التفعيل:**

1. شغّل سيرفر الـ gateway (في مجلد `gateway/`):
   ```bash
   cd gateway && cp .env.example .env   # واملأ WA_GATEWAY_SECRET
   npm install && npm start             # أو: docker compose up wa-gateway
   ```
2. في `.env` بتاع الـ Flask، ظبّط:
   ```
   WA_GATEWAY_URL=http://localhost:8088
   WA_GATEWAY_SECRET=نفس-السر-اللي-في-الـ-gateway
   BROCHURE_URL=https://...        # اختياري: بروشور البوت يوسف
   ```
3. شغّل الـ schema المحدّث (فيه جداول `wa_accounts/wa_chats/wa_messages`).
4. في لوحة الأدمن → تبويب **📲 واتساب** → «ربط حساب» → امسح الـ QR من واتساب الموبايل.
5. أول ما يتربط: بيسحب كل المحادثات والأرقام ويحلّلها تلقائياً، وأي رسالة جديدة بتعدي على البوتات.

**Checklist تجربة حيّة (مش بينفع يتجرّب بدون أرقام حقيقية):**
- [ ] الـ gateway شغّال و`/health` بيرد.
- [ ] ربط حساب + ظهور الـ QR + مسحه ينجح (status=connected).
- [ ] رسالة واردة بتظهر في المحادثات + البوت بيرد.
- [ ] حساب تاني منفصل في الـ CRM.
- [ ] تبويب «كل المحادثات» بيجمع الحسابين.
- [ ] الجلسات بتفضل بعد restart (volume `wa-sessions`).

التفاصيل الكاملة في **`WHATSAPP_QR_PLAN.md`** و **`gateway/README.md`**.

---

### 9) المتبقّي للمستقبل (مش blocking للتسليم)

- ✅ **الترجمة (EN/AR) مكتملة 100%** — كل نصوص الواجهات مغطّاة في `static/i18n.js` + `static/i18n_extra.js`. زرار تبديل اللغة بيقلب الواجهة كاملة.
- ✅ **Voice chat (WebRTC) شغّال** — في `static/game/engine/multiplayer.js` (peer connections + spatial audio) وزرّ المايك في `templates/world.html`.
- ✅ **Lead scoring بالـ ML متاح** — endpoint `/api/admin/ml/train` بيدرّب الموديل على الليدز المغلقة (يحتاج 4 ليدز مغلقة على الأقل). شغّله من لوحة الأدمن بعد تجميع داتا كفاية.
- ⬜ تطبيقات iOS/Android native منشورة على الستورات (الـ PWA + غلاف Capacitor/Flutter جاهزين، باقي النشر الفعلي).

#### النسخ الاحتياطي

- **Supabase Storage** (الوضع القديم): `python scripts/backup_storage.py --keep 14`
- **التخزين المحلي + PostgreSQL** (الوضع الحالي dual-DB): `python scripts/backup_local.py --keep 14`
  - بيعمل أرشيف واحد فيه ملفات `FILE_STORAGE_PATH` + `pg_dump` للـ `LOCAL_PG_DSN`.
  - cron يومي: `0 3 * * * cd /opt/alsaeb && /opt/alsaeb/.venv/bin/python scripts/backup_local.py --keep 14 >> /var/log/alsaeb-backup.log 2>&1`

التفاصيل الكاملة للميزات الجديدة في **`CHANGELOG_V3.md`**.

---

# System Documentation

> *المصدر: `docs/SYSTEM_DOCUMENTATION.md`*

## 📘 AL SAEB CRM — التوثيق الشامل للسيستم

> **المشروع:** AL SAEB CRM — نظام إدارة عملاء عقاري مع جيمفيكشن وذكاء اصطناعي
> **الموقع:** [al-saeb-crm.online](https://al-saeb-crm.online)
> **آخر تحديث:** ٢٤ مايو ٢٠٢٦
> **الإصدار:** v1.1.0 — Gold Edition

---

### 📑 جدول المحتويات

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

## ١. نظرة عامة

### 🎯 الهدف من السيستم

AL SAEB CRM هو **سيستم متكامل لإدارة عملاء العقارات** بنكهة **جيمفيكشن (Gamification)** عشان يحفز فريق المبيعات. السيستم بيدمج:

- 🏢 **CRM تقليدي** — ليدز، عقارات، عمليات، عمولات
- 🎮 **عناصر لعبية** — XP، Levels، Coins، Badges، Quests، Leaderboard
- 🤖 **ذكاء اصطناعي** — Gemini AI لتحليل الليدز وبوتات WhatsApp
- 📱 **PWA + Web** — يشتغل على الموبايل والكمبيوتر
- 🌐 **عربي + إنجليزي** مع dark/light mode

### 👥 الفئة المستهدفة

- شركات وساطة عقارية في الإمارات (٥-١٠٠ موظف)
- فرق مبيعات بحاجة لمتابعة دقيقة للأداء
- مديري شركات يبغوا dashboards وتقارير

### 🏆 ما يميز السيستم

1. **جيمفيكشن حقيقي**: ليس مجرد points — في عالم 3D و map تفاعلية
2. **AI integrated**: تحليل ليدز + بوتات واتساب + AI Coach
3. **متعدد المنصات**: Web (Admin) + PWA (Agent) + Game 3D + Journey Map
4. **عربي/إنجليزي ديناميكي**: تبديل فوري لكل النصوص
5. **براند موحّد**: ذهبي/أسود مطابق للوجو AL SAEB

---

## ٢. المعمارية التقنية

### 🔧 Tech Stack

#### Backend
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

#### Frontend
| المكون | التقنية |
|--------|---------|
| Framework | **Vanilla JS** + Tailwind CSS (CDN) |
| 3D Engine | **Three.js** (r160) |
| 2D Map | **SVG** (custom) |
| Charts | **Chart.js** |
| PWA | Service Worker + Manifest |
| State | LocalStorage (لغة، theme، JWT) |

#### Hosting
- **VPS:** `169.58.27.253` (`root@vmi3444248`، المشروع في `/root/gamified-crm`)
- **Domain:** `al-saeb-crm.online` (SSL محصّن)
- **كل حاجة بتشتغل بـ Docker** — 4 كونتينرات:
  `alsaeb-crm` (التطبيق) · `alsaeb-postgres` (قاعدة البيانات) ·
  `alsaeb-postgrest` (طبقة البيانات) · `alsaeb-wa-gateway` (واتساب)

### 📦 الـ Codebase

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

### 💰 التكلفة التشغيلية الشهرية

| البند | التكلفة |
|------|--------|
| VPS Hostinger/Contabo | ~$5-10 |
| Supabase (Free tier) | $0 |
| Gemini API | $0 (free tier) |
| WhatsApp Business | $0 (free 1000 conv/mo) |
| Domain + SSL | $0 (Let's Encrypt) |
| **المجموع** | **~$5-10/شهر** |

---

## ٣. الأدوار في السيستم

### 👔 Admin
- صلاحيات كاملة: إدارة موظفين، حذف، تعديل، تقارير
- يدخل عبر `/admin`
- يقدر يقفل/يفتح أي موظف

### 👨‍💼 Manager
- يدير فريق محدد
- يشوف أداء الفريق فقط
- يقدر يعتمد العمليات

### 🎯 Sales Agent
- موظف مبيعات
- يدخل عبر `/agent`
- يشتغل على ليداته فقط
- يكسب XP/Coins من كل action

### 🔒 Locked Employee
- موظف مقفول (banned مؤقتاً)
- مايقدرش يدخل السيستم لحد ما الأدمن يفتحه

---

## ٤. الميزات الكاملة

### 🎯 ٤.١ إدارة الليدز (Leads Management)

#### ✅ في الـ Admin Panel
- **عرض كل الليدز** (admin يشوف الكل، agent يشوف بتاعه فقط)
- **إضافة ليد يدوياً** عبر فورم متكامل (اسم، موبايل، مصدر، ميزانية، نوع عقار، إلخ)
- **استيراد Excel** (bulk import مع dedupe)
- **تصدير CSV/PDF**
- **بحث متقدم** بالاسم، الموبايل، الإيميل، الـ AI Summary
- **فلتر بالحالة** (جديد، اتواصل، مهتم، ميتنج، تفاوض، فاز، خسارة)
- **توزيع تلقائي** على الفريق (round-robin، random، حسب الأداء)
- **حذف بـ soft delete**

#### ✅ في الـ Agent App
- **قائمة ليدزي** مع status chips
- **بحث + فلتر**
- **تفاصيل الليد** مع تاريخ المحادثة كاملاً
- **Actions:** call, whatsapp, meeting, close deal, note
- **AI Analysis** — Gemini يحلل الليد ويقترح خطوة
- **Lead Lock** — قفل الليد بحيث لا يتعامل عليه موظف تاني
- **تغيير الحالة** عبر الـ state machine
- **Status History** — كل تغيير حالة بيتسجل

#### 🎮 الـ XP من Actions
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

### 🏢 ٤.٢ نظام العقارات (Listings)

- **إضافة عقار** مع تفاصيل (نوع، سعر، غرف، حمامات، مساحة، عنوان، إمارة)
- **ربط بالمالك** (Owner)
- **حالة:** متاح، مباع، إيجار، خارج السوق
- **صور** (يتم رفعها للـ Archive)
- **Off-Plan** قسم منفصل للمشاريع تحت الإنشاء
- **خريطة العقارات** (Leaflet map) مع pins

---

### 💰 ٤.٣ نظام العمليات (Transactions)

#### تفاصيل العملية الكاملة (٤ Tabs):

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

#### Workflow الاعتماد
- agent → ينشئ العملية
- manager/admin → يعتمدها
- تتسجل في إجمالي الصفقات للموظف

---

### 👥 ٤.٤ إدارة الفريق (Team)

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

### 📅 ٤.٥ نظام الحضور (Attendance)

#### للموظف
- **Check-in** بضغطة "وصلت" + GPS تحقق من الموقع
- **Check-out** بضغطة "مشيت"
- **Live Timer** يعد وقت العمل
- **تسجيل تلقائي** لساعات العمل + موقع GPS

#### للأدمن
- **Daily View** — كل موظف وحالته اليوم (حاضر/غائب/منصرف)
- **Monthly Report** — تقرير شهري بساعات كل موظف
- **Filtering** حسب التاريخ والفريق

---

### 🎮 ٤.٦ الجيمفيكشن (Gamification)

#### الأساسيات
- **XP & Levels** — نظام تقدم
- **Coins** — عملة افتراضية تشترى بها cosmetics
- **Badges** — شارات الإنجاز
- **Daily Streak** — متابعة يومية + بونص
- **Stamina** — طاقة تنفد، تشحن في غرفة الاستراحة

#### الـ Quests
- مهام يومية تتولد تلقائياً (مثلاً: "اقفل 3 صفقات اليوم")
- مكافآت XP/Coins عند الإنجاز
- بتظهر في الـ Home + 3D World

#### الـ Leaderboard
- Top 10 لاعبين
- Filter (أسبوعي/شهري/كل الوقت)
- يظهر للموظفين + الأدمن
- Big TV في 3D Office تعرضه live

#### الـ Store
- شراء items بالـ Coins
- Cosmetics (ألوان أفاتار، items للمكتب)
- يتم عرضها في الـ 3D World على مكتبك

#### الـ Special Events (في 3D)
- **🔥 Hot Lead** — ليد ساخن يظهر، أول واحد يصل ياخده
- **👔 CEO Visit** — XP × 2 لمدة دقيقتين
- **☕ Morning Meeting** — كل الـ NPCs بيتجمعوا
- **🎉 Party Mode** — موسيقى + ألوان متغيرة
- **🚨 Fire Drill** — تنبيه

#### الـ Achievements Popup
- لما تكسب badge جديدة → cinematic popup ذهبي
- مع confetti + صوت

---

### 🎮 ٤.٧ العالم 3D (Game3D)

#### الـ Scenes الـ 3
1. **🏠 البيت** — غرفة نوم + مطبخ + صالة
2. **🌆 المدينة** — شوارع متقاطعة + 30 مبنى + إشارات مرور
3. **🏢 المكتب** — 20 مكتب + zones + أرضية رخامية

#### الميكانيكا
- **تحكم WASD/أسهم** + Shift للجري
- **Mouse/Touch** للكاميرا
- **Joystick** على الموبايل
- **🚗 سواقة العربية** في المدينة:
  - W تسارع، S فرامل، A/D ستيرنغ
  - عداد سرعة
  - الموتور صوته بيتغير مع السرعة

#### الـ GPS النظام
- بانر فوق الشاشة بيوجهك (يمين/شمال/مستقيم)
- محطات تصل لها

#### الـ Traffic Lights
- 4 إشارات في التقاطع
- State machine: أحمر → أخضر → أصفر → أحمر
- صوت بيب لما تتغير

#### الـ Interaction Zones
- 💼 افتح CRM (يفتح iframe لـ `/agent`)
- 🏆 لوحة المتصدرين
- ☕ غرفة الاستراحة (يشحن stamina)
- 🎯 المهام
- 🏠 الذهاب للبيت
- 🚗 اركب العربية

#### الـ Multiplayer
- لاعبين تانيين بيظهروا كـ ghost characters
- اسم فوق رأس كل واحد
- 🤝 Hi-Five (مفتاح H)
- 💃 Emotes (مفاتيح 1-5)
- Position broadcast كل 100ms عبر Supabase Realtime

#### الـ Mini-games (في المكتب)
- 🏀 **Basketball** — حلقة في الـ break room
- 🎯 **Darts** — على الحائط الشرقي

#### الـ AI Coach
- بوت AI بيظهر فوق رأسك كل 90 ثانية
- نصايح ذكية من Gemini مبنية على أداءك

#### الـ NPCs
- زمايل افتراضيين على المكاتب الفاضية
- ٢٠ مكتب، حوالي ١٤ منهم فيهم NPCs
- أنيميشن تنفس + رأس بتلف (typing)
- تكلمهم بمفتاح **T** → Gemini chatbot

#### الـ Boss / Villain
- كل 4-8 دقايق يظهر "خصم" أحمر
- تهزمه بإقفال صفقات في الـ CRM (3 hits)
- مكافأة +100 XP + Achievement

#### الـ Camera Modes
- **F1** متابعة (default)
- **F2** Orbit
- **F3** Top-down
- **F4** FPS

#### الـ Day/Night Cycle
- دورة 5 دقائق
- شروق → ظهر → غروب → ليل
- السماء بتغير لونها
- ٣ scenes بإضاءة مختلفة

#### الـ Photo Mode (مفتاح P)
- يوقف اللعبة
- 5 filters (عادي، دافي، بارد، أبيض/أسود، sepia)
- 📸 يحفظ screenshot

#### الـ Pet 🐶
- robot صغير ذهبي بيلحقك
- antenna أحمر بيلمع

#### الـ Shop
- مبنى محل في المدينة، تدخله، تفتح المتجر
- 🚁 **Drone Delivery** — لما تشتري، drone بيطير من السما ويوصل المنتج لمكتبك

#### الـ Quick Travel (مفتاح M)
- خريطة تختار: 🏠 / 🌆 / 🏢
- ضغطة → fade transition

#### الـ Customization (مفتاح C)
- 8 ألوان للأورا حوالين شخصيتك
- slider للسرعة (1.5-4 م/ث)

#### الـ Big TV
- شاشة 6×3.5 متر في المكتب
- Top 5 leaderboard live (يتحدث كل 45 ثانية)

#### الـ Trophy Room
- 6 plinths في الـ NE corner
- الـ badges المكتسبة بتظهر ذهبية، المقفولة رمادية

#### الـ Cinematic Recap
- عند الغروب → overlay سينمائي بإحصائيات اليوم
- XP، صفقات، رسايل، مكالمات
- رسالة تشجيع حسب أداءك

#### الـ Weather
- مطر random كل ١-٣ دقائق احتمال 35%

---

### 🗺️ ٤.٨ خريطة AL SAEB Tower

#### المفهوم
**برج ذهبي عمودي** يمثل رحلتك. كل ما تكسب XP، تتقدم في البرج.

#### الـ 10 محطات (مناطق دبي حقيقية)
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

#### كل محطة فيها:
- **شوارع حقيقية** (Sheikh Zayed Road، Marina Walk، Mohammed Bin Rashid Blvd، إلخ)
- **3 كافيهات/مطاعم حقيقية** (Arabian Tea House، % Arabica، Tom & Serg، إلخ)
- **كافأة** (XP بونس + Coins)

#### الـ Skill Branches (٥ فروع)
- 📞 فرع المكالمات (اعمل 10 مكالمات)
- 💬 فرع واتساب (50 رسالة)
- 🤝 فرع الاجتماعات (20 اجتماع)
- 💎 فرع الصفقات الكبيرة (صفقة 1M+)

#### الـ UI
- Progress Header كامل (Lv + XP + Coins + Deals + المحطات المفتوحة)
- Next Milestone Preview (إيه اللي جاي)
- زرار "روح لمحطتي" عائم
- Modal تفاصيل لكل محطة
- Help Banner شرح للاستخدام

---

### 🤖 ٤.٩ الـ AI Bots (٣ بوتات WhatsApp)

#### 👨‍💼 خالد (المدير العام) — 30 سنة، مصري
**دور:** يستقبل كل الرسائل ويوزع.
- لو عميل بيسأل عن عقار → يحول ليوسف
- لو حد بيقدم على وظيفة → يحول لسارة
- لو خارج التخصص → يرفض بأدب

#### 👔 يوسف (مندوب مبيعات) — 25 سنة، مصري
**دور:** يجمع تفاصيل العميل ويحول لسيلز بشري.
- يسأل: نوع العقار، الغرض، المنطقة، الميزانية، التايم لاين
- لما يجمع 4 معلومات → handoff تلقائي لسيلز متاح
- ينشئ ليد في الـ CRM + push notification للسيلز

#### 👩‍💼 سارة (HR) — 27 سنة، مصرية
**دور:** فحص المتقدمين للوظائف.
- تسأل: الاسم، سنوات الخبرة، الراتب المتوقع، التوافر
- تقيم AI Score (0-100)
- لو **مفيد** (Score ≥ 70) → handoff لعمر (الأدمن) + إشعار + يحفظ application
- لو **مش مفيد** → رفض بأدب + يحفظ في الأرشيف

#### القاعدة الذهبية
كل بوت **يرد فقط** على تخصصه. لو سُئل عن أي شيء آخر، يقول: "أنا متخصص في X فقط".

#### الـ AI Provider
- **Gemini Flash** (مجاناً)
- Fallback: Anthropic Claude → OpenAI GPT → Heuristic

#### الـ Admin Monitoring
- صفحة 🤖 **محادثات البوتات** — كل المحادثات النشطة/المحولة
- صفحة 💼 **طلبات التوظيف** — كل المتقدمين بـ AI score + خيار قبول/رفض

---

### 📁 ٤.١٠ نظام الأرشيف (Documents)

- **رفع مستندات** (صور، PDF، Word، Excel، حد أقصى 10MB)
- **ربط بـ entity**: موظف، ليد، عملية، عقار، عقد، عام
- **فئات**: صورة، عقد، هوية، فاتورة، أخرى
- **بحث + فلتر**
- **تنزيل** بضغطة
- **حذف** (soft delete)
- يتخزن في **Supabase Storage bucket: `alsaeb-docs`**

---

### 🎯 ٤.١١ Webhooks النظام

- استقبال ليدز من Facebook Lead Ads
- استقبال ليدز من Custom webhook URL (لـ Property Finder، Bayut، إلخ)
- توقيع HMAC للأمان
- توزيع تلقائي على الفريق

---

### 📊 ٤.١٢ التقارير والتحليلات (KPI)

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

### 🏆 ٤.١٣ المسابقات (Competitions)

- إنشاء مسابقات داخلية
- جوائز XP/Coins
- ترتيب المشاركين

---

### 🔐 ٤.١٤ الأمان (Security)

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

### 📱 ٤.١٥ PWA (Progressive Web App)

- **Add to Home Screen** على Android + iOS
- **Service Worker** للـ offline cache
- **Push Notifications** عبر VAPID
- **Manifest** مع لوجو AL SAEB
- **Theme Color**: ذهبي `#D4A847`

---

### 🌗 ٤.١٦ Dark/Light Mode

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

### 🌐 ٤.١٧ الترجمة (i18n)

- **عربي ↔ إنجليزي** instant toggle
- يتحفظ في localStorage
- يغير direction: RTL ↔ LTR
- **١٢٤ مفتاح** مترجم جاهز
- إعادة رسم العناصر الديناميكية عند التبديل

---

## ٥. دليل الاستخدام

### 🚪 الدخول الأول

1. روح [al-saeb-crm.online](https://al-saeb-crm.online)
2. اختار:
   - **📊 لوحة التحكم** (للأدمن)
   - **🎯 صفحة الموظف** (للسيلز)
   - **🎮 العالم 3D** (تجربة لعبية)
   - **🗺️ الخريطة** (رحلة الإنجاز)

### 👔 سير عمل الأدمن

#### اليوم الأول
1. ادخل `/admin` بحساب الـ admin
2. اضغط **➕ إضافة موظف** لكل سيلز
3. اضبط **قواعد توزيع الليدز** (التدوير التلقائي)
4. اضبط **Webhooks** لو هتستقبل ليدز من Facebook
5. ارفع **Logo** والـ branding (اللوجو موجود)

#### يومياً
- شوف **Dashboard** للنظرة العامة
- راجع **🟢 الأونلاين** widget
- تابع **📅 الحضور**
- اعتمد **العمليات** المعلقة
- راجع **🤖 محادثات البوتات** و **💼 طلبات التوظيف**

#### أسبوعياً
- **تقرير KPI**
- **AI Report** للفريق
- **Audit Log** للمراجعة

### 🎯 سير عمل الموظف

#### الصباح
1. ادخل `/agent`
2. اضغط **📍 وصلت** (Check-in)
3. شوف **🎯 مهماتك اليوم** + **🔔 الإشعارات**
4. ابدأ الشغل على الليدز

#### خلال اليوم
- اضغط **WhatsApp** عشان تبعت رسالة (+10 XP)
- اضغط **Call** للمكالمة (+15 XP)
- **Meeting** لما تحجز ميتنج (+50 XP)
- **Close Deal** لما تقفل (+100-500 XP)
- استخدم **AI Hint** لاقتراحات

#### الـ Gamification
- شوف **ترتيبك** في الـ leaderboard
- اشتري **items** من المتجر بالـ coins
- العب في **🎮 العالم 3D** وقت الـ break
- استكشف **🗺️ الخريطة** لتشوف رحلتك

#### نهاية اليوم
- اضغط **👋 مشيت** (Check-out)
- شوف **ملخص اليوم** السينمائي

### 🤖 إعداد بوتات الواتساب

#### قبل البدء
1. تأكد إن `GEMINI_API_KEY` في `.env`
2. تأكد إن `WHATSAPP_TOKEN` + `WHATSAPP_PHONE_ID` مظبوطين
3. الـ webhook لازم يكون مظبوط في Meta Developer

#### كيف يشتغلوا
- أي رسالة جاية على WhatsApp Business → الـ webhook يستقبل
- يمر بالـ orchestrator (خالد)
- خالد يحدد: عقار → يوسف، توظيف → سارة
- يوسف/سارة يجمعوا معلومات + يحولوا لإنسان حقيقي

#### مراقبة البوتات
- `/admin#bot-chats` — كل المحادثات
- اضغط أي محادثة لتقرأ السجل الكامل
- `/admin#job-apps` — كل المتقدمين للوظائف

---

## ٦. Keyboard Shortcuts

### 🎮 في الـ Game 3D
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

### 📱 على الموبايل
- **Joystick** اليمين تحت — حركة
- **زرار ⚡** — تشغيل/إيقاف الجري
- **زرار ✨** — Space (تفاعل)
- **زرار 🎮** — قائمة الـ actions الإضافية (Hi-5، Chat، Map، Customize، Photo، Camera)
- **شريط emotes** فوق

---

## ٧. الـ API Endpoints

> **Total:** 150+ endpoint
> **Auth:** JWT Bearer token في `Authorization` header

### 🔐 Auth
```
POST /api/auth/* (handled by Supabase SDK)
GET  /api/me                       # بروفايل المستخدم الحالي
GET  /api/me/stats                 # إحصائيات تفصيلية
PATCH /api/me/mode                 # تبديل وضع احترافي/لعب
GET  /api/me/permissions           # الصلاحيات
GET  /api/config                   # public config (anon key, VAPID)
```

### 🎯 Leads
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

### 🏢 Listings & Owners
```
GET/POST/PATCH/DELETE  /api/listings/...
GET/POST/PATCH/DELETE  /api/owners/...
GET/POST              /api/projects/...     # off-plan
```

### 💰 Transactions
```
GET   /api/transactions
POST  /api/transactions             # create with full details
PATCH /api/transactions/:id         # update (property/party/broker)
POST  /api/transactions/:id/approve # manager approves
```

### 🎮 Actions (Gamification)
```
POST /api/actions/whatsapp          # log message + XP
POST /api/actions/call              # log call + XP
POST /api/actions/meeting           # log meeting + XP
POST /api/actions/close-deal        # close + big XP
GET  /api/actions/recent
```

### 👥 Admin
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

### 🤖 AI Bots
```
GET   /api/admin/bot/conversations              # list all bot chats
GET   /api/admin/bot/conversations/:id/messages # messages in a chat
GET   /api/admin/job-applications               # HR bot applications
PATCH /api/admin/job-applications/:id/status    # change app status
```

### 🤖 AI Endpoints
```
GET  /api/ai/coach          # daily tip from Gemini
POST /api/ai/npc-chat       # chat with office NPC
```

### 📁 Documents (Archive)
```
GET    /api/documents              # list with filters
POST   /api/documents              # save metadata (after Storage upload)
DELETE /api/documents/:id          # soft delete
```

### 📱 Push Notifications
```
POST /api/push/subscribe           # save device subscription
POST /api/push/unsubscribe
```

### 🪝 Webhooks
```
POST /api/webhooks/whatsapp        # incoming WA messages
POST /webhook/lead/:project_id     # custom lead intake
POST /webhook/facebook             # FB Lead Ads
```

### 🏆 Gamification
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

### 📅 Attendance
```
GET  /api/attendance/status        # my current status
POST /api/attendance/checkin
POST /api/attendance/checkout
GET  /api/attendance/monthly       # monthly report
```

---

## ٨. اللغات والترجمة

### 🌐 المدعومة
- 🇸🇦 **العربية** (default)
- 🇬🇧 **English**

### 📊 الإحصائيات
- **١٢٤ مفتاح ترجمة** جاهز في `static/i18n.js`
- **١,٢٢٩ نص عربي** في كل الصفحات
- **١١٥ نص إنجليزي**
- **~٢٠٠ نص رئيسي** اتعمل لهم data-i18n attributes (NAV + main labels)

### 🔧 طريقة الإضافة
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

## ٩. ما هو الناقص

> **بصراحة كاملة.** القايمة دي اتراجعت بند بند مقابل الكود الفعلي (يوليو ٢٠٢٦).
> معظم اللي كان مكتوب هنا قبل كده **اتعمل خلاص** — مسيبهوش عشان يبان الفرق.

### ✅ اتقفل خلاص (كان مكتوب ناقص وبقى موجود)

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

### 🟠 الناقص الحقيقي المتبقّي

#### 1. الـ Onboarding — مفيش خالص
- ❌ مفيش tutorial للموظف الجديد
- ❌ مفيش tour للأدمن
- ❌ مفيش tooltips على الأزرار المعقدة

**التحقق:** صفر نتيجة لـ `onboard|tour|tutorial` في `templates/admin.html`.

#### 2. الـ Accessibility — ضعيفة جداً
- ❌ **٥ سمات `aria-` بس** في ١٣,٧٥٤ سطر
- ❌ مفيش keyboard navigation كامل
- ❌ مفيش high-contrast mode

#### 3. تطبيقات الموبايل — مبنية بس مش منشورة
- ✅ `apps/mobile/` (Expo) و`apps/desktop/` (Electron) موجودين وبيتبنوا في GitHub Actions
- ❌ **النشر الفعلي** على جوجل بلاي / آب ستور لسه ماتمّش — محتاج حسابات المطوّر

#### 4. الأداء
- ✅ Caching متعمل (token + rate limit + responses)
- ⚠️ العالم 3D تقيل على موبايلات قديمة (٣ سنين+)
- ⚠️ الـ initial load كبير (Tailwind CDN + Three.js CDN)

### 🟢 إضافات مفيدة (Nice-to-Have)

- **AI Voice assistant** (بدل الشات)
- **Heat map** للمناطق الأكثر مبيعاً
- **Predictive AI** للصفقات اللي هتنجح
- **Dashboard widgets** قابلة للتخصيص
- **White-label** لشركات تانية
- **Multi-tenant** لو هيتباع كـ SaaS

---

## ١٠. خريطة التطوير المستقبلية

### 🔥 الأولوية ١ — تجربة المستخدم الجديد
- [ ] **Onboarding tour** للموظف الجديد وللأدمن
- [ ] **Tooltips** على الأزرار المعقدة

### ♿ الأولوية ٢ — Accessibility
- [ ] `aria-label` على كل الأزرار الأيقونية والحقول
- [ ] Keyboard navigation كامل + focus visible
- [ ] High-contrast mode

### 📱 الأولوية ٣ — نشر التطبيقات
- [ ] `eas build` + `eas submit` لأندرويد وآيفون
- [ ] أصول المتجر (أيقونة، لقطات، وصف) — في `store/`
- [ ] حساب Apple Developer ($99/سنة)

### ⚡ الأولوية ٤ — الأداء
- [ ] استبدال Tailwind CDN ببناء مسبق
- [ ] Lazy-load لأصول الـ 3D حسب قوة الجهاز

---

## 📞 معلومات مهمة

### 🌐 الـ URLs
- **Production:** [al-saeb-crm.online](https://al-saeb-crm.online)
- **Server:** `169.58.27.253` (`root@vmi3444248`) — المشروع في `/root/gamified-crm`
- **GitHub:** [github.com/heshamhussin961-design/gamified-crm](https://github.com/heshamhussin961-design/gamified-crm)

### 🔑 الـ Credentials المطلوبة في `.env`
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

### 📂 Files المهمة للمراجعة
- `MAP.md` — **ابدأ من هنا:** عايز تغيّر إيه → روح فين
- `CLAUDE.md` — المعمارية وقواعد الشغل
- `docs/MOBILE_APP_GUIDE.md` — دليل بناء تطبيق الموبايل
- `docs/USER_GUIDE.md` — دليل المستخدم بالعربي
- `docs/HANDOVER.md` — خطوات النشر
- `README.md` — overview على GitHub

### 🛠️ Commands المهمة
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

## 🎯 ملخص نهائي

### ✅ السيستم الحالي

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

### 🚀 جاهز للتسليم؟

**نعم** — السيستم شغّال في الإنتاج. الباقي تحسينات تجربة مستخدم مش blockers.

---

*آخر تحديث: ٣١ يوليو ٢٠٢٦ — مراجعة كاملة مقابل الكود*
*صاحب المشروع: Hesham Hussin*
*Made with ❤️ by Claude Code*

---

# User Guide

> *المصدر: `docs/USER_GUIDE.md`*

## 📖 دليل استخدام نظام AlSaeb CRM

> نظام إدارة علاقات العملاء المُلعَب — يحوّل العمل اليومي لفريق المبيعات إلى لعبة RPG بنقاط خبرة ومستويات ومكافآت
>
> آخر تحديث: 2026-05-19

---

### 🔗 روابط الوصول

| الصفحة | الرابط | الوصف |
|--------|--------|-------|
| اللوحة الموحّدة | `https://al-saeb-crm.online/admin` | كل الأدوار — أدمن، مدير، ومندوب. اللي بتشوفه بيتحدد بصلاحيتك |
| العالم ثلاثي الأبعاد | `https://al-saeb-crm.online/world` | مدينة 3D بمكتب داخلي وعربيات (نفس الصفحة على `/game` و`/game3d`) |
| خريطة المدينة | `https://al-saeb-crm.online/map` | خريطة NEON CITY التفاعلية |
| شجرة المهارات | `https://al-saeb-crm.online/skills` | فتح المهارات بالعملات |

> **ملحوظة:** كان فيه صفحة منفصلة للمندوب على `/agent` — اتشالت والنظام اتوحّد في
> `/admin`. الرابط القديم بيحوّلك تلقائياً.

---

### 👤 الأدوار والصلاحيات

| الدور | الصلاحيات |
|-------|----------|
| **Admin** | كل شيء — إدارة الموظفين، الليدز، الحملات، الإعدادات، التقارير، قاعدة البيانات |
| **Manager** | إدارة فريقه — توزيع الليدز، متابعة الأداء، تقارير الفريق |
| **Sales Agent** | العمل على الليدز المخصصة له — تواصل، مكالمات، ميتنجات، صفقات |

---

### 🔐 تسجيل الدخول

1. افتح `https://al-saeb-crm.online/admin` — نفس الرابط لكل الأدوار
2. أدخل **البريد الإلكتروني** وكلمة المرور
3. النظام يتعرف على دورك تلقائياً ويعرض الواجهة المناسبة

---

## 📋 لوحة الأدمن (Admin Panel)

### 1. التدوير التلقائي (Lead Rotation)

نظام توزيع الليدز تلقائياً على الموظفين:

- **إنشاء قاعدة**: حدد المشروع/المصدر → اختر الموظفين → فعّل القاعدة
- **التوزيع**: الليدز الجديدة بتتوزع بالتساوي (Round Robin)
- **التعديل**: يمكن تغيير القاعدة أو إيقافها في أي وقت

### 2. الموافقات

- مراجعة طلبات التغيير من الموظفين
- الموافقة أو الرفض مع سبب
- سجل كامل لكل الموافقات

### 3. مؤشرات KPI

لوحة تحليلات شاملة:

- **خط الأنابيب**: عدد الليدز في كل مرحلة
- **معدل التحويل**: نسبة الصفقات المغلقة من إجمالي الليدز
- **أفضل 5 موظفين**: ترتيب حسب الأداء
- **اتجاهات أسبوعية**: رسوم بيانية للأداء
- **أداء الحملات**: نتائج كل حملة إعلانية
- **تحليل النشاط**: توزيع الأنشطة على مدار الأسبوع

### 4. لوحة الشرف (Leaderboard)

- ترتيب جميع الموظفين حسب XP
- عرض المستوى والشارات والفريق
- فلترة أسبوعي/شهري

### 5. أحداث اللعبة

التحكم في أحداث خاصة لتحفيز الفريق:

- **ساعة القوة (Power Hour)**: مضاعفة XP لفترة محدودة
- **زيارة CEO**: حدث خاص بمضاعف XP عالي
- **ليد ساخن (Hot Lead)**: ليد عشوائي بمكافأة عالية — أول موظف يحصل عليه يفوز
- **منافسات (Competitions)**: تحديات بين الموظفين بجوائز

### 6. إدارة الفريق

#### إضافة موظف جديد
1. اضغط **"+ إضافة موظف"**
2. أدخل: الاسم، البريد، كلمة المرور، الدور، الوظيفة
3. اضغط **"إنشاء"**
4. الموظف يقدر يسجل دخول فوراً

#### حذف موظف
- اضغط أيقونة الحذف بجانب الموظف
- النظام يحذف كل البيانات المرتبطة تلقائياً (سجلات، نقاط، شارات، إلخ)
- الليدز المخصصة له بترجع "غير مخصصة"

#### تقرير PDF
- اضغط **"تقرير PDF"** → يتحمل تقرير بأداء كل الموظفين

### 7. الحضور والانصراف

- عرض سجل حضور كل الموظفين
- وقت الدخول والخروج وساعات العمل
- **GPS اختياري**: التحقق من الموقع عند تسجيل الحضور (نطاق 200 متر من المكتب)
- تقرير شهري مفصل

### 8. إدارة الليدز

#### استيراد من Excel
1. اضغط **"📤 استيراد Excel"**
2. حمّل النموذج (Template) أو ارفع ملفك مباشرة
3. الأعمدة المطلوبة: الاسم، الموبايل، البريد، المصدر، الحالة
4. النظام يكشف التكرار تلقائياً عن طريق رقم الموبايل
5. النتيجة: عدد المضاف + عدد المكرر + الأخطاء

#### توزيع الليدز
- اختر الليدز → اختر الموظفين → وزّع
- التوزيع بالتساوي (Round Robin)
- أو تعيين يدوي لموظف محدد

### 9. الحملات الإعلانية (Ads Dashboard)

- **إنشاء حملة**: الاسم، المنصة (Facebook/Instagram/Google)، الميزانية، التواريخ
- **ربط بالليدز**: كل ليد بيتربط بالحملة المصدر
- **إحصائيات**: المشاهدات، النقرات، التكلفة، عدد الليدز، معدل التحويل
- **Webhook**: رابط لاستقبال الليدز تلقائياً من Facebook Lead Ads

### 10. Webhooks

ربط النظام بخدمات خارجية:

- إنشاء Webhook جديد (URL + الأحداث المطلوبة)
- الأحداث المتاحة: ليد جديد، تغيير حالة، صفقة مغلقة، رسالة واتساب
- اختبار الـ Webhook قبل التفعيل

### 11. تقرير AI

- تقرير أسبوعي ذكي بالذكاء الاصطناعي
- ملخص أداء الفريق والتوصيات
- أفضل وأضعف الموظفين مع اقتراحات تحسين

### 12. التدفق الحي (Live Feed)

- متابعة نشاطات الفريق لحظة بلحظة
- صفقات مغلقة، مكالمات، ميتنجات، ترقيات مستوى

### 13. قاعدة البيانات

- عرض جميع الجداول في النظام (بالعربي)
- عدد السجلات في كل جدول
- أداة فحص وتصدير البيانات

### 14. سجل الأدمن (Audit Log)

- كل إجراء إداري مسجل: من فعله، متى، على ماذا
- تفاصيل كاملة (IP، المتصفح، البيانات)

---

## 📱 صفحة الموظف (Agent)

### الصفحة الرئيسية

عند فتح الصفحة يظهر:

#### سلسلة الأيام (Daily Streak)
- عدد الأيام المتتالية اللي دخلت فيها
- بونص 50 عملة كل يوم متتالي

#### تسجيل الحضور
- اضغط **"📍 وصلت"** لتسجيل وقت الدخول
- يظهر عداد وقت العمل
- اضغط **"انصراف"** عند المغادرة

#### إحصائيات اليوم
- عدد الرسائل المرسلة اليوم
- عدد المكالمات اليوم
- عدد الصفقات اليوم

#### 📩 رسائل واتساب جديدة
- كل رسالة واردة من عميل بتظهر هنا فوراً (Real-time)
- اضغط على الرسالة لفتح الليد والرد
- إشعار صوتي + اهتزاز الموبايل + Browser Notification
- Badge أحمر بعدد الرسائل الجديدة

#### المهمات اليومية (Quests)
- مهمات يومية (مثل: "اتصل بـ 5 ليدز" أو "اقفل صفقة")
- كل مهمة بجائزة XP وعملات
- اضغط **"إنجاز"** بعد إكمال المهمة

#### ترتيبك
- موقعك في لوحة الشرف مقارنة بزملائك

#### الشارات
- الشارات اللي حصلت عليها (صفقات، مكالمات، حضور مبكر، إلخ)

### إدارة الليدز

#### عرض الليدز
- قائمة بكل الليدز المخصصة لك
- فلترة حسب الحالة: جديد، متصل، مهتم، ميتنج، تفاوض
- كل ليد يعرض: الاسم، الرقم، الحالة، المشروع

#### فتح ليد
عند فتح أي ليد تظهر:

1. **بيانات الليد**: الاسم، الرقم، الحالة، المشروع
2. **أزرار الأكشن**:
   - 💬 **واتس**: فتح محادثة واتساب مع العميل
   - 📞 **اتصال**: تسجيل مكالمة
   - 📅 **ميتنج**: حجز اجتماع
   - 🏆 **صفقة**: إغلاق صفقة مع قيمتها
   - 🔄 **تغيير حالة**: نقل الليد للمرحلة التالية
   - 📝 **ملاحظة**: إضافة ملاحظة

3. **🤖 AI Hint**: اضغط "طلب نصيحة" والذكاء الاصطناعي يحلل الليد ويقترح أفضل طريقة للتعامل

4. **💬 محادثة واتساب**:
   - كل الرسائل الواردة والصادرة معروضة
   - الرسائل الجديدة بتظهر **لحظياً** (Real-time)
   - خانة رد مباشر — اكتب الرد واضغط "📤 ارسل"
   - الرسالة بتتبعت من الـ CRM مباشرة عبر WhatsApp API

5. **📜 السجل**: كل الأكشنز اللي اتعملت على الليد

### مراحل الليد (Lead Lifecycle)

```
جديد → متصل → مهتم → ميتنج → تفاوض → صفقة ✅
                                          ↘ خسارة ❌
```

كل تغيير حالة بيتسجل مع السبب والتاريخ.

### نقاط الخبرة (XP) والمكافآت

| الإجراء | XP | عملات |
|---------|-----|-------|
| إرسال رسالة واتساب | 10 | — |
| استقبال رسالة واتساب | 50 | — |
| مكالمة صادرة | 15 | — |
| مكالمة واردة | 30 | — |
| حجز ميتنج | 200 | 20 |
| إغلاق صفقة | 500 | 50 |
| إضافة ملاحظة | 5 | — |
| ترقية حالة ليد | 25 | 5 |
| استخدام AI | 2 | — |

> **ساعة القوة**: خلال Power Hour الـ XP بتتضاعف!

### المتجر (Store)

- اشترِ عناصر بالعملات (Coins)
- بعض العناصر تحتاج مستوى معين
- العناصر ممكن تكون: تخصيصات، مزايا خاصة، عناصر تجميلية

### الإعدادات

- **الوضع الاحترافي**: إخفاء عناصر اللعبة (XP، كونفيتي) — يظهر "تم تسجيل الإجراء" فقط
- **كتم الصوت**: إيقاف الإشعارات الصوتية

---

## 🎮 لعبة المكتب (2D Office Game)

لعبة ثنائية الأبعاد بمنظور علوي لمكتب الشركة:

#### التحكم
- **الكمبيوتر**: أسهم الكيبورد (↑↓←→)
- **الموبايل**: D-pad على الشاشة

#### المميزات
- **Multiplayer**: شوف زملائك يتحركون في المكتب لحظياً
- **CRM Modal**: اضغط على مكتبك لفتح واجهة الـ CRM
- **الطاقة (Stamina)**: كل أكشن بيستهلك طاقة — خذ استراحة في غرفة القهوة
- **الشارات**: تظهر فوق رأس اللاعب
- **Hot Leads**: ليد ساخن بيظهر عشوائياً — أول واحد يوصله يفوز!
- **High Fives**: صفق لزميلك لما يعمل شغل حلو
- **غرفة الاستراحة**: ماكينة القهوة + لعبة صغيرة لإعادة تعبئة الطاقة
- **Daily Highlights**: ملخص سينمائي نهاية اليوم (أفضل موظف، أكثر مكالمات، MVP)
- **CEO Visits**: زيارة المدير العام — مضاعف XP خاص
- **الفرق (Squads)**: انضم لفريق وتنافسوا مع بعض

---

## 🗺️ خريطة NEON CITY

خريطة مدينة سايبربانك تفاعلية — تمثل رحلة صعود الموظف من المبتدئ للأسطورة:

#### الـ 5 مناطق (Zones)

| المنطقة | الفصول | الوصف |
|---------|--------|-------|
| 🏗️ **Underground** (Ch 0-3) | البداية | صناعي، مظلم — الخطوات الأولى |
| 🌆 **Streets** (Ch 4-7) | الشوارع | نيون، حياة ليلية — بداية الصعود |
| ⚡ **Turning Point** (Ch 8-10) | نقطة التحول | ذروة الطاقة — المسلة المركزية |
| 🏙️ **Skyline** (Ch 11-15) | الأفق | أبراج زجاجية — المنطقة الراقية |
| ⭐ **Summit** (Ch 16-19) | القمة | أسطوري، سماوي — الناطحة النهائية |

#### كيف يعمل
- كل فصل (Chapter) = milestone مرتبط بـ XP
- العربية (Car Avatar) بتتحرك على الطريق حسب تقدمك
- **Fog of War**: المناطق اللي ما وصلتهاش مخفية
- اضغط على أي مبنى لفتح تفاصيل الفصل والقصة
- D-pad للتحكم + Auto-scroll يتبع العربية

---

## 💬 تكامل WhatsApp

### كيف يعمل
1. العميل يشوف الإعلان ويدوس **"تحدث على واتساب"**
2. الرسالة بتوصل عبر **WhatsApp Business API**
3. الـ **Webhook** بيستقبل الرسالة ويحفظها في قاعدة البيانات
4. لو الرقم جديد → بيتعمل **ليد جديد تلقائياً**
5. لو الرقم موجود → الرسالة بتتربط بالليد
6. الموظف يشوف **إشعار فوري** (صوت + vibration + browser notification)
7. الموظف يرد من **الـ CRM مباشرة** — الرد بيتبعت عبر WhatsApp API

### الإشعارات
- 🔊 صوت مزدوج (زي واتساب)
- 📳 اهتزاز الموبايل
- 🔔 Browser Notification (حتى لو التطبيق في الخلفية)
- 📩 Badge أحمر بعدد الرسائل في الصفحة الرئيسية
- 💬 الرسالة بتظهر لحظياً في الشات لو الليد مفتوح

---

## 🤖 الذكاء الاصطناعي

### AI Hint (نصيحة ذكية)
عند فتح أي ليد → اضغط **"طلب نصيحة"**:

الـ AI بيحلل:
- بيانات الليد (الاسم، المصدر، الحالة)
- تاريخ المحادثات السابقة
- الأكشنز اللي اتعملت

ويرجّع:
- **اقتراح**: أفضل خطوة تالية
- **Lead Score**: تقييم من 0-100
- **المشاعر (Sentiment)**: إيجابي/محايد/سلبي
- **قالب رسالة مقترح**

### تقرير AI الأسبوعي (للأدمن)
- ملخص أداء الفريق
- نقاط القوة والضعف
- توصيات عملية للتحسين

---

## 🏢 إدارة العقارات

### الوحدات (Listings)
- إضافة وحدة جديدة (نوع، مساحة، سعر، موقع)
- تحديث الحالة (متاحة، محجوزة، مباعة)
- ربط الوحدة بمشروع

### المالكون (Owners)
- قاعدة بيانات المالكين
- استيراد من Excel
- ربط المالك بالوحدات

### المعاملات (Transactions)
- تسجيل عملية بيع/إيجار
- حساب العمولة تلقائياً
- موافقة المدير على المعاملة

### المشاريع Off-Plan
- إدارة مشاريع تحت الإنشاء
- تتبع مراحل التسليم

---

## 🏆 نظام المنافسات (Competitions)

1. **الأدمن** ينشئ منافسة (مثل: "أكثر صفقات هذا الأسبوع")
2. يحدد: الفترة، الجائزة (XP + عملات)، نوع التحدي
3. الموظفين ينضموا للمنافسة
4. لوحة شرف خاصة بالمنافسة
5. الفائز يحصل على الجائزة تلقائياً

---

## 🛡️ الأمان

| الميزة | الحالة |
|--------|--------|
| تشفير HTTPS/SSL | ✅ مفعّل |
| مصادقة JWT (Supabase) | ✅ |
| صلاحيات حسب الدور (RBAC) | ✅ |
| حماية SQL Injection | ✅ |
| حماية XSS | ✅ |
| Rate Limiting | ✅ |
| تحقق Webhook (HMAC-SHA256) | ✅ |
| سجل تدقيق (Audit Log) | ✅ |
| Supabase RLS | ✅ |

---

## 📲 تثبيت كتطبيق (PWA)

صفحة الموظف (Agent) تدعم التثبيت كتطبيق على الموبايل:

#### Android
1. افتح `https://al-saeb-crm.online/agent` في Chrome
2. اضغط على **⋮** (ثلاث نقاط) فوق
3. اختر **"Add to Home Screen"** أو **"تثبيت التطبيق"**

#### iPhone
1. افتح الرابط في Safari
2. اضغط على **مشاركة** (↑)
3. اختر **"Add to Home Screen"**

بعد التثبيت — التطبيق يفتح بشاشة كاملة زي أي تطبيق عادي مع إشعارات.

---

## ❓ الأسئلة الشائعة

**س: ليه الـ XP مش بيزيد؟**
ج: تأكد إنك مش في "الوضع الاحترافي" (Professional Mode) — الـ XP بيتسجل بس مش بيظهر

**س: ليه مش شايف الليدز؟**
ج: الموظف يشوف بس الليدز المخصصة له. اطلب من الأدمن يخصصلك ليدز

**س: ازاي أرد على عميل واتساب؟**
ج: افتح الليد → في قسم "محادثة واتساب" → اكتب الرد واضغط "ارسل"

**س: ايه هي ساعة القوة؟**
ج: حدث مؤقت بيضاعف الـ XP — لما يتفعّل هتشوف إشعار. استغل الوقت!

**س: ازاي أحصل على شارة؟**
ج: الشارات بتتمنح تلقائياً لما تحقق الشرط (مثل: 100 مكالمة، 10 صفقات، حضور مبكر)

**س: ليه الطاقة خلصت؟**
ج: كل أكشن بيستهلك طاقة. روح غرفة الاستراحة في اللعبة واشرب قهوة!

**س: ازاي أسجل حضور؟**
ج: من الصفحة الرئيسية → اضغط "📍 وصلت" — لو GPS مطلوب لازم تكون في نطاق المكتب

**س: ازاي الأدمن يستورد ليدز من Excel؟**
ج: من قسم الليدز → "📤 استيراد Excel" → ارفع الملف — النظام يكشف التكرار تلقائياً

**س: ازاي أنشئ منافسة؟**
ج: من لوحة الأدمن → "أحداث اللعبة" → "منافسة جديدة" → حدد النوع والفترة والجائزة

**س: ازاي أربط الـ WhatsApp بالإعلانات؟**
ج: الإعلانات لازم تحتوي على رقم الواتساب المربوط بالـ API (+971 56 840 1000) — لما العميل يبعت رسالة هتسمع في الـ CRM تلقائياً

---

## 🏗️ البنية التقنية (للمطورين)

| المكون | التقنية |
|--------|---------|
| Backend | Flask (Python) — ملف واحد app.py، ٢٢١ مسار |
| Database | PostgreSQL محلي عبر PostgREST + RPCs |
| Auth | Supabase JWT (المصادقة بس) + RBAC decorators |
| Storage | ملفات محلية (`storage_local.py`) |
| WhatsApp | Meta Business API + Webhook، وبوابة Baileys QR |
| AI | Gemini / Anthropic Claude / OpenAI (سلسلة أولويات + fallback) |
| Billing | Stripe (اختياري) |
| Frontend | Vanilla JS + Tailwind CDN + Supabase JS SDK |
| Game Engine | Three.js r160 (ES modules, CDN importmap) |
| Hosting | Ubuntu 22.04 + Gunicorn + Nginx + SSL |
| Email | SMTP (اختياري) |

---

> **AlSaeb CRM** — حوّل فريق المبيعات لأبطال 🎮

---

# Mobile App Guide

> *المصدر: `docs/MOBILE_APP_GUIDE.md`*

## 📱 دليل تطوير الـ Mobile App — AlSaeb CRM

> **آخر تحديث:** 2026-05-21
> **الكاتب:** Hesham Hussin
> **الحالة:** Pre-planning — الـ web app شغال على [al-saeb-crm.online](https://al-saeb-crm.online)

---

### 🎯 الهدف من المستند

ده دليل تفصيلي لتطوير **iOS + Android native apps** لسيستم AlSaeb CRM، بما يشمل:
1. وضع المعمارية الحالية (web) وليه مش متبع Clean Architecture
2. ليه الـ backend الحالي **مظبوط 100%** للموبايل بدون refactor كبير
3. اللي محتاج يتعمل قبل ما نبدأ كتابة الموبايل
4. خطة الـ apps من الـ A للـ Z

---

### 1️⃣ المعمارية الحالية (Web)

#### Backend
- **`app.py`** — ملف Flask واحد (~8,900 سطر) فيه 221 endpoint
- Routes + Business logic + DB calls + AI integrations كلهم في نفس الملف
- منظم بـ banners (`# ==== SECTION ====`) بدلاً من modules
- الـ "real magic" في **PostgreSQL RPCs** (functions في `schema_local.sql`)
- Auth: **Supabase JWT** (Bearer tokens) — المصادقة بس
- DB: **PostgreSQL محلي عبر PostgREST** لكل داتا الـ CRM (`db_client.py`)
- AI: **Gemini Flash** (مجاني) → Anthropic → OpenAI fallback chain
- توثيق جاهز للـ codegen: `/api/openapi.json` + Swagger على `/api/docs`

#### Frontend Templates
- `templates/admin.html` — اللوحة الموحّدة لكل الأدوار (أدمن + مدير + مندوب)، PWA + Web Push
- `templates/world.html` — العالم ثلاثي الأبعاد (Three.js) على `/world` و`/game` و`/game3d`
- `templates/map.html` — خريطة المدينة السايبربانك
- `templates/skills.html` — شجرة المهارات
- `templates/privacy.html` — سياسة الخصوصية (مطلوبة لجوجل بلاي)

> ⚠️ `templates/agent.html` و`templates/game.html` (Phaser) **اتشالوا**. النظام اتوحّد
> في `admin.html`، واللعبة بقت Three.js.

#### ❌ ليه مش Clean Architecture؟
ده قرار مقصود من الـ project design (موثق في `CLAUDE.md`):
> "When adding endpoints, find the matching banner rather than creating new modules — the project **intentionally stays in one file**."

**الأسباب:**
- مفيش build step على الـ frontend (Tailwind CDN + vanilla JS)
- سهل في الـ debug والـ deploy
- سرعة تطوير عالية في المرحلة الأولى
- المنطق الأساسي محمي في PostgreSQL functions (مش بيتأثر بالـ Python refactor)

---

### 2️⃣ ليه الـ Backend الحالي **مظبوط** للموبايل؟

السؤال المهم: **هل لازم نـ refactor الـ Python كله قبل ما نبدأ الموبايل؟**

**الإجابة: لأ، مش لازم.** الموبايل ابليكيشن بيتعامل مع الـ HTTP API بس — مش بيشوف جوّا الكود الـ Python.

#### ✅ اللي بالفعل جاهز:
| الميزة | الحالة | للموبايل |
|--------|--------|----------|
| REST endpoints (`/api/...`) | ✅ موجود | حيوي ✅ |
| JWT Bearer Auth | ✅ موجود | حيوي ✅ |
| JSON responses | ✅ موجود | حيوي ✅ |
| HTTPS via Nginx | ✅ موجود | حيوي ✅ |
| Supabase Realtime | ✅ موجود (WebSocket) | حيوي ✅ |
| Push notifications backend | ✅ Web Push شغال | محتاج تعديل ⚠️ |

#### ⚠️ اللي محتاج تعديل/إضافة قبل الموبايل:
1. **توحيد شكل الـ responses** — بعض الـ endpoints بيرجع `{data: {...}}` وبعضها `{leads: [...]}` مباشرة
2. **OpenAPI/Swagger docs** — مش موجودين دلوقتي، **مهم جداً للموبايل**
3. **API Versioning** (`/api/v1/`) — عشان تغييرات بعد كده ميحطموش الـ apps القديمة
4. **Push backend** — يدعم APNs (Apple) + FCM (Google) بجانب Web Push الحالي

#### ❌ اللي **مش** محتاج تعديل:
- ❌ **Clean Architecture refactor** — الموبايل بيشوف الـ HTTP API بس، مش الكود
- ❌ **DI / Repository pattern** — مش هيفيد الموبايل في حاجة
- ❌ نقل الكود لـ FastAPI أو Django — Flask مظبوط جداً

---

### 3️⃣ Tech Stack الموصى به للـ Apps

#### الخيار الأمثل: **Flutter** ⭐ (Recommended)
**ليه؟**
- **Codebase واحد** يطلع iOS + Android (وموبايل ويب لو حبيت)
- Performance قريب من Native
- Supabase عندها **`supabase_flutter`** SDK رسمي ممتاز
- نفس الـ developer يقدر يشتغل على الـ apps الاتنين بدون فرق
- UI كاستوم بسهولة (لـ gamification الـ CRM لازم تكون عندك مرونة)
- موجود في الـ Google + ByteDance + eBay + BMW

```dart
// مثال: استدعاء API من Flutter
final response = await http.get(
  Uri.parse('https://al-saeb-crm.online/api/me'),
  headers: {'Authorization': 'Bearer $jwt'},
);
final data = jsonDecode(response.body);
```

#### الخيار البديل: **React Native**
- Codebase واحد + JavaScript familiar
- **بطيء شوية** عن Flutter
- Hot reload ممتاز
- Supabase JS SDK نفسه شغال
- مناسب لو الفريق عنده React experience

#### الخيار الناتيف (Two Apps): **Swift (iOS) + Kotlin (Android)**
- أفضل performance + native feel
- لازم team أكبر (developer لكل platform)
- وقت تطوير أطول
- مناسب لو محتاج features ناتيف عميقة (ARKit / Camera ML)
- **ممكن نختاره لاحقاً** لو الـ Flutter app نجح

#### مقارنة:
| | Flutter | React Native | Swift+Kotlin |
|--|---------|--------------|--------------|
| **Time to market** | ⚡ سريع | ⚡ سريع | 🐢 بطيء |
| **Code reuse** | ✅ 95%+ | ✅ 90%+ | ❌ 0% |
| **Performance** | ⚡⚡ ممتاز | ⚡ كويس | ⚡⚡⚡ الأفضل |
| **Team size needed** | 1 dev | 1 dev | 2 devs (iOS+Android) |
| **Supabase support** | ✅ ممتاز | ✅ ممتاز | ✅ ممتاز |
| **Cost (تقديري)** | $$ | $$ | $$$$ |

**التوصية النهائية:** Flutter للـ MVP، بعدين Native لو الـ scale كبر.

---

### 4️⃣ خطة الـ Mobile App (المرحلة الأولى — MVP)

#### Phase 0: Pre-Mobile (قبل ما يبدأ المطور الموبايل) — أسبوع واحد
**في الـ Web Backend:**

1. **توحيد شكل الـ Responses** (يومين)
   - كل endpoint يرجع نفس الـ envelope:
     ```json
     {
       "status": "success" | "error",
       "data": { ... },
       "message": "...",
       "timestamp": "2026-05-21T..."
     }
     ```
   - Audit الـ 135 endpoint الحالية

2. **إضافة OpenAPI Documentation** (يومين)
   - استخدم `flasgger` أو `flask-smorest`
   - كل endpoint يبقى موصوف: parameters, body, response shape, errors
   - الـ endpoint `/api/docs` يعرض Swagger UI

3. **API Versioning** (نص يوم)
   - كل الـ endpoints الحالية تتنقل لـ `/api/v1/...`
   - alias مؤقت يخلي القديم شغال (`/api/me` → `/api/v1/me`)

4. **Push Notifications يدعم Native** (يوم)
   - في `app.py` نضيف:
     - `send_push_apns(employee_id, ...)` لـ Apple
     - `send_push_fcm(employee_id, ...)` لـ Android
   - الـ `push_subscriptions` table يبقى فيها `platform` column (`web|ios|android`) + `token`
   - الـ Web Push الحالي يبقى كما هو

5. **CORS Headers** (نص يوم)
   - تأكيد إن الـ origins بتاع mobile apps مسموح بيها (في الـ debug)

#### Phase 1: MVP App (3-4 أسابيع)
**Screens الأساسية:**
1. **Login** (Supabase Auth — email + password)
2. **Home Dashboard** — XP, Level, Coins, Stamina, Daily Quests
3. **Leads List + Detail** — قائمة الليدز + تفاصيل كل ليد + actions
4. **Actions Quick** — Call, WhatsApp, Note buttons
5. **Leaderboard** — Top 10 + your rank
6. **Profile + Settings**
7. **Push Notifications** — للـ leads جديدة + WhatsApp messages

**Tech:**
- Flutter 3.x
- `supabase_flutter` للـ auth + realtime
- `flutter_local_notifications` للـ local
- `firebase_messaging` للـ FCM
- `flutter_apns` للـ APNs (iOS)
- State management: **Riverpod** أو **Bloc**
- UI: Material 3 + custom theme matching the web app

#### Phase 2: Advanced Features (2-3 أسابيع)
- WhatsApp inbox + reply (real-time)
- Voice notes recording
- Camera (لتسجيل لقاءات/visits)
- GPS tracking للـ attendance
- Offline mode (sqflite cache)
- Biometric login (Face ID / Fingerprint)

#### Phase 3: Gamification (1-2 أسبوع)
- Achievement badges popup
- XP animations
- Leaderboard live updates
- Streak tracker (calendar view)
- Daily highlights cinematic

#### Phase 4: 3D World على الموبايل؟ (اختياري — 2-3 أسابيع)
- استخدام **`flutter_3d_controller`** أو **WebView** لتشغيل `/game3d`
- بس مش ضروري للـ MVP

---

### 5️⃣ الـ API Endpoints اللي الموبايل هيستخدمها

#### Auth
```
POST /api/auth/login              # عبر Supabase SDK مباشرة
POST /api/auth/refresh
POST /api/auth/logout
```

#### الموظف
```
GET  /api/me                      # بيانات اللاعب
GET  /api/me/stats                # إحصائيات أسبوع/شهر
PATCH /api/me/mode                # toggle professional/game mode
GET  /api/badges/mine             # شارات الموظف
```

#### الليدز
```
GET    /api/leads                 # list (filter + pagination)
GET    /api/leads/:id             # detail
POST   /api/leads                 # create
PATCH  /api/leads/:id             # update
POST   /api/leads/:id/lock        # lock (anti-collision)
POST   /api/leads/:id/unlock
POST   /api/leads/:id/status      # change status
POST   /api/leads/:id/ai-analyze  # Gemini analysis
```

#### الـ Actions (LOG)
```
POST /api/actions                 # log call/message/deal/meeting
GET  /api/actions/recent
```

#### Gamification
```
GET  /api/leaderboard             # global top players
GET  /api/quests/me               # daily/weekly quests
POST /api/quests/:id/complete
GET  /api/store/items             # متجر العملات
POST /api/store/buy/:item_id
GET  /api/employees/me/inventory  # المشتريات
```

#### Realtime (عبر Supabase Realtime SDK)
- `leads` table (INSERT/UPDATE filter by assigned_to)
- `activity_feed` table (INSERT — for level ups, deals)
- `whatsapp_messages` table (INSERT — for inbound messages)
- `quests` table (UPDATE — for completion)

#### Push (Backend)
```
POST /api/push/subscribe          # save device token
POST /api/push/unsubscribe
```

---

### 6️⃣ Push Notifications — Detailed Plan

#### الحالة دلوقتي:
- `app.py` فيه `send_push_to_employee()` بتاع **Web Push (VAPID)**
- `push_subscriptions` table فيها `employee_id` + `subscription` JSONB

#### اللي محتاج يتعمل:
1. **توسيع `push_subscriptions` schema:**
   ```sql
   ALTER TABLE push_subscriptions ADD COLUMN platform TEXT DEFAULT 'web';
   -- platform: 'web' | 'ios' | 'android'
   ALTER TABLE push_subscriptions ADD COLUMN device_token TEXT;
   -- For iOS APNs token / Android FCM token (instead of full subscription JSON)
   ```

2. **في `app.py` نضيف:**
   ```python
   def send_push_to_employee(employee_id, title, body, url=None):
       subs = supabase.table('push_subscriptions').select('*').eq('employee_id', employee_id).execute().data
       for sub in subs:
           if sub['platform'] == 'web':
               _send_web_push(sub['subscription'], title, body, url)
           elif sub['platform'] == 'ios':
               _send_apns(sub['device_token'], title, body)
           elif sub['platform'] == 'android':
               _send_fcm(sub['device_token'], title, body)
   ```

3. **Libraries محتاجين:**
   - `apns2` للـ iOS (APNs)
   - `firebase-admin` للـ Android (FCM)
   - الـ Web Push الحالي يبقى كما هو (`pywebpush`)

4. **Credentials محتاجين:**
   - APNs: certificate من Apple Developer Account (Auth Key `.p8` file)
   - FCM: Service Account JSON من Firebase Console

---

### 7️⃣ المخططات (Diagrams)

#### الـ Architecture الحالي:
```
┌─────────────────┐
│   Browser/PWA   │ ← Web Push (VAPID)
└────────┬────────┘
         │ HTTPS
         ▼
┌─────────────────┐
│   Nginx (HTTPS) │ ← Port 443, HSTS, security headers
└────────┬────────┘
         │ proxy
         ▼
┌─────────────────┐
│  Gunicorn + Flask│ ← app.py (135 endpoints)
│  port 5003       │
└────────┬────────┘
         │
         ├──→ Supabase Postgres (DB + Auth + Realtime + RPCs)
         ├──→ Gemini / Anthropic / OpenAI (AI)
         └──→ WhatsApp Business API (Meta Graph)
```

#### الـ Architecture المخطط (بعد إضافة الموبايل):
```
┌────────────┐  ┌────────────┐  ┌────────────┐
│  Web App   │  │  iOS App   │  │ Android    │
│  (PWA)     │  │  (Flutter) │  │  App       │
└─────┬──────┘  └─────┬──────┘  └─────┬──────┘
      │ Web Push       │ APNs          │ FCM
      │                │               │
      └────────┬───────┴───────────────┘
               │ HTTPS REST + Supabase Realtime
               ▼
┌─────────────────────────────────────────────┐
│       Nginx + Flask app.py                  │
│  (الـ API الحالي — مش محتاج refactor)       │
└──────────────┬──────────────────────────────┘
               │
               ├──→ Supabase (DB + Auth + Realtime)
               ├──→ AI providers
               ├──→ WhatsApp API
               ├──→ APNs (Apple Push) ← جديد
               └──→ FCM (Google Push) ← جديد
```

---

### 8️⃣ Timeline + Cost Estimate (تقديري)

| Phase | Duration | Cost Estimate (UAE Market) |
|-------|----------|-----------------------------|
| **Phase 0: Backend Prep** (Swagger + versioning + APNs/FCM) | 5-7 أيام | 8,000-12,000 درهم |
| **Phase 1: MVP App** (Flutter) | 3-4 أسابيع | 25,000-40,000 درهم |
| **Phase 2: Advanced** | 2-3 أسابيع | 15,000-25,000 درهم |
| **Phase 3: Gamification** | 1-2 أسبوع | 8,000-15,000 درهم |
| **Phase 4: 3D World** (اختياري) | 2-3 أسابيع | 15,000-25,000 درهم |
| **App Store Submission** (iOS + Android) | 1 أسبوع | 2,000-4,000 درهم |
| **المجموع (بدون Phase 4)** | **~10 أسابيع** | **~58,000-96,000 درهم** |

**ملاحظات:**
- الأرقام دي للـ developer الواحد متوسط الخبرة
- Apple Developer Account: **$99/سنة** (~360 درهم)
- Google Play Console: **$25 لمرة واحدة** (~95 درهم)
- اختبار + QA إضافي محسوب

---

### 9️⃣ Checklist قبل البدء في الموبايل

#### قبل ما ندعو developer:
- [ ] توحيد شكل الـ API responses
- [ ] OpenAPI/Swagger documentation كاملة
- [ ] API versioning (`/api/v1/`)
- [ ] إضافة APNs + FCM للـ push backend
- [ ] إنشاء Apple Developer Account
- [ ] إنشاء Google Play Developer Account
- [ ] إنشاء Firebase Project
- [ ] إعداد certificates + keys في secure vault

#### وقت ما الموبايل يبدأ:
- [ ] اختيار Flutter (يفضل) أو React Native أو Native
- [ ] تحديد Brand colors + assets للـ app
- [ ] App Store screenshots + descriptions
- [ ] Privacy Policy + Terms of Service (لازم للـ store submission)
- [ ] Logo + App Icon (1024×1024)

---

### 🔟 ملاحظات مهمة

#### ✅ نقاط قوة المعمارية الحالية (للمنظور الـ mobile):
1. **REST API standard** — أي تكنولوجي موبايل يقدر يكلمه
2. **Supabase ecosystem** — SDKs ممتازة لكل المنصات
3. **JWT Auth** — مفيش session/cookie مشاكل
4. **PostgreSQL RPCs** — البزنس لوجيك في الـ DB، فيتنفذ نفس النتيجة سواء طلبه ويب أو موبايل
5. **CORS مظبوط** — بس محتاج تعديل بسيط للموبايل origins (في الـ dev)
6. **HTTPS + Security headers** — production-ready

#### ⚠️ نقاط احتياج تحسين:
1. **مفيش API tests automated** — قبل الموبايل لازم نـ test كل endpoint
2. **Error responses غير موحدة** — بعض الـ endpoints بترجع `{error: ...}` وبعضها `{message: ...}`
3. **Rate limiting موجود بس مش documented**
4. **مفيش audit log للموبايل-specific events**

#### 🚫 ما يجبش نعمله:
- ❌ نشيل Flask ونحط FastAPI — وقت ضايع
- ❌ نقسم `app.py` لملفات كتير — قرار design للمشروع
- ❌ نضيف Docker microservices — over-engineering
- ❌ نعمل GraphQL — REST كفاية تماماً
- ❌ نـ refactor الـ frontend templates — الويب شغال

---

### 📚 References

- **Web app live:** [al-saeb-crm.online](https://al-saeb-crm.online)
- **GitHub repo:** [github.com/heshamhussin961-design/gamified-crm](https://github.com/heshamhussin961-design/gamified-crm)
- **Supabase Flutter SDK:** [supabase.com/docs/reference/dart](https://supabase.com/docs/reference/dart)
- **Flutter Docs:** [docs.flutter.dev](https://docs.flutter.dev)
- **APNs Setup:** [developer.apple.com/documentation/usernotifications](https://developer.apple.com/documentation/usernotifications)
- **FCM Setup:** [firebase.google.com/docs/cloud-messaging](https://firebase.google.com/docs/cloud-messaging)

---

### 📞 الخطوات القادمة الفورية

1. **اقرأ المستند ده كامل** ✅
2. **قرر**: Flutter أم Native (Swift + Kotlin)?
3. **ابدأ Phase 0** (الـ backend prep) — حتى لو الموبايل dev مش جاهز
4. **افتح Apple + Google Developer accounts** (بياخدوا أيام للموافقة)
5. **شارك المستند ده** مع الـ moblie developer قبل ما يبدأ

---

**📝 ملاحظة من Claude:**
الـ codebase الحالي **مش متبع Clean Architecture** بشكل صريح، وده **قرار مقصود** يخدم الـ web app كـ MVP سريع. **لكن** ده مش مشكلة للموبايل ابليكيشن، لأن الموبايل بيكلم HTTP API فقط — مش بيشوف الكود الـ Python الداخلي. اللي يفيد الموبايل هو **API contract documentation** (Swagger) و **versioning**، مش refactor الكود.

---

*— End of Document —*

---

# AlSaeb Pixxi Clone Guide

> *المصدر: `docs/ALSAEB_PIXXI_CLONE_GUIDE.md`*

## 🎨 AlSaeb CRM - دليل تقليد Pixxi الكامل (UI/UX)

> الهدف: تحويل AlSaeb ليكون نسخة مطابقة من Pixxi في التقسيمة والشكل
> المرجع: pixxicrm.com - الشركة عندها +٣٠٠ عميل في دبي
> آخر تحديث: مايو ٢٠٢٦

---

## 🎨 الـ Design System (الـ UI الكامل)

### 🎨 الألوان (Color Palette)

Pixxi بيستخدم ألوان نظيفة وهادية. اللون الأساسي **أزرق غامق**:

```css
/* الألوان الأساسية */
--primary: #1E3A8A;          /* أزرق غامق - الـ Header والـ Sidebar */
--primary-light: #3B82F6;    /* أزرق فاتح - الأزرار */
--primary-hover: #1D4ED8;    /* hover state */

/* الخلفية */
--bg-main: #F9FAFB;          /* رمادي فاتح جداً - خلفية الصفحة */
--bg-card: #FFFFFF;          /* أبيض - الكروت */
--bg-hover: #F3F4F6;         /* hover للصفوف */

/* النصوص */
--text-primary: #111827;     /* أسود غامق - العناوين */
--text-secondary: #6B7280;   /* رمادي - النصوص الثانوية */
--text-muted: #9CA3AF;       /* رمادي فاتح - placeholder */

/* الحدود */
--border: #E5E7EB;           /* رمادي فاتح للحدود */
--border-focus: #3B82F6;     /* للـ inputs المختارة */

/* الحالات */
--success: #10B981;          /* أخضر - النجاح */
--warning: #F59E0B;          /* أصفر - التحذير */
--danger: #EF4444;           /* أحمر - الخطأ */
--info: #3B82F6;             /* أزرق - معلومات */

/* Status Colors للـ Leads */
--status-new: #3B82F6;       /* جديد */
--status-contacted: #8B5CF6; /* تم التواصل */
--status-interested: #F59E0B;/* مهتم */
--status-meeting: #10B981;   /* اجتماع */
--status-won: #059669;       /* فاز */
--status-lost: #DC2626;      /* خسارة */
```

### 🔤 الـ Typography

```css
/* الخط الأساسي */
font-family: 'Inter', 'Cairo', 'Tajawal', sans-serif;

/* الأحجام */
--text-xs: 11px;     /* labels صغيرة */
--text-sm: 13px;     /* النصوص الثانوية */
--text-base: 14px;   /* النص الأساسي */
--text-lg: 16px;     /* العناوين الفرعية */
--text-xl: 18px;     /* عناوين الأقسام */
--text-2xl: 24px;    /* عناوين الصفحات */
--text-3xl: 30px;    /* العناوين الكبيرة */

/* الأوزان */
--font-normal: 400;
--font-medium: 500;
--font-semibold: 600;
--font-bold: 700;
```

### 📏 الـ Spacing

```css
/* مسافات منتظمة */
--space-1: 4px;
--space-2: 8px;
--space-3: 12px;
--space-4: 16px;
--space-5: 20px;
--space-6: 24px;
--space-8: 32px;
--space-10: 40px;
--space-12: 48px;
--space-16: 64px;
```

### 🔲 الـ Shadows

```css
--shadow-sm: 0 1px 2px rgba(0,0,0,0.05);
--shadow-md: 0 4px 6px -1px rgba(0,0,0,0.1), 0 2px 4px -1px rgba(0,0,0,0.06);
--shadow-lg: 0 10px 15px -3px rgba(0,0,0,0.1), 0 4px 6px -2px rgba(0,0,0,0.05);
--shadow-xl: 0 20px 25px -5px rgba(0,0,0,0.1), 0 10px 10px -5px rgba(0,0,0,0.04);
```

### 🔘 الـ Border Radius

```css
--radius-sm: 4px;     /* buttons صغيرة */
--radius-md: 6px;     /* inputs */
--radius-lg: 8px;     /* cards */
--radius-xl: 12px;    /* large cards */
--radius-full: 9999px;/* pills, avatars */
```

---

## 🏗️ الـ Layout (الهيكل العام)

### 📐 الهيكل الكامل (Desktop)

```
┌──────────────────────────────────────────────────────────────────┐
│                          TOP BAR (60px)                          │
│  Logo │ Search 🔍              │  🔔 12 │ 👤 Profile           │
├──────┬───────────────────────────────────────────────────────────┤
│      │                                                            │
│ SIDE │                                                            │
│ BAR  │              MAIN CONTENT AREA                             │
│      │              (Padding: 24px)                               │
│ 250px│                                                            │
│      │                                                            │
│      │                                                            │
└──────┴───────────────────────────────────────────────────────────┘
```

### 📐 الهيكل (Mobile)

```
┌──────────────────────────┐
│       TOP BAR            │
│   ☰  Logo    🔔  👤     │
├──────────────────────────┤
│                          │
│      MAIN CONTENT        │
│                          │
│                          │
├──────────────────────────┤
│   🏠  📋  ➕  📅  👤    │  ← Bottom Tab Bar
└──────────────────────────┘
```

---

## 📐 الـ Sidebar (القائمة الجانبية) - بالتفصيل

### التصميم الكامل

```
┌────────────────────────┐
│                        │
│   🏢 AlSaeb CRM        │  ← Logo + اسم الشركة
│                        │
├────────────────────────┤
│                        │
│  📊  Dashboard         │  ← Active state: bg أزرق
│  ─────────────────     │
│                        │
│  MAIN                  │  ← Section label
│  👥  Leads        12   │  ← مع badge للعدد
│  🏢  Listings          │
│  👤  Owners            │
│  🏗️  Off-Plan          │
│  💰  Transactions      │
│                        │
│  TOOLS                 │
│  🗺️  Map View          │
│  📅  Calendar     3    │  ← اليوم 3 events
│  📈  KPI Insights      │
│  ✅  Approvals    5    │
│                        │
│  AUTOMATION            │
│  🔄  Lead Rotation     │
│  ⚙️  Custom Fields     │
│  🔗  Workflow          │
│                        │
│  ──────────────        │
│  🎮  Game Mode         │  ← منفصل تماماً
│                        │
├────────────────────────┤
│                        │
│  ⚙️  Settings          │  ← في الأسفل
│  🚪  Logout            │
│                        │
└────────────────────────┘
```

### ✨ تفاصيل الـ Sidebar

#### المواصفات:
- **العرض:** ٢٥٠px ثابت (يطوي لـ ٧٠px على الموبايل)
- **اللون:** أبيض مع border رمادي فاتح يمين
- **الـ items:** ٤٠px height + padding ١٢px

#### الـ States:
- **Default:** نص رمادي + ايقونة رمادية
- **Hover:** خلفية رمادي فاتح جداً
- **Active:** خلفية أزرق فاتح + نص أزرق غامق + شريط أزرق على اليمين

#### Section Labels:
```css
.sidebar-section-label {
  font-size: 11px;
  font-weight: 600;
  color: #9CA3AF;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  padding: 8px 16px 4px;
}
```

#### Item Style:
```css
.sidebar-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 16px;
  border-radius: 8px;
  margin: 2px 8px;
  font-size: 14px;
  color: #6B7280;
}

.sidebar-item.active {
  background: #EFF6FF;
  color: #1D4ED8;
  font-weight: 600;
  border-right: 3px solid #1D4ED8;
}

.sidebar-item .badge {
  margin-right: auto;
  background: #DBEAFE;
  color: #1E40AF;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 11px;
  font-weight: 600;
}
```

---

## 🔝 الـ Top Bar

### التصميم

```
┌─────────────────────────────────────────────────────────────────┐
│                                                                 │
│  ☰   🔍 Search leads, listings, owners...    🔔 12   👤 ▼     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### التفاصيل:

#### Search Bar (مهم جداً في Pixxi):
- **العرض:** ٤٠٠px في الوسط
- **placeholder:** "Search leads, listings, owners..."
- **Icon:** 🔍 يسار
- **Behavior:** 
  - يفتح dropdown مع نتائج فوراً
  - يقسم النتائج: Leads / Listings / Owners
  - Keyboard shortcut: `Cmd/Ctrl + K`

#### Notifications Bell:
- ايقونة جرس مع red dot لو فيه جديد
- يفتح dropdown بـ آخر ١٠ إشعارات
- "Mark all as read" زرار في الأعلى

#### User Menu:
- Avatar + اسم + arrow down
- يفتح dropdown فيه:
  - My Profile
  - Settings
  - Help
  - Sign Out

---

## 📊 الـ Dashboard الرئيسي

### التصميم

```
┌──────────────────────────────────────────────────────────────┐
│                                                              │
│  Good morning, Ahmed 👋                       This week ▼   │
│  Here's what's happening with your business today.          │
│                                                              │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐      │
│  │   123    │ │   45     │ │   12     │ │  $250K   │      │
│  │  Leads   │ │ Listings │ │  Deals   │ │ Revenue  │      │
│  │  +12% ↑  │ │  +3% ↑   │ │  +5 new  │ │  +18% ↑  │      │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘      │
│                                                              │
│  ┌──────────────────────────┐ ┌───────────────────────┐    │
│  │                          │ │                       │    │
│  │   Sales Pipeline         │ │  Recent Activity      │    │
│  │   [Chart hier]           │ │  [Activity list]      │    │
│  │                          │ │                       │    │
│  └──────────────────────────┘ └───────────────────────┘    │
│                                                              │
│  ┌──────────────────────────────────────────────────┐      │
│  │  Top Performers This Month                       │      │
│  │  [Leaderboard table]                              │      │
│  └──────────────────────────────────────────────────┘      │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

### مكونات الـ Dashboard:

#### ١. KPI Cards (٤ كروت في صف)
```
┌─────────────────┐
│  ICON           │
│                 │
│  123            │  ← رقم كبير bold
│  Total Leads    │  ← label صغير
│                 │
│  +12% ↑         │  ← change indicator
└─────────────────┘
```

#### ٢. Charts:
- استخدم **Chart.js** أو **ApexCharts**
- ألوان متناسقة مع الـ palette
- Animations خفيفة عند التحميل

#### ٣. Activity Feed:
```
👤 Ahmed قام بإغلاق صفقة - Marina Tower    منذ ٥ دقائق
📞 Sara اتصلت بـ Mohammed Ali             منذ ١٥ دقيقة
🏢 New listing added: Downtown Apartment   منذ ٣٠ دقيقة
```

---

## 👥 صفحة الـ Leads (الأهم)

### التصميم الكامل

```
┌──────────────────────────────────────────────────────────────┐
│  Leads Management                            + New Lead       │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  Tabs: [All Leads] [My Leads] [Hot Leads] [Cold]           │
│                                                              │
│  🔍 Search...    [Filter ▼] [Source ▼] [Status ▼] [More ▼]│
│                                                              │
│  View: [📋 List] [📊 Kanban] [📅 Calendar]                │
│                                                              │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ☐ │ Name        │ Phone      │ Source   │ Status │ Agent │
│  ──┼─────────────┼────────────┼──────────┼────────┼───────│
│  ☐ │ Ahmed Ali   │ +971501... │ Bayut    │ 🟢 New │ Sara  │
│  ☐ │ Mohammed K. │ +971502... │ PF       │ 🟡 Hot │ John  │
│  ☐ │ Fatima H.   │ +971503... │ Website  │ 🟢 New │ -     │
│                                                              │
│  Showing 1-20 of 123              ← Previous  Next →        │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

### الـ Kanban View (مهم جداً):

```
┌─────────┬─────────┬─────────┬─────────┬─────────┬─────────┐
│   NEW   │CONTACTED│INTERESTED│ MEETING │  WON    │  LOST   │
│  (45)   │  (32)   │  (18)   │  (12)   │   (5)   │   (8)   │
├─────────┼─────────┼─────────┼─────────┼─────────┼─────────┤
│         │         │         │         │         │         │
│ ┌─────┐ │ ┌─────┐ │ ┌─────┐ │ ┌─────┐ │ ┌─────┐ │ ┌─────┐ │
│ │ Card│ │ │ Card│ │ │ Card│ │ │ Card│ │ │ Card│ │ │ Card│ │
│ └─────┘ │ └─────┘ │ └─────┘ │ └─────┘ │ └─────┘ │ └─────┘ │
│         │         │         │         │         │         │
│ ┌─────┐ │ ┌─────┐ │         │         │         │         │
│ │ Card│ │ │ Card│ │         │         │         │         │
│ └─────┘ │ └─────┘ │         │         │         │         │
│         │         │         │         │         │         │
└─────────┴─────────┴─────────┴─────────┴─────────┴─────────┘
```

#### Drag & Drop:
- اسحب الـ card من column لـ column
- بيتحدث الحالة تلقائي

#### الـ Card Design:
```
┌──────────────────────────┐
│  👤 Ahmed Ali        ⋮  │
│  📱 +971 50 123 4567    │
│  💼 Looking for villa   │
│                          │
│  🏷️ Bayut · $2M-$3M     │
│                          │
│  👤 Sara M.    🕐 2h    │
└──────────────────────────┘
```

---

## 📝 صفحة الـ Lead Profile

### التصميم الكامل (٣ أعمدة)

```
┌──────────────────────────────────────────────────────────────┐
│                                                              │
│  ← Back to Leads          Ahmed Ali             ✏️ Edit     │
│                                                              │
├──────────────┬──────────────────────────┬───────────────────┤
│              │                          │                   │
│   PROFILE    │   ACTIVITY TIMELINE      │  QUICK ACTIONS    │
│              │                          │                   │
│   👤         │   📅 Today               │  📞 Call          │
│              │                          │  💬 WhatsApp      │
│   Ahmed Ali  │   ✅ Meeting scheduled   │  📧 Email         │
│   +971501... │      Mar 25, 3:00 PM     │  📅 Meeting       │
│   ahmed@...  │                          │                   │
│              │   📞 Call - 5 min        │  ─────────────    │
│   Bayut      │      Discussed budget    │                   │
│   $2M-$3M    │      ✏️ Add note         │  INTERESTED IN    │
│              │                          │                   │
│   ─────────  │   📅 Yesterday           │  🏢 Villa         │
│              │                          │  📍 Dubai Marina  │
│   FIELDS     │   💬 WhatsApp sent       │  🛏️ 4 bedrooms    │
│              │      "Hi Ahmed..."        │  💰 $2M - $3M     │
│   Source:    │                          │                   │
│   Bayut      │   ─────────────────       │  ─────────────    │
│              │                          │                   │
│   Assigned:  │   + Add Activity         │  RELATED LISTINGS │
│   Sara M.    │                          │                   │
│              │                          │  [3 listings]     │
│   Created:   │                          │                   │
│   Mar 20     │                          │  ─────────────    │
│              │                          │                   │
│   ─────────  │                          │  DOCUMENTS        │
│              │                          │                   │
│   TAGS       │                          │  📄 ID Copy.pdf   │
│              │                          │  📄 Passport.pdf  │
│   [Hot]      │                          │                   │
│   [Villa]    │                          │  ⬆️ Upload        │
│              │                          │                   │
└──────────────┴──────────────────────────┴───────────────────┘
```

---

## 🏢 صفحة الـ Listings

### التصميم - Grid View

```
┌──────────────────────────────────────────────────────────────┐
│  Listings                              + New Listing          │
├──────────────────────────────────────────────────────────────┤
│  🔍 Search...   [Type ▼] [Status ▼] [Price ▼] [More ▼]     │
│                                                              │
│  View: [▦ Grid] [📋 List] [🗺️ Map]                          │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐           │
│  │             │ │             │ │             │           │
│  │  [IMAGE]    │ │  [IMAGE]    │ │  [IMAGE]    │           │
│  │             │ │             │ │             │           │
│  │  ─────────  │ │  ─────────  │ │  ─────────  │           │
│  │  Villa Maya │ │  Apartment  │ │  Penthouse  │           │
│  │  Marina     │ │  Downtown   │ │  JBR        │           │
│  │  $2.5M      │ │  $850K      │ │  $5.2M      │           │
│  │  🛏️ 4  🛁 5│ │  🛏️ 2  🛁 2│ │  🛏️ 5  🛁 6│           │
│  │             │ │             │ │             │           │
│  │  🟢 Active  │ │  🟡 Rented  │ │  🟢 Active  │           │
│  └─────────────┘ └─────────────┘ └─────────────┘           │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

### Listing Card:

```
┌─────────────────────────┐
│                         │
│   [PROPERTY IMAGE]      │  ← 16:10 ratio
│   [⭐ Save] [Share]     │  ← في الكورنر
│                         │
├─────────────────────────┤
│  $2,500,000             │  ← السعر bold كبير
│  Villa for Sale         │  ← النوع
│  Dubai Marina           │  ← الموقع
│                         │
│  🛏️ 4    🛁 5    📐 4500│  ← السمات
│                         │
│  🟢 Active              │  ← الحالة
│                         │
│  ⋮ Actions              │
└─────────────────────────┘
```

---

## 💰 صفحة الـ Transactions

### التصميم

```
┌──────────────────────────────────────────────────────────────┐
│  Transactions                          + New Transaction      │
├──────────────────────────────────────────────────────────────┤
│  Total Volume: $12.5M  │  Commissions: $625K  │  Deals: 45  │
├──────────────────────────────────────────────────────────────┤
│  Status: [All] [Pending] [Approved] [Closed] [Cancelled]    │
│                                                              │
│  ┌────────────────────────────────────────────────────┐    │
│  │ #1234 │ Villa Marina │ Ahmed → Mohammed │ $2.5M    │    │
│  │       │ Buyer: Sara  │ Commission: $125K│ 🟢 Done  │    │
│  ├────────────────────────────────────────────────────┤    │
│  │ #1235 │ Apartment    │ Pending Approval │ $850K   │    │
│  │       │ Buyer: Fatima│ Commission: $42K │ 🟡 Hold │    │
│  └────────────────────────────────────────────────────┘    │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

---

## 🎨 الـ Components الجاهزة

### ١. Button

```css
.btn-primary {
  background: #1D4ED8;
  color: white;
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 14px;
  font-weight: 500;
  transition: all 0.2s;
}

.btn-primary:hover {
  background: #1E40AF;
  transform: translateY(-1px);
  box-shadow: 0 4px 8px rgba(29, 78, 216, 0.2);
}

.btn-secondary {
  background: white;
  color: #374151;
  border: 1px solid #E5E7EB;
  /* باقي نفس الأول */
}

.btn-danger {
  background: #EF4444;
  color: white;
}
```

### ٢. Input

```css
.input {
  width: 100%;
  padding: 10px 14px;
  border: 1px solid #E5E7EB;
  border-radius: 6px;
  font-size: 14px;
  transition: border-color 0.2s;
}

.input:focus {
  outline: none;
  border-color: #3B82F6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.1);
}
```

### ٣. Card

```css
.card {
  background: white;
  border-radius: 12px;
  border: 1px solid #E5E7EB;
  padding: 20px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.05);
  transition: all 0.2s;
}

.card:hover {
  box-shadow: 0 4px 12px rgba(0,0,0,0.08);
  transform: translateY(-2px);
}
```

### ٤. Badge (Status Pills)

```css
.badge {
  display: inline-flex;
  align-items: center;
  padding: 2px 10px;
  border-radius: 12px;
  font-size: 11px;
  font-weight: 600;
}

.badge-success { background: #D1FAE5; color: #065F46; }
.badge-warning { background: #FEF3C7; color: #92400E; }
.badge-danger { background: #FEE2E2; color: #991B1B; }
.badge-info { background: #DBEAFE; color: #1E40AF; }
```

### ٥. Table

```css
.table {
  width: 100%;
  background: white;
  border-radius: 12px;
  overflow: hidden;
}

.table th {
  background: #F9FAFB;
  padding: 12px 16px;
  text-align: right;
  font-size: 12px;
  font-weight: 600;
  color: #6B7280;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.table td {
  padding: 16px;
  border-top: 1px solid #F3F4F6;
  font-size: 14px;
  color: #111827;
}

.table tr:hover {
  background: #F9FAFB;
}
```

---

## 🎯 المبادئ الأساسية لتحقيق "الإحساس بـ Pixxi"

### ١. الـ "Spacing" (المسافات)
- **مسافات كبيرة** بين العناصر (مش زحمة)
- Padding ٢٤px على الأقل في الكروت
- Spacing ١٦px بين الأقسام

### ٢. الـ "Cleanliness" (النظافة)
- **ابتعد عن الألوان الكتيرة** (max ٣ ألوان في الصفحة)
- خلفية رمادية فاتحة + كروت بيضاء = شكل نظيف
- استخدم الأبيض كـ "negative space"

### ٣. الـ "Hierarchy" (الترتيب البصري)
- العناوين **bold وأكبر**
- النصوص الثانوية **رمادية وأصغر**
- الأرقام المهمة **كبيرة جداً**

### ٤. الـ "Consistency" (الاتساق)
- نفس الـ button style في كل النظام
- نفس الـ card design
- نفس الـ icons (Heroicons أو Lucide)

### ٥. الـ "Speed" (السرعة)
- Loading states واضحة (skeleton screens)
- Animations سريعة (٢٠٠ms max)
- Optimistic UI (الاكشن يبان قبل ما السيرفر يرد)

---

## 💬 برومبت كامل لـ Claude Code

```markdown
# مهمة: تحويل AlSaeb CRM لتقليد Pixxi بالكامل (UI/UX)

## قبل ما تبدأ - مهم!
1. اقرأ templates/admin.html كامل (ده اللوحة الموحّدة لكل الأدوار — مفيش agent.html)
2. اقرأ static/i18n.js و static/i18n_extra.js
3. قولي إيه الحاجات اللي محتاجة تتغير

## الفلسفة العامة
Pixxi معروف بـ:
- بساطة + نظافة
- spacing كبير
- ألوان قليلة (أزرق + رمادي + أبيض)
- سرعة في التحميل
- نفس الـ design في كل صفحة

## Phase 1: Foundation (يوم واحد)

### 1.1 الألوان
استبدل كل الألوان الحالية بالـ palette ده:
- Primary: #1D4ED8 (أزرق)
- Background: #F9FAFB
- Card: #FFFFFF
- Text: #111827
- Border: #E5E7EB

### 1.2 الـ Typography
- خط: Inter (للإنجليزي) + Cairo (للعربي)
- استخدم النظام الموحد:
  - 11px (xs)
  - 13px (sm)
  - 14px (base)
  - 16px (lg)
  - 18px (xl)
  - 24px (2xl)

### 1.3 الـ Spacing
- استخدم نظام 4px (4, 8, 12, 16, 24, 32, 48, 64)
- كل كارد padding 20-24px
- كل قسم margin-bottom 24px

## Phase 2: Layout (يوم واحد)

### 2.1 الـ Sidebar
أعد تصميم الـ sidebar بالكامل:
- عرض 250px
- خلفية بيضاء
- 3 sections:
  - MAIN (Leads, Listings, Owners, Off-Plan, Transactions)
  - TOOLS (Map, Calendar, KPI, Approvals)
  - AUTOMATION (Lead Rotation, Custom Fields, Workflow)
- الـ Gamification في item منفصل تحت كل ده "Game Mode"

### 2.2 الـ Top Bar
- height: 60px
- خلفية بيضاء + border-bottom
- Search bar كبير في الوسط (400px)
- Notifications bell + User menu يمين

### 2.3 الـ Main Content
- padding: 24px
- max-width: 1400px
- خلفية #F9FAFB

## Phase 3: Pages (3 أيام)

### 3.1 Dashboard
- 4 KPI cards في صف
- Sales pipeline chart
- Recent activity sidebar
- Top performers table

### 3.2 Leads Page
- 3 views: List, Kanban, Calendar
- Kanban بـ drag & drop
- Filters في bar علوي
- Search بـ instant results
- Each lead row: avatar, name, phone, source, status, agent

### 3.3 Lead Profile (3 columns)
- Column 1 (300px): Profile info + Fields + Tags
- Column 2 (flex): Activity timeline
- Column 3 (300px): Quick actions + Related items

### 3.4 Listings Page
- Grid view (default): 3 columns
- List view: table
- Map view: full screen
- Card design زي العقارات في بورتالز

### 3.5 Transactions Page
- Stats bar في الأعلى
- Table مع status filters
- Approval workflow visible

## Phase 4: Components (يوم واحد)

اعمل components موحدة وأعد استخدامها:
- Button (primary, secondary, danger)
- Input (text, select, date)
- Card
- Badge
- Table
- Modal
- Toast
- Dropdown

## Phase 5: Gamification Separation (يوم واحد)

افصل كل عناصر اللعب في tab منفصل:
- نقل XP, Coins, Badges, Quests, Leaderboard
- في الـ CRM الأساسي:
  - فقط XP badge صغير في الكورنر
  - لما اللاعب يكسب نقاط → toast notification صغير
  - مفيش confetti أو ألعاب وسط الشغل

## ملاحظات مهمة

### Don't:
- ❌ متشيلش أي feature موجودة
- ❌ متغيرش الـ APIs
- ❌ متغيرش الـ DB schema
- ❌ متضيفش features جديدة (بس rebrand)

### Do:
- ✅ احفظ كل feature موجودة
- ✅ غير الـ UI فقط
- ✅ خلي الشكل nettle ومريح
- ✅ test على mobile + desktop
- ✅ commit بعد كل phase

## النتيجة المطلوبة
بعد ما تخلص، النظام لازم يحس:
- نظيف زي Pixxi
- منظم زي Pixxi
- سهل التنقل زي Pixxi
- لكن **مع الـ Gamification في tab منفصل**

## بعد كل Phase
قولي:
1. إيه عملت
2. screenshot قبل/بعد
3. هل في مشاكل
```

---

## 📚 مصادر للإلهام

### مواقع شبيهة بـ Pixxi:
- **pixxicrm.com** - المرجع الرسمي
- **bayut.com** - للـ listings design
- **propertyfinder.ae** - للـ search UX
- **dubizzle.com** - للـ filters

### مكتبات UI جاهزة (ممكن تستخدم منها):
- **shadcn/ui** (للـ React) - مجاني
- **Tailwind UI** - مدفوع لكن جودة عالية
- **Radix UI** - components مجانية

### الـ Icons:
- **Heroicons** (heroicons.com) - مجاني
- **Lucide** (lucide.dev) - مجاني
- **Phosphor Icons** - مجاني

---

## 📋 Checklist للتسليم

### التصميم العام
- [ ] الألوان مطابقة للـ palette
- [ ] الخط Inter + Cairo
- [ ] الـ spacing موحد
- [ ] الـ shadows لطيفة (مش قوية)

### الـ Sidebar
- [ ] منظم في 3 sections
- [ ] Active state واضح
- [ ] Badges للأعداد
- [ ] Gamification منفصل

### الـ Top Bar
- [ ] Search bar كبير
- [ ] Notifications يشتغل
- [ ] User menu يفتح

### الـ Pages
- [ ] Dashboard فيه 4 KPIs + charts
- [ ] Leads فيه 3 views
- [ ] Lead Profile 3 columns
- [ ] Listings grid + map
- [ ] Transactions table

### الـ Components
- [ ] Buttons موحدة
- [ ] Inputs موحدة
- [ ] Cards موحدة
- [ ] Modals تفتح smoothly

### الـ Performance
- [ ] Loading states (skeletons)
- [ ] Animations سريعة
- [ ] No lag
- [ ] Mobile responsive

### الـ Gamification
- [ ] منفصل في tab خاص
- [ ] في الـ CRM فقط badge صغير
- [ ] الـ notifications subtle
- [ ] مفيش confetti في وسط الشغل

---

*آخر تحديث: مايو ٢٠٢٦*
*المرجع: pixxicrm.com*
*الهدف: AlSaeb يحس Pixxi 100%*

---

# Pixxi Structure Guide

> *المصدر: `docs/PIXXI_STRUCTURE_GUIDE.md`*

## 🏢 تقسيمة Pixxi CRM - دليل البناء لـ AlSaeb

> الهدف: إعادة هيكلة AlSaeb CRM ليكون بنفس تقسيمة Pixxi (المعيار في سوق الإمارات العقاري)
> المرجع: pixxicrm.com - الشركة عندها +٣٠٠ عميل في دبي
> آخر تحديث: مايو ٢٠٢٦

---

### 📋 الهيكل العام (Pixxi Style)

Pixxi مقسوم لـ **٣ أقسام رئيسية في الـ Sidebar**:

```
┌─────────────────────────────────────────┐
│  AlSaeb CRM                             │
├─────────────────────────────────────────┤
│                                         │
│  📊 FEATURES (الميزات الأساسية)         │
│  💼 SOLUTIONS (الحلول حسب القسم)        │
│  🔌 INTEGRATIONS (التكاملات)            │
│                                         │
└─────────────────────────────────────────┘
```

---

## 📊 القسم الأول: FEATURES (الميزات الأساسية)

ده القلب الرئيسي للنظام. ١٢ ميزة رئيسية:

### ١. 👥 Leads Management (إدارة الليدز)
**الهدف:** Capture, qualify, and assign leads

#### الـ Sub-sections:
- قائمة الليدز (List view)
- Kanban view (حسب الحالة)
- Filters متقدمة
- Bulk Actions
- Search متطور
- Lead Profile كامل

#### المميزات الأساسية:
- استقبال ليدز من كل المصادر تلقائي
- توزيع ذكي على الموظفين
- تتبع كل تفاعل مع الليد
- ملاحظات + Activity Log
- ربط بالعقارات

---

### ٢. 🏢 Listings Management (إدارة العقارات)
**الهدف:** Publish, update, and monitor listings

#### الـ Sub-sections:
- كل العقارات (Grid + List views)
- إضافة عقار جديد
- نشر على البورتالز (Bayut, Property Finder, Dubizzle)
- إدارة الصور والفيديوهات
- VR Tours (اختياري)

#### المميزات الأساسية:
- Validation تلقائي قبل النشر
- مزامنة مع portals
- تتبع المشاهدات والتفاعلات
- ربط بالمالك (Owner)
- ربط بالليدز المهتمة

---

### ٣. 👤 Owners Management (إدارة الملاك)
**الهدف:** Store owner details, manage relationships

#### الـ Sub-sections:
- قاعدة بيانات الملاك
- إضافة مالك جديد
- ملف المالك الكامل
- عقاراته
- تاريخ التعاملات

#### المميزات الأساسية:
- بيانات المالك كاملة (اسم، موبايل، هوية، جنسية)
- ملف اتصالات (مكالمات، رسائل)
- المستندات (Title Deed، Power of Attorney)
- العقارات المملوكة
- العمولات المستحقة

---

### ٤. 🏗️ Off-Plan Projects (المشاريع تحت الإنشاء)
**الهدف:** Track upcoming developments and sales

#### الـ Sub-sections:
- كل المشاريع
- إضافة مشروع جديد
- خطة الدفع (Payment Plan)
- Floor Plans
- وحدات المشروع

#### المميزات الأساسية:
- تتبع مراحل البناء
- خطط دفع تفاعلية
- حجوزات الوحدات
- ربط بالمطور (Developer)
- Brochures + PDFs

---

### ٥. 💰 Transactions & Commissions (العمليات والعمولات)
**الهدف:** Track deals, calculate payouts instantly

#### الـ Sub-sections:
- كل العمليات (Transactions)
- إنشاء عملية جديدة
- موافقات الإدارة
- حساب العمولات تلقائي
- تقارير مالية

#### المميزات الأساسية:
- ٤ تابات في كل عملية:
  - الأساسيات (Property + Buyer + Amount)
  - تفاصيل العقار
  - الطرف الآخر
  - البروكر
- حساب العمولة auto
- Workflow اعتماد
- ربط بالـ Invoicing

---

### ٦. 🗺️ Map View (عرض الخريطة)
**الهدف:** Visualize listings by location easily

#### الـ Sub-sections:
- خريطة تفاعلية لكل العقارات
- فلترة بالمنطقة، السعر، النوع
- Heatmap للمناطق الأكثر طلباً
- Pin Drop لمواقع الليدز

#### المميزات الأساسية:
- Leaflet/Google Maps integration
- مناطق دبي مفصلة
- Cluster Markers
- Quick Preview للعقار من الخريطة

---

### ٧. 📅 Calendar (التقويم)
**الهدف:** Plan schedules, never miss meetings

#### الـ Sub-sections:
- Day / Week / Month views
- ميتنجات
- Viewings (معاينات)
- Tasks
- Follow-ups

#### المميزات الأساسية:
- مزامنة مع Google Calendar
- تذكيرات تلقائية
- ربط بالليدز والعقارات
- Team Calendar (لو manager)
- Color coding حسب النوع

---

### ٨. 💾 Pixxi Database / Estate Index (قاعدة بيانات السوق)
**الهدف:** Centralized data, always up-to-date

#### الـ Sub-sections:
- معلومات المباني (Buildings DB)
- معلومات المناطق
- متوسط الأسعار
- معدلات الإيجار
- معلومات المطورين

#### المميزات الأساسية:
- بيانات RERA الرسمية
- تحديثات أسبوعية
- مرجعية للوكلاء عند التسعير

---

### ٩. 🗃️ Database Management (إدارة قاعدة البيانات)
**الهدف:** Organize records, keep data clean

#### الـ Sub-sections:
- تنظيف الـ duplicates
- استيراد/تصدير
- النسخ الاحتياطي
- سجل التعديلات
- صلاحيات الوصول

#### المميزات الأساسية:
- Auto-deduplication
- Import from Excel/CSV
- Audit Log كامل
- Data export بـ formats مختلفة

---

### ١٠. ✅ Workflow & Approvals (سير العمل والموافقات)
**الهدف:** Streamline tasks, approve faster daily

#### الـ Sub-sections:
- Pending Approvals
- My Submissions
- Approval History
- Workflow Settings

#### المميزات الأساسية:
- موافقة على Transactions
- موافقة على نشر العقارات
- موافقة على الخصومات
- Multi-level approval
- Notifications للموافقين

---

### ١١. 📈 KPI Insights (مؤشرات الأداء والرؤى)
**الهدف:** Track performance, improve decisions fast

#### الـ Sub-sections:
- Dashboard عام
- أداء الفريق
- أداء الحملات
- تقارير مالية
- Custom Reports

#### المميزات الأساسية:
- ١٢+ مؤشر أداء
- مقارنات شهرية
- Forecasting
- Export لـ PDF/Excel
- Visualization (Charts)

---

### ١٢. ⚙️ Custom Fields (الحقول المخصصة)
**الهدف:** Create custom inquiry fields that match your business needs

#### الـ Sub-sections:
- حقول لليدز
- حقول للعقارات
- حقول للعمليات
- إدارة الحقول

#### المميزات الأساسية:
- إنشاء حقول جديدة
- أنواع: نص، رقم، تاريخ، قائمة، Yes/No
- ربط بالـ filters والـ reports
- إجباري أو اختياري

---

### ١٣. 🔄 Lead Rotation (التدوير التلقائي)
**الهدف:** Real Estate Smart automation

#### الـ Sub-sections:
- قواعد التدوير
- تاريخ التوزيع
- إعدادات الفرق

#### المميزات الأساسية:
- Round Robin
- Random
- حسب الأداء (Performance-based)
- حسب المصدر
- إيقاف موظف من التدوير مؤقتاً

---

## 💼 القسم الثاني: SOLUTIONS (الحلول حسب القسم)

Pixxi بيعمل واجهات مختلفة حسب دور المستخدم. ٦ Solutions:

### ١. 🎯 Management (الإدارة)
**Lead with clarity. Operate with control.**

#### اللي بيشوفه المدير:
- Dashboard عام للشركة
- أداء كل فرع
- أداء كل فريق
- أداء كل موظف
- التوقعات (Forecasts)
- Reports تفصيلية

---

### ٢. 💼 Sales (المبيعات)
**Work smarter, close faster**

#### اللي بيشوفه موظف المبيعات:
- Pipeline الشخصي
- Quick Actions (Call, WhatsApp, Email)
- Today's Tasks
- My Listings
- My Commissions
- Performance Stats

---

### ٣. 📣 Marketing (التسويق)
**Connect campaigns to conversions**

#### اللي بيشوفه فريق التسويق:
- Campaign Manager
- Source Performance (Bayut vs Meta vs Google)
- Cost per Lead
- Conversion Rate per source
- ROI reports
- A/B Testing

---

### ٤. 📋 Admins & Operations (الإدارة والعمليات)
**Streamline tasks, ensure compliance**

#### اللي بيشوفه قسم العمليات:
- Document Management
- Compliance Tracking
- RERA Records
- Audit Trails
- Approval Queues

---

### ٥. 💵 Accounts (الحسابات)
**Transparent. Automated. Accurate.**

#### اللي بيشوفه قسم الحسابات:
- Invoices
- Commissions Tracking
- Payments
- Financial Reports
- Tax Reports (VAT)

---

### ٦. 🔧 IT
**System administration and support**

#### اللي بيشوفه قسم الـ IT:
- User Management
- Permissions
- API Keys
- Webhooks
- System Logs
- Backups

---

## 🔌 القسم الثالث: INTEGRATIONS (التكاملات)

Pixxi بيتكامل مع المنصات الأساسية في السوق:

### بورتالز عقارية
| التكامل | الوصف |
|---------|-------|
| **Property Finder** | نشر العقارات + استقبال الـ inquiries |
| **Bayut** | نشر العقارات + استقبال leads |
| **Dubizzle** | نشر العقارات + استقبال leads |
| **JamesEdition** | للعقارات الفاخرة |

### إعلانات
| التكامل | الوصف |
|---------|-------|
| **Meta Ads** | Facebook + Instagram Lead Ads |
| **Google Ads** | Google Lead Form Ads |
| **TikTok** | TikTok Lead Generation |

### أدوات
| التكامل | الوصف |
|---------|-------|
| **Google Calendar** | مزامنة المواعيد |
| **Zapier** | ربط مع +٥٠٠٠ تطبيق |
| **WhatsApp Business** | الرسائل والمكالمات |

---

## 🎨 الـ UI/UX (الشكل العام)

### Sidebar (القائمة الجانبية)
Pixxi بيستخدم sidebar ثابتة على اليمين (RTL) فيها:

```
┌──────────────────┐
│   🏢 AlSaeb     │  ← Logo
├──────────────────┤
│ 🏠 Home          │
│ 👥 Leads         │
│ 🏢 Listings      │
│ 👤 Owners        │
│ 🏗️ Off-Plan      │
│ 💰 Transactions  │
│ 🗺️ Map           │
│ 📅 Calendar      │
│ 📈 KPI           │
│ ⚙️ Settings      │
└──────────────────┘
```

### Top Bar (الشريط العلوي)
```
┌────────────────────────────────────────┐
│ Search... 🔍   Notifications 🔔  User 👤│
└────────────────────────────────────────┘
```

### Main Content Area
- استخدم Cards بظلال خفيفة
- Spacing مريح (مش زحمة)
- Colors: أبيض/رمادي فاتح + لون primary واحد
- Typography: واضح ومش مزدحم

---

## 🎯 الفرق بين Pixxi و AlSaeb الحالي

### اللي عندك دلوقتي (AlSaeb):
✅ كل الـ features الأساسية موجودة
❌ التقسيمة غير منظمة بطريقة Pixxi
❌ الـ Sidebar مزدحمة
❌ الـ Gamification بتطغى على الـ CRM
❌ مفيش solutions views حسب الدور
❌ الـ Integrations مش ظاهرة بوضوح

### اللي تحتاج تعمله:

#### الأولوية الأولى:
1. **إعادة تنظيم الـ Sidebar** بنفس ترتيب Pixxi (١٢-١٣ feature)
2. **فصل Gamification** في tab منفصل (Game Mode)
3. **عمل Solutions Views** حسب الدور

#### الأولوية الثانية:
4. **توحيد الـ Design Language** (cards، spacing، colors)
5. **بناء Integrations Page** مرئية
6. **تحسين الـ Search** ليبقى عام في كل النظام

#### الأولوية الثالثة:
7. **Owner Management** كقسم منفصل (مش جوا Listings)
8. **Off-Plan Projects** كقسم منفصل
9. **Pixxi Database** equivalent (RERA data)

---

## 📝 خطة التنفيذ المقترحة

### الأسبوع الأول: التقسيمة
- [ ] إعادة هيكلة Sidebar
- [ ] فصل Gamification في tab منفصل
- [ ] ترتيب الـ Features بنفس Pixxi

### الأسبوع الثاني: الـ Solutions
- [ ] Management Solution view
- [ ] Sales Solution view
- [ ] Marketing Solution view

### الأسبوع الثالث: الـ Integrations
- [ ] Integrations page
- [ ] ربط Property Finder / Bayut / Dubizzle
- [ ] Meta Ads + Google Ads tracking

### الأسبوع الرابع: Polish
- [ ] توحيد الـ Design
- [ ] Performance optimization
- [ ] User testing

---

## 💬 برومبت لـ Claude Code

```
# مهمة: إعادة هيكلة AlSaeb CRM بتقسيمة Pixxi

## قبل ما تبدأ
1. اقرأ templates/admin.html كامل (ده اللوحة الموحّدة لكل الأدوار — مفيش agent.html)
2. قولي إيه الـ sections الموجودة دلوقتي

## المطلوب

### Phase 1: Sidebar Restructure
أعد ترتيب الـ sidebar تكون كده بالترتيب:

1. 🏠 Home (Dashboard)
2. 👥 Leads
3. 🏢 Listings
4. 👤 Owners
5. 🏗️ Off-Plan Projects
6. 💰 Transactions
7. 🗺️ Map View
8. 📅 Calendar
9. 📈 KPI Insights
10. ✅ Workflow & Approvals
11. 🔄 Lead Rotation
12. ⚙️ Custom Fields
13. 🎮 Game Mode (separate tab للجيمفيكشن)

### Phase 2: فصل Gamification
- اعمل tab منفصل اسمه "Game Mode"
- نقل لـ هناك: XP, Coins, Badges, Quests, Leaderboard
- في الـ CRM الأساسي اعرض الـ XP/Level بشكل خفيف فقط (corner badge)

### Phase 3: Owners Section
- اعمل قسم منفصل للملاك (مش جوا Listings)
- نفس تصميم الـ Leads بس للملاك

### Phase 4: Polish
- توحيد الـ design (cards, spacing, colors)
- تنظيف الـ visual clutter
- جعل النظام يحس "سلس" زي Pixxi

## ملاحظات
- لا تشيل أي feature موجودة، بس أعد ترتيبها
- حافظ على كل الـ APIs الحالية
- بعد كل phase اعمل git commit
- اختبر بعد كل phase
```

---

*آخر تحديث: مايو ٢٠٢٦*
*المرجع: pixxicrm.com (UAE Real Estate CRM Standard)*

---

# Changelog V3

> *المصدر: `docs/CHANGELOG_V3.md`*

## 🆕 تحديثات AlSaeb CRM — إصلاحات + Gamification V3

> توثيق كامل لكل الشغل الجديد اللي اتعمل في الجلسة دي.
> التاريخ: 2026-05-29

---

### 📋 ملخص سريع

| # | الميزة | الحالة | ملفات |
|---|--------|--------|-------|
| 1 | استيراد ليدز Excel فعلي (`/api/admin/import`) | ✅ مكتمل + اختبارات | `app.py`, `import_leads.py` |
| 2 | استبدال متغيرات القوالب `{{project}}` / `{{phone}}` / `{{agent}}` | ✅ مكتمل + اختبارات | `app.py` |
| 3 | OpenAPI 3.0 + Swagger UI | ✅ مكتمل + اختبارات | `app.py` |
| 4 | نسخ احتياطي Storage متعدد الـ buckets | ✅ مكتمل + اختبارات | `scripts/backup_storage.py` |
| 5 | شجرة Skills | ✅ Backend + RPC + Endpoints + UI + اختبارات | `schema_complete.sql`, `app.py`, `agent.html` |
| 6 | المواسم (Seasons) | ✅ Backend + RPC + Endpoints + اختبارات | `schema_complete.sql`, `app.py` |
| 7 | تبادل العناصر (Trading) | ✅ Backend + RPC + Endpoints + اختبارات | `schema_complete.sql`, `app.py` |
| 8 | توسيع i18n + مترجم الحالات | ✅ مكتمل | `static/i18n.js` |

**التحقق:** 169 اختبار ناجح (132 أصلية + 37 جديدة) · `ruff` نضيف · SQL متحقَّق هيكلياً · JS متحقَّق بـ `node --check`.

---

### 1) استيراد ليدز Excel فعلي

كان الـ endpoint مجرد stub بيرجّع `"Import started"` من غير ما يعمل حاجة. دلوقتي:

- بيحفظ الملف المرفوع مؤقتاً (آمن via `tempfile`)
- بيستخدم نفس منطق `import_leads.py`: `read_excel` → تنظيف الأرقام → كشف كود الدولة → إزالة المكرر
- بيدخل الليدز على Supabase بعميل الـ service key بتاع السيرفر (batch من 50)
- بيرجّع إحصائيات مفصّلة

**Endpoint:**
```
POST /api/admin/import        (Admin فقط)
Content-Type: multipart/form-data
  file: <ملف .xlsx أو .xlsm>
  ad_campaign_id, utm_source, utm_medium, utm_campaign  (اختياري — لربط الليدز بحملة)

Response:
{
  "filename": "...", "parsed": 120, "inserted": 118, "projects": 4,
  "skipped_no_phone": 3, "duplicates_in_file": 9, "batch_errors": []
}
```

**جديد في `import_leads.py`:** دالة `insert_with_client(client, leads, projects, ad_tags=None, quiet=False)` لإعادة الاستخدام من السيرفر (بدل ما تعمل عميل Supabase جديد).

---

### 2) متغيرات القوالب

دالة جديدة `_render_template_vars(text, lead)` بتستبدل:

| المتغير | المصدر |
|---------|--------|
| `{{name}}` | اسم الليد (افتراضي: «عميلنا الكريم») |
| `{{phone}}` | `phone` أو `phone_clean` |
| `{{project}}` | اسم المشروع من جدول `projects` عبر `lead.project_id` (افتراضي: «مشروعنا») |
| `{{agent}}` | اسم الموظف الحالي (افتراضي: «فريق المبيعات») |

> لاحظ: اسم المشروع بيتجاب من قاعدة البيانات **بس لو** `{{project}}` موجود في القالب — عشان نتجنب query زيادة.

---

### 3) OpenAPI / Swagger UI

توثيق API يتولّد تلقائياً من خريطة الـ routes + الـ docstrings — من غير أي dependency جديدة.

```
GET /api/openapi.json     # مواصفة OpenAPI 3.0 لكل الـ endpoints
GET /api/docs             # واجهة Swagger UI تفاعلية (CDN)
```

- بيغطّي كل الـ routes اللي بتبدأ بـ `/api/`
- بيستنتج الـ tags من مسار الـ endpoint، والـ summary من أول سطر docstring
- security scheme: `bearerAuth` (Supabase JWT)
- servers: `/api/v1` (مُوصى به) و `/api` (deprecated)

**مهم لتطبيق الموبايل** — تقدر تعمل client codegen من `/api/openapi.json`.

---

### 4) نسخ احتياطي Storage

`scripts/backup_storage.py` بقى يدعم أكتر من bucket:

```bash
python scripts/backup_storage.py --bucket alsaeb-docs       # bucket واحد
python scripts/backup_storage.py --bucket all               # كل الـ buckets (auto-discover)
python scripts/backup_storage.py --bucket docs,images       # قائمة صريحة
python scripts/backup_storage.py --bucket all --keep 14     # + حذف النسخ الأقدم من 14 يوم
```

- مع أكتر من bucket → أرشيف واحد، كل ملف متسمّى بـ `bucket/path`
- جدولة cron (مثال موجود في رأس الملف): كل يوم 3 صباحاً

---

### 5) 🌳 شجرة Skills

#### الجداول
- `skill_nodes` — كتالوج المهارات: `key`, `name`, `branch` (closer/hunter/social/core), `tier`, `coin_cost`, `xp_required`, `requires_key` (مهارة سابقة مطلوبة), `effect` (JSONB)
- `employee_skills` — مين فتح إيه (unique على employee + skill)

#### نموذج التكلفة
- بتصرف `syb_coins` (تتخصم)
- مشروطة بحد أدنى `xp_required` (عتبة فقط — الـ XP **مايتخصمش** عشان مايبوظش الـ leveling)
- prerequisite اختياري

#### RPC
`unlock_skill(p_employee_id, p_skill_key)` — ذرّي، بيتحقق من: التوفّر، عدم الفتح المسبق، المهارة السابقة، الـ XP، العملات → يخصم ويسجّل في `activity_feed`.

#### Endpoints
```
GET  /api/skills              # كل المهارات + اللي فتحتها + flags (can_unlock / prereq_ok)
POST /api/skills/unlock       { skill_key }
```

#### الواجهة
تبويب جديد «المهارات 🌳» في `agent.html` — بيعرض المهارات مجمّعة بالفروع، مع حالة كل واحدة (مفتوحة / جاهزة للفتح / مقفولة) وزر فتح.

#### بذور جاهزة
7 مهارات مبدئية في 3 فروع (closer / hunter / social) بتتزرع تلقائياً مع الـ schema.

---

### 6) 📅 المواسم (Seasons)

#### الجداول
- `seasons` — `name`, `slug`, `theme`, `starts_at`, `ends_at`, `is_active`, `reward` (JSONB)
- `season_participants` — نقاط كل موظف في الموسم (`season_xp`, `season_coins`)

#### RPC
- `get_active_season()` — يرجّع الموسم النشِط (لو `now()` بين البداية والنهاية)
- `add_season_xp(p_employee_id, p_xp, p_coins)` — upsert ذرّي لنقاط الموسم

#### Endpoints
```
GET  /api/seasons/active      # الموسم النشِط + توب 10 + نقاطي
GET  /api/seasons             # كل المواسم
POST /api/admin/seasons       (Admin)  { name, slug, ends_at, theme?, starts_at?, reward? }
```

---

### 7) 🔁 تبادل العناصر (Trading)

موظف يعرض عنصر مملوك (من `employee_purchases`) على موظف تاني مقابل عملات.

#### الجدول
- `trade_offers` — `from_employee`, `to_employee`, `purchase_id`, `request_coins`, `status` (pending/accepted/declined/cancelled)

#### RPCs (كلها ذرّية مع `FOR UPDATE` لمنع الـ race)
- `create_trade(...)` — يتحقق من ملكية العنصر، عدم انتهائه، وعدم عرضه مرتين
- `accept_trade(...)` — يعيد التحقق، يحوّل العملات (مشتري→بائع) والعنصر (بائع→مشتري) في عملية واحدة
- `respond_trade(..., p_action)` — رفض (المستقبِل) أو إلغاء (المُرسِل)

#### Endpoints
```
GET  /api/trades                    # الواردة + الصادرة
POST /api/trades/create             { to_employee, purchase_id, request_coins }
POST /api/trades/<id>/accept
POST /api/trades/<id>/respond       { action: "decline" | "cancel" }
```

---

### 8) 🌐 i18n

- توسيع القاموس (عربي/إنجليزي) بكل مفاتيح الميزات الجديدة: `skills`, `skill_tree`, `seasons`, `trades`, الفروع، إلخ.
- helper جديد `tStatus(status, lang)` — بيترجم قيم الحالة الجايّة من قاعدة البيانات (مثال: `closed_won` → «فاز 🏆») مع fallback آمن.
- متاح globally: `window.tStatus`.

---

### 🚀 خطوات التفعيل (Deployment)

1. **شغّل الـ schema** على Supabase (idempotent — آمن تعيد تشغيله):
   ```
   schema_complete.sql
   ```
   ده هيضيف جداول ودوال Gamification V3 ويزرع المهارات المبدئية.

2. **(اختياري) أنشئ موسم أول** من لوحة الأدمن أو:
   ```
   POST /api/admin/seasons { "name": "موسم رمضان", "slug": "ramadan-2026", "ends_at": "2026-07-01" }
   ```

3. **جدول النسخ الاحتياطي** (cron):
   ```
   0 3 * * * python scripts/backup_storage.py --bucket all --keep 14
   ```

4. **شوف توثيق الـ API**: افتح `/api/docs`.

---

### ✅ الاختبارات

ملفات اختبار جديدة:
- `tests/test_admin_import.py` — استيراد الليدز (5)
- `tests/test_template_vars.py` — متغيرات القوالب (5)
- `tests/test_openapi.py` — OpenAPI/Swagger (4)
- `tests/test_backup_storage.py` — النسخ الاحتياطي (6)
- `tests/test_gamification_v3.py` — skills/seasons/trading (18)

```bash
pytest          # 169 passed
ruff check .    # All checks passed
```

---

# WhatsApp QR Plan

> *المصدر: `docs/WHATSAPP_QR_PLAN.md`*

## 📱 خطة ربط واتساب بـ QR (متعدد الحسابات) — AlSaeb CRM

> الطريقة: **QR غير رسمي عبر Baileys** (زي واتساب ويب)
> الهدف: ربط أكتر من حساب واتساب، فصلهم في الـ CRM، عرض كل المحادثات، وتحليل كل الشاتات والأرقام أول ما الحساب يتربط.

---

### ⚠️ تحذير لازم تعرفه قبل ما نبدأ

ربط الواتساب بـ QR طريقة **غير رسمية** وبتخالف شروط WhatsApp. المخاطر:

- **خطر حظر الرقم** — خصوصاً مع رسائل آلية كتير أو إرسال جماعي. استخدم رقم مخصّص (مش رقمك الشخصي).
- مكتبة Baileys بتعتمد على بروتوكول واتساب ويب — ممكن يتغير أي وقت ويكسر الربط.
- لازم **سيرفر Node منفصل دايماً شغّال** (الـ gateway) — لو وقف، الربط بيقع.

**مخفّفات الخطر** هنطبّقها: warm-up تدريجي، حدود إرسال (rate limits)، تأخير بشري بين الرسائل، وتعطيل الإرسال الجماعي.

---

### 🏗️ المعمارية العامة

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

### 🗄️ قاعدة البيانات (جداول جديدة)

#### `wa_accounts` — حسابات الواتساب المربوطة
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

#### `wa_chats` — المحادثات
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

#### `wa_messages` — الرسائل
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

### 🔌 الـ Node Gateway (مجلد `gateway/`)

- `package.json`: `@whiskeysockets/baileys`, `express`, `pino`, `qrcode`, `axios`
- `server.js`: Express + إدارة map من `account_id → socket`
- **حفظ الجلسة**: `useMultiFileAuthState` لكل حساب (مجلد) أو في Supabase (للـ multi-instance).
- **المصادقة** بين الـ gateway والـ Flask: هيدر `X-Gateway-Secret`.

#### Endpoints على الـ gateway (بينده عليها الـ Flask)
| Method | Path | الوظيفة |
|--------|------|---------|
| POST | `/accounts/:id/start` | يبدأ جلسة جديدة → يطلّع QR |
| GET | `/accounts/:id/qr` | يرجّع الـ QR الحالي (data URL) + الحالة |
| POST | `/accounts/:id/send` | يبعت رسالة `{to, text \| media}` |
| POST | `/accounts/:id/logout` | يفصل الحساب |
| GET | `/accounts/:id/status` | حالة الاتصال |

#### أحداث الـ gateway (بيبعتها للـ Flask)
- `connection.update` (qr / open / close) → `POST /api/wa/gateway/status`
- `messages.upsert` (رسالة واردة) → `POST /api/wa/gateway/inbound`
- أول `open` للحساب → يسحب قائمة الشاتات + آخر الرسائل → `POST /api/wa/gateway/history` (للتحليل)

---

### 🐍 Flask Endpoints (في `app.py`)

#### للأدمن (واجهة الـ CRM)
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

#### داخلية (الـ gateway بينده عليها — محميّة بـ secret)
| Method | Path | الوظيفة |
|--------|------|---------|
| POST | `/api/wa/gateway/status` | تحديث حالة الحساب + حفظ الـ QR |
| POST | `/api/wa/gateway/inbound` | رسالة واردة → تخزين + توجيه للبوت + رد |
| POST | `/api/wa/gateway/history` | سحب الشاتات والأرقام → تخزين + جدولة تحليل |

---

### 🔍 «تحليل كل الشاتات والأرقام أول ما الحساب يتربط»

1. أول ما الحساب يتربط، الـ gateway يسحب قائمة الشاتات + آخر ~20 رسالة لكل شات.
2. يبعتهم لـ `/api/wa/gateway/history`.
3. الـ Flask:
   - يخزّن كل شات في `wa_chats` وكل رقم كـ **lead** (مع dedupe بالرقم).
   - لكل شات: يشغّل `ai_client.analyze_chat()` (دالة جديدة) → يطلّع `ai_summary` + `ai_score` + الحالة المقترحة.
   - التحليل **في خلفية (background thread / batches)** عشان ميعطّلش.
4. النتيجة بتظهر في الـ CRM: كل رقم بقى lead، وكل محادثة عندها ملخص وتقييم ذكي.

---

### 🤖 ربط البوتات

- الرسائل الواردة من الـ gateway بتعدي على نفس `handle_incoming_message` (مع `account_id` في السياق).
- الرد بيتبعت **عبر الـ gateway** (مش الـ API الرسمي) — هنعمل **provider switch**: كل حساب ليه نوع (`baileys` / `cloud_api`) والإرسال بيروح للمكان الصح.
- كل حساب ممكن يكون ليه بوت مختلف أو نفس البوتات.

---

### 🖥️ واجهة الأدمن (قسم جديد «واتساب»)

- **شبكة الحسابات**: كل حساب كارت فيه الاسم، الرقم، حالة (badge)، وزر ربط. لما يكون `connecting` يظهر **الـ QR للمسح**.
- **اضغط على حساب** → قائمة محادثاته (مع ملخص وتقييم الذكاء لكل واحدة).
- **تبويب «كل المحادثات»** → قائمة موحّدة عبر كل الحسابات.
- **الفصل في الـ CRM**: كل حساب مربوط بفريق؛ الموظف يشوف محادثات حساب فريقه بس.

---

### 🚀 النشر (Deployment)

- `docker-compose.yml`: نضيف خدمة `wa-gateway` (Node) جنب الـ Flask.
- الـ gateway محتاج **volume دائم** لجلسات الحسابات (أو Supabase Storage).
- متغيرات جديدة:
  - على Flask: `WA_GATEWAY_URL`, `WA_GATEWAY_SECRET`
  - على الـ gateway: `FLASK_URL`, `WA_GATEWAY_SECRET`

---

### 📅 مراحل البناء (بالترتيب)

| المرحلة | المحتوى | يتجرّب هنا؟ |
|---------|---------|------------|
| **1. الباك-إند** | جداول `wa_accounts/wa_chats/wa_messages` + endpoints الـ Flask + اختبارات (mocked) | ✅ pytest |
| **2. الـ Gateway** | خدمة Node بـ Baileys: QR، تعدد حسابات، إرسال/استقبال، سحب التاريخ | ❌ محتاج أرقام حقيقية |
| **3. واجهة الأدمن** | قسم واتساب: حسابات + QR + محادثات كل حساب + كل المحادثات | جزئياً (HTML) |
| **4. التحليل** | `analyze_chat()` + وظيفة خلفية تحلّل كل الشاتات عند الربط | ✅ pytest (mocked) |
| **5. ربط البوتات** | provider switch + سياق الحساب في البوت | ✅ pytest |
| **6. النشر** | خدمة gateway في docker-compose + توثيق + checklist تجربة حيّة | — |

---

### ✅ اللي أقدر أعمله هنا vs اللي محتاج تجربة حيّة

**أقدر أبنيه وأختبره (mocked):** كل الباك-إند (جداول، endpoints، تحليل، اختبارات)، كود الـ gateway كامل، واجهة الأدمن، إعداد docker.

**محتاج تجربة حيّة على جهازك (مش هنا):** مسح الـ QR فعلياً بأرقام واتساب حقيقية، والتأكد إن الربط والرسائل شغّالة end-to-end.

---

### 🟢 الخطوة الجاية

لو الخطة دي تمام، أبدأ بـ **المرحلة 1 (الباك-إند + الاختبارات)** لأنها الأساس وأقدر أختبرها بالكامل — وبعدها الـ gateway فالواجهة.

> **تنبيه أخير:** خلّي توقعاتك إن الميزة دي مش هتبقى «جاهزة للتسليم مجرّبة» في الأسبوع ده زي باقي المشروع، لأنها محتاجة تجربة حيّة بأرقام واتساب + سيرفر Node شغّال. الباقي من المشروع جاهز للتسليم.

---

# What's New

> *المصدر: `docs/WHATS_NEW.md`*

## 📋 كل الجديد — AlSaeb CRM

> ملخص كامل بكل اللي **اتضاف** و**اتصلّح** و**اتعدّل** في الدفعة دي.
> الإجمالي: **28 commit** · **24 ملف جديد** · **17 ملف معدّل** · **226 اختبار ناجح** · `ruff` نضيف.
> آخر تحديث: 2026-06-02

---

### ✨ اتضاف (ميزات جديدة)

#### Gamification V3
- **شجرة المهارات (Skills Tree)** — جداول + RPC `unlock_skill` (يصرف عملات بأمان مع prerequisites) + endpoints + واجهة في تطبيق المندوب والماب واللعبة 3D.
- **المواسم (Seasons)** — أحداث محدودة بوقت بـ leaderboard خاص؛ XP الفريق بيترحّل للموسم النشِط تلقائياً.
- **تبادل العناصر (Trading)** — الموظفين يقايضوا عناصر المتجر بعملات (RPCs ذرّية آمنة ضد الـ race).

#### البوتات والذكاء
- **كشف اللغة** — البوت يرد بنفس لغة العميل (عربي/إنجليزي).
- **قراءة صور الـ CV** — سارة (HR) تقرأ صورة/PDF عبر Gemini Vision وتستخرج البيانات.
- **تفريغ الرسائل الصوتية** — أي بوت بيحوّل الـ voice note لنص.
- **إرسال بروشور** — يوسف (مبيعات) يبعت PDF عند التحويل.

#### واتساب-QR متعدد الحسابات (ميزة كاملة جديدة)
- جداول `wa_accounts` / `wa_chats` / `wa_messages`.
- `wa_gateway.py` — عميل للسيرفر، و**سيرفر Node (Baileys)** كامل في مجلد `gateway/`.
- endpoints: ربط حسابات، QR، محادثات كل حساب، كل المحادثات، استقبال/إرسال.
- واجهة أدمن: شبكة حسابات + مسح QR + المحادثات.
- **تحليل كل الشاتات والأرقام تلقائياً** أول ما الحساب يتربط.

#### ميزات CRM
- **OpenAPI / Swagger** على `/api/docs` (180 endpoint موثّق تلقائياً).
- **استيراد ليدز Excel** فعلي عبر `/api/admin/import`.
- **نسخ احتياطي** متعدد الـ buckets (`scripts/backup_storage.py --bucket all`).
- **SMS** (Twilio) للأرقام اللي مش على واتساب.
- **تكامل الإيميل** (SMTP) + سجل المراسلات.
- **Google Calendar** — إنشاء اجتماعات.
- **نظام فواتير** — إنشاء/عرض/حالة + فاتورة HTML للطباعة.

#### الماب واللعبة (تجربة لعبة)
- الماب بقت **«لعبة في الأول»**: هيرو «العب رحلتك»، شجرة المهارات فوق الأبراج، بانل الموسم.
- اللعبة 3D: قائمة فيها 🌳 مهارات · 📅 مواسم · 🔁 مقايضات، و**مكاتب ديناميكية** حسب حجم الفريق.

#### توثيق
- `HANDOVER.md` (دليل النشر) · `CHANGELOG_V3.md` · `WHATSAPP_QR_PLAN.md` · `WHATS_NEW.md` (الملف ده) · **دليل الاختبار (Word)** · `README` محدّث.

---

### 🛠️ اتصلّح (إصلاحات ومتانة)

- **`/api/admin/import`** كان stub فاضي → بقى بيشتغل فعلياً (قراءة Excel + تنظيف + dedupe + إدخال).
- **متغيرات القوالب** `{{project}}` / `{{phone}}` / `{{agent}}` كانت مش بتتعوّض → بقت تتعوّض صح.
- **تقوية البوتات** ضد رد الذكاء الغلط: JSON مش object، رد `null`، حقول بنوع غلط — كله بقى آمن مايكسرش.
- **توصيل الـ XP**: `award_xp_and_coins` بقى يغذّي الموسم النشِط، ومضاعِفات المهارات بتتطبّق على XP المكالمات والصفقات.
- إصلاح مزامنة جعلت بعض التعديلات متوصلش للـ commit (اتصلحت وكله اتأكد).

---

### 🔧 اتعدّل (تحسينات على الموجود)

- **تعريب كامل** لكل الواجهات (المندوب / الأدمن / اللعبة 3D / الماب / العالم) — كل الكلمات الإنجليزية الظاهرة بقت عربي (Dashboard→لوحة التحكم، Webhook→ويب هوك، Pipeline→المسار، LEVEL UP→ترقّيت، Closed Won→فاز... إلخ). **سيبنا** أسماء المنصّات (Facebook/WhatsApp) ورموز العملة (AED) والاختصارات الدولية.
- عناوين التابات (`<title>`) اتعرّبت (الإدارة / برج النجاح / العالم / المندوب).
- **ستايل وأنيميشن بروح Pixxi** على كل الواجهات (دخول سلس، رفع الكروت، أزرار، focus ذهبي).
- `ai_client.py`: أضيف Gemini كأولوية + دوال الرؤية والصوت وتحليل المحادثة.
- `whatsapp_client.py`: أضيف `download_media` و`send_document`.
- توسيع قاموس i18n + مترجم حالات `tStatus()`.
- `docker-compose.yml`: خدمة `wa-gateway` + volume للجلسات. و`env.example` اتحدّث بكل المفاتيح الجديدة.

---

### 🆕 الملفات الجديدة (24)

**كود:** `wa_gateway.py` · `sms_client.py` · `email_client.py` · `calendar_client.py` · `gateway/server.js` · `gateway/package.json` · `gateway/Dockerfile` · `gateway/.env.example` · `gateway/README.md`

**اختبارات (11):** `test_admin_import` · `test_template_vars` · `test_openapi` · `test_backup_storage` · `test_gamification_v3` · `test_skill_multiplier` · `test_bot_agents` · `test_bot_hardening` · `test_wa_gateway` · `test_sms` · `test_crm_extras`

**توثيق:** `HANDOVER.md` · `CHANGELOG_V3.md` · `WHATSAPP_QR_PLAN.md` · `WHATS_NEW.md` · `دليل_اختبار_المشروع.docx`

---

### ✅ الملفات المعدّلة (17)

`app.py` · `ai_client.py` · `bot_agents.py` · `whatsapp_client.py` · `schema_complete.sql` · `import_leads.py` · `scripts/backup_storage.py` · `static/i18n.js` · `templates/admin.html` · `templates/agent.html` · `templates/game3d.html` · `templates/map.html` · `templates/world.html` · `tests/conftest.py` · `docker-compose.yml` · `env.example` · `README.md`

---

### 📜 كل الـ Commits (بالترتيب)

1. `8d867e7` — import endpoint + OpenAPI docs + multi-bucket backup + Gamification V3 (skills/seasons/trading)
2. `aae85d8` — wire season XP + skill multipliers + create-trade/create-season forms + handover doc
3. `f5b2d5b` — fix: season-XP hook + skill multipliers + trade-create form land in tree
4. `1ad5069` — i18n: translate lead status labels via tStatus()
5. `fbe6558` — agent UI: Arabize hardcoded English + Pixxi animations
6. `05a2e74` — admin UI: Arabize labels + Pixxi animations
7. `88035e0` — game3d UI: Arabize + Pixxi animations
8. `8921afa` — map/world UI: Arabize titles + polish
9. `9d6601e` — bots: language detect + CV vision + brochure + 17 tests
10. `dfab5c7` — WhatsApp-QR Phase 1: backend + 15 tests
11. `e93199a` — WhatsApp-QR Phase 2: Node Baileys gateway
12. `873da51` — WhatsApp-QR Phase 3: admin UI
13. `42e349d` — docs: WhatsApp-QR in HANDOVER
14. `711287f` — docs: refresh README
15. `19701c4` — SMS notifications (Twilio) + 5 tests
16. `e6d6c5e` — env: Twilio vars
17. `25c778f` — docs: WhatsApp-QR architecture plan
18. `f5bc876` — email + Google Calendar + invoicing + voice transcription
19. `6167625` — admin UI: Arabize remaining English
20. `b863504` — admin UI: Arabize remaining labels
21. `e9e189e` — map: interactive Skills Tree + game-first hero
22. `1d6de3c` — map: active Season panel
23. `a37ab79` — game3d: Skills + Seasons menu buttons
24. `eebab84` — docs: Arabic testing guide (Word)
25. `bfa1169` — map: move Skills above the tower
26. `4a8a978` — game3d: Trades button + dynamic offices
27. `a2e0a2b` — i18n: Arabize page titles
28. `514c417` — bots: harden against malformed AI output + 9 tests

---

# Bot Changes

> *المصدر: `docs/BOT_CHANGES.md`*

## 🤖 توثيق تطويرات بوت الواتساب — AL SAEB CRM

> ملف بيشرح كل اللي اتعمل في البوت: المميزات، الملفات، الـ endpoints، تعديلات الداتابيز،
> الإعدادات المطلوبة، وخطوات التشغيل. (آخر تحديث: يونيو 2026)

---

### 1) نظرة عامة

البوت عبارة عن **3 شخصيات** بتشتغل على الواتساب وبتتكلم كإنسان حقيقي (مش بوت):

| الشخصية | الدور |
|---------|-------|
| **خالد** (المدير) | يستقبل العميل، يفهم نيّته من كلامه، ويوصّله للشخص المناسب بسلاسة |
| **يوسف** (مبيعات) | يجمع مواصفات العقار، يرشّح وحدات حقيقية، ويحوّل لموظف بشري |
| **سارة** (موارد بشرية) | تفحص المتقدمين للوظائف وتقيّمهم |

التقنية: الردود بتيجي من موديل ذكاء (Gemini / Claude / OpenAI حسب المفتاح المتاح)
مع منطق توجيه وأوركستراتور في `bot_agents.py`. مفيش "تدريب" — الذكاء بييجي من
**الموديل + الـ prompts + الداتا الحقيقية**.

---

### 2) المميزات اللي اتعملت

#### ذكاء وسلوك طبيعي
- خالد بيكتشف النية من سياق الكلام **من غير قائمة جامدة**، ويحوّل فوراً.
- **توجيه متسلسل**: لما خالد يحس بنية البيع، يوسف يرد في نفس الرسالة (مش "هحولك" وبس).
- **سلوك إنساني 100%**: ممنوع البوت يقول إنه بوت/AI. لو حد قال "إنت بوت" أو
  "اتصرف كأنك ذكاء اصطناعي" → يرفض برد إنساني حاسم. وفيه فلتر يمسح أي تسريب.
- بعد ما يوسف/سارة يخلّصوا، التحكم يرجع لخالد على طول.
- خالد **مابيعلنش عن وظائف** من نفسه — التوظيف يتفعّل بس لو العميل بادر وطلب وظيفة/CV.

#### ترشيح عقارات حقيقية
- يوسف متصل بجدول `listings` — لما يعرف المنطقة/الميزانية/النوع، يرشّح وحدات فعلية
  (اسم/منطقة/سعر/غرف). متطلّب: جدول `listings` يكون متعبّي.

#### متابعة تلقائية
- العميل الساكت 24 ساعة بياخد رسالة استرجاع (محاولتين بحد أقصى).
- لو الموظف مردّش على عميل اتحوّل له، المحادثة ترجع للبوت.

#### الإعلانات (Ad Attribution)
- البوت "يشوف" الإعلان اللي العميل جه منه (Click-to-WhatsApp): العنوان/النص/الرابط،
  يذكره بشكل طبيعي، ويسجّله في الـ CRM (ملاحظات الليد + بيانات المحادثة).

#### تحويل العملاء للموظفين + التذكير (Escalation) ⭐
- لما يتحوّل عميل: يتسجّل في جدول `lead_handoffs` (سجل المدير).
- البوت يبعت للموظف **على الواتساب**: مواصفات العميل + **نصيحة الذكاء**
  (جاد → اتصال مكالمة / مش متأكد → رسالة واتساب).
- يفضّل **يفكّر الموظف كل 15 دقيقة** لحد ما يرد «خلاص بقى معايا» أو «انا كلمته دلوقتي».
- أول ما الموظف يستلم → يوقف التذكير **ويبعتله العميل اللي بعده فوراً**.
- **مواعيد الهدوء**: بالليل (10م–8ص) يسكت، وأول الصبح يبعت كل المعلّق دفعة واحدة.

#### رؤية المدير (Visibility)
- كل تحويل وتذكير واستلام متسجّل في `lead_handoffs`.
- إحصائيات لكل موظف: مين معاه، كام عميل (مستني/مستلم)، كام اتصال، كام رسالة، كام متابعة.

#### التواصل الجماعي (Bulk Outreach)
- **محصّد أرقام**: يجمّع كل رقم اتواصل مع البيزنس قبل كده ويتأكد إنه موجود كـ lead.
- **محرّك إرسال جماعي** بقالب معتمد، باتشات، بسقف يومي، resumable لحد ما يخلّص الكل.
- ⚠️ واتساب الرسمي مايسمحش يسحب أرقام التطبيق، والرسائل خارج 24 ساعة لازم قالب معتمد.

#### رفع أرقام بالإكسل
- قارئ مرن يكتشف عمود الأرقام تلقائياً (أي ترتيب)، ويعمل dedupe مع الموجود في الـ CRM.

#### واتساب QR
- زرار **"وصول"** لإعادة الاتصال بحساب مفصول (يطلّع QR جديد)، وزرار "فصل" لما متصل.

#### البقاء على الخطة المجانية
- **Keep-alive**: نبضة تمنع توقف مشروع Supabase المجاني بعد أسبوع خمول.
- **تنظيف دوري**: حذف الرسائل واللوجز القديمة عشان الداتا تفضل تحت 500 ميجا.

---

### 3) الملفات

#### ملفات جديدة
- `bot_agents.py` — أوركستراتور البوتات (محسّن بالكامل).
- `outreach.py` — محصّد الأرقام + محرّك التواصل الجماعي.
- `escalation.py` — محرّك تحويل العملاء للموظفين + التذكير + الإحصائيات.

#### ملفات اتعدّلت
- `app.py` — الـ endpoints الجديدة + ربط الـ escalation في معالج الواتساب + keepalive/cleanup.
- `import_leads.py` — `read_excel_numbers` (قارئ أرقام مرن).
- `templates/admin.html` — زرار إعادة الاتصال للواتساب QR.
- `schema_complete.sql` — جداول وأعمدة جديدة (تحت).
- `.github/workflows/ci.yml` — جداول الكرون (keep-alive / cleanup / escalations).
- `render.yaml` — `CRON_SECRET`.
- `pyproject.toml` — تجاهل `UP017` في ruff.
- `.gitignore` — تجاهل `.fuse_hidden*`.

#### اختبارات
`tests/test_bot_enhancements.py` · `tests/test_outreach.py` · `tests/test_import_numbers.py`
· `tests/test_keepalive_cleanup.py` · `tests/test_escalation.py`

---

### 4) الـ Endpoints الجديدة

| الميثود | المسار | الوصف | الحماية |
|---------|--------|-------|---------|
| POST | `/api/bot/followups/run` | متابعة العملاء الساكتين | CRON_SECRET |
| GET | `/api/bot/analytics` | إحصائيات أداء البوت | admin |
| POST | `/api/bot/outreach/harvest` | حصاد الأرقام | admin |
| POST | `/api/bot/outreach/run` | تواصل جماعي بالقالب | CRON_SECRET / admin |
| POST | `/api/admin/import/numbers` | رفع أرقام بالإكسل | admin |
| POST | `/api/wa/accounts/<id>/reconnect` | إعادة اتصال واتساب QR | admin |
| GET | `/api/keepalive` | نبضة منع التوقف | عام |
| POST | `/api/admin/cleanup` | تنظيف الرسائل/اللوجز القديمة | CRON_SECRET |
| POST | `/api/escalations/run` | تذكير الموظفين بالعملاء | CRON_SECRET |
| GET | `/api/handoffs` | سجل تحويل العملاء | admin/manager |
| GET | `/api/handoffs/stats` | إحصائيات الموظفين | admin/manager |

---

### 5) تعديلات الداتابيز (`schema_complete.sql`)

- `employees.whatsapp` — رقم واتساب الموظف (للإشعارات).
- جدول `bot_outreach` — تتبّع حملات التواصل الجماعي (resumable).
- جدول `lead_handoffs` — سجل تحويل العملاء للموظفين + حالة التذكير/الاستلام.

> الملف آمن لإعادة التشغيل (IF NOT EXISTS / OR REPLACE).

---

### 6) الإعدادات (env)

| المتغير | الغرض |
|---------|-------|
| `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` | ذكاء البوت (واحد على الأقل) |
| `WA_GATEWAY_URL` / `WA_GATEWAY_SECRET` | بوابة الواتساب QR |
| `OUTREACH_TEMPLATE` | اسم قالب التواصل الجماعي المعتمد من Meta |
| `CRON_SECRET` | حماية الـ endpoints المجدولة |
| `BROCHURE_URL` | (اختياري) برشور PDF يتبعت عند التحويل |

#### جداول الكرون (في `ci.yml`)
- Keep-alive: كل 3 أيام.
- Cleanup: أول كل شهر.
- Escalations: كل 15 دقيقة.
- Followups: كل ساعة (متابعة العملاء الساكتين 24 ساعة).
- Outreach: مرة باليوم (يكمّل حملات التواصل الجماعي باتش).

يحتاج GitHub Secrets: `APP_URL` + `CRON_SECRET`.

---

### 7) خطوات التشغيل (Checklist)

1. شغّل `schema_complete.sql` المحدّث على Supabase.
2. املا **رقم واتساب كل موظف مبيعات** في `employees.whatsapp`.
3. تأكد إن فيه AI key شغّال في `.env`.
4. (للترشيح) عبّي جدول `listings` بعقارات حقيقية.
5. (للتواصل الجماعي) اعمل قالب معتمد من Meta وحط اسمه في `OUTREACH_TEMPLATE`.
6. حط `APP_URL` و`CRON_SECRET` في GitHub Secrets (ونفس `CRON_SECRET` في Render).
   وكمان `OUTREACH_TEMPLATE` و`CRON_SECRET` في `.env`/متغيرات الاستضافة (موجودين في `env.example`).
7. اتأكد إن `ci.yml` بيجدول الـ5 جوبات: keep-alive / cleanup / escalations / **followups (كل ساعة)** / **outreach (يومي)**.
8. اعمل commit + push من جهازك، وRedeploy.

---

### 8) ملاحظات مهمة

- **الردود الفعلية** بتعتمد على الموديل والمفتاح — لازم تجربة حقيقية بمحادثات.
- **التحويل للموظف** محتاج موظف `sales_agent` واحد على الأقل برقم واتساب.
- **سحب أرقام الواتساب**: مش ممكن من تطبيق الواتس مباشرة (قيود Meta) — بنجمع
  الأرقام اللي راسلت البيزنس قبل كده، أو ترفعها بالإكسل.
- لو الريبو private، كرون كل 30 دقيقة بيستهلك دقايق GitHub Actions — البديل المجاني
  cron-job.org.

---

### 9) الاختبارات

كل اختبارات البوت والـ escalation والـ outreach والاستيراد بتشتغل بـ FakeSupabase
(مش بتلمس الداتابيز الحقيقية). شغّلها محلياً بـ:

```bash
pytest -q
ruff check .
```

---

# الشغل اللي لسه فاضل

> *المصدر: `docs/WORK_REMAINING.md`*

## الشغل اللي لسه فاضل

آخر تحديث: ٩ سبتمبر ٢٠٢٦ · الحالة اتفحصت على الإنتاج مش من قراءة كود.

> **ليه الملف ده موجود:** كل بند هنا **اتفحص فعلاً** واتأكدنا من حالته
> بالأرقام. مش قايمة أمنيات — دي شغل معروف نطاقه وخطره وطريقة التأكد
> منه. لو رجعت للملف بعد شهور، محتاج تعرف ليه البند اتأجّل، مش بس إنه
> اتأجّل.
>
> الترتيب بالأثر: الأول هو اللي لو حصلت غلطة واحدة فيه بتبقى تسريب
> بيانات، والأخير تحسين شكلي.

---

### ١. عزل قاعدة البيانات (RLS) — مستنّي التوصيل

**الحالة المتحقّق منها (٩ سبتمبر، من الإنتاج):**

| | |
|---|---|
| سياسات RLS موجودة | ٦٩ |
| جداول مفعّل عليها RLS | **صفر** من ٩٠ |
| شركات في القاعدة | ١ |
| جداول فيها `organization_id` | ٧١ |
| صفوف بلا شركة | **صفر** (١٠,٧٩٣ ليد · ١٥ موظف) |

**الوضع:** السياسات مكتوبة والداتا جاهزة، والتفعيل متوقف عن قصد.
`migrations/2026_08_13_rls_tenant_isolation.sql` فيه:

```sql
v_enable boolean := false;   -- ← بدّلها لـ true بعد التوصيل
```

**⚠️ متبدّلش المفتاح ده لوحده.** `MULTI_TENANT` مش متظبط في `.env`
بتاع السيرفر، يعني `set_tenant()` مابيتندهش، يعني مفيش طلب بيبعت
هوية الشركة للقاعدة. لو RLS اتفعّل والطبقة دي واقفة، **كل استعلام
بيرجّع صفر صفوف**: الشاشات فاضية، والكرون والبوت وبوابة الواتساب
واقفين. تعطيل كامل مش تشديد.

**النظام مش مكشوف دلوقتي:** فيه شركة واحدة، و`tenant_mode_is_unsafe()`
في `require_auth` بيرفض يخدم أي طلب لو ظهرت شركة تانية والعزل مقفول.
يعني السيناريو الخطر (شركتين شايفين بيانات بعض في صمت) مقفول قبل ما
يحصل. البند ده **دفاع في العمق**، مش ثغرة مفتوحة.

**الترتيب لما تيجي تعمله:**

1. `MULTI_TENANT=1` في `.env` وأعد التشغيل. جرّب النظام كله — لازم
   يشتغل عادي، لأن كل الصفوف ليها شركة.
2. اتأكد إن مسارات الكرون والويبهوك ليها سياق شركة. دي مابتعدّيش على
   `require_auth`، فمفيش حد بيندهلها `set_tenant`. **دي أخطر نقطة في
   البند كله** — لو فاتت، الكرون بيقف في صمت.
3. اتأكد إن `alsaeb_api` مش مالك الجداول (المالك بيعدّي من RLS إلا
   لو `FORCE` متفعّل — والهجرة بتعمل `FORCE`، فراجعها).
4. جرّب على نسخة من القاعدة الأول، مش على الإنتاج.
5. بدّل `v_enable` لـ`true` وشغّل الهجرة.

**التأكد:**
```sql
SELECT count(*) FILTER (WHERE rowsecurity), count(*) FROM pg_tables WHERE schemaname='public';
```
لازم يبقى `90|90` بدل `0|90`.

**الخطورة:** عالية. **الوقت:** نص يوم + نسخة تجريبية.

---

### ٢. اختبارات المتصفح في CI — اتعملت، مستنّية مفتاحين

**اتعمل (٩ سبتمبر):** وظيفة `browser` في `.github/workflows/ci.yml`
بتشغّل ٢٧ شاشة + ٦٩٧ زرار + الصفحات اللي بره `/admin`.

**اللي عليك:** الوظيفة **بتتخطى نفسها** لحد ما تحط المفتاحين:

```
Settings → Secrets and variables → Actions → New repository secret
  E2E_EMAIL     = إيميل حساب اختبار
  E2E_PASSWORD  = كلمة سره
```

⚠️ **حساب اختبار، مش حساب حقيقي.** `test:buttons` بيقفل كل الطلبات
المغيّرة في المتصفح، بس مايستاهلش المخاطرة بحساب فيه بيانات.

`test:flows` **مش** في CI عن قصد — بيكتب في قاعدة الإنتاج.

**الوقت:** دقيقتين.

---

### ٣. ٨٠ مسار متبني ومالوش واجهة — قرار منتج

كلهم مصنّفين بسبب في `tools/routes_without_ui.json`، والأداة بتفشل
على أي مسار **جديد** بلا واجهة. يعني الرصيد مقفول والزيادة ممنوعة.

اللي محتاج قرار منك:

| المجموعة | مسارات | السؤال |
|---|---|---|
| الفوترة والفواتير | ٧ | تتبني شاشة ولا تتمسح؟ |
| سكوادز · تريدات · هاي فايف · مسابقات · قصة | ٢٣ | `CLAUDE.md` بيقول اتنقلوا للعبة الـ3D، والمحرّك بينده حفنة منهم بس |
| فرق · قوالب · حقول مخصصة · تقويم · سعة المخزن · تعيين التدوير | ٨ | متبنية ومش موصّلة بأي زرار |

الباقي بنية تحتية شغّالة (كرون، بوابة واتساب، موبايل، Meta Ads).

**ليه ده مش مجرد ترتيب:** كود مالوش مستهلك بيفضل يتصان ويتراجع
ويتحدّث مع كل تغيير، ومحدش متأكد هو شغّال ولا لأ. سيبانه كده
بيدفّع تمنه مرتين — مرة وقت البناء ومرة كل مرة حد يعدّي عليه.

**الوقت:** المسح ساعة. البناء حسب المجموعة.

---

### ٤. كنس الأزرار بحساب أدمن — تشغيلة واحدة منك

`npm run test:buttons` بيشتغل بحساب مندوب، فالشاشات دي مظهرتش فيه:
**الحسابات · الإعلانات · الواتساب · التكاملات · المخزن · التوزيع**.

```powershell
cd C:\gamified-crm
$env:E2E_EMAIL="<إيميلك>"; $env:E2E_PASSWORD="<كلمة السر>"
npm run test:buttons
```

كل الطلبات المغيّرة محجوبة في المتصفح، فمفيش أي خطر على الداتا.

**الوقت:** ١٠ دقايق.

---

### ٥. ١٩٦ معالج استثناء بيبلع الخطأ في صمت

`tools/lint_silent_except.py` ماسك الخط (نزل من ٢١٨ لـ١٩٦ في
٩ سبتمبر). الرقم مسموح **ينزل مش يطلع**.

**ليه ده مش تنظيف تجميلي:** أخطر باج اتكشف في ٩ سبتمبر كان من النوع
ده بالظبط — `_can_manage_employee` كان بيقرا دور الحساب الهدف جوّه
`with quiet(...)`، فأي عطل في القاعدة بيخلّي المنع مايحصلش والتنفيذ
يكمل لـ«مسموح». لحظة واحدة = المدير يقفل الأونر.

**الطريقة:** مش مرور واحد على ١٩٦ مكان — ده خطر أكبر من المشكلة.
كل ما تلمس ملف، صلّح اللي فيه ونزّل الخط:

```bash
python tools/lint_silent_except.py --list     # الأماكن
python tools/lint_silent_except.py --update   # نزّل الخط بعد التنضيف
```

**الأولوية:** أي معالج في مسار **صلاحيات** أو **فلوس** الأول.

---

### ٦. بناء نسخة موبايل جديدة

إصلاح التحقق بخطوتين (2FA) موجود في `apps/mobile` من ٨ سبتمبر
ومش هيوصل للأجهزة غير ببناء ونشر جديد.

**على مين:** المالك.

---

### ٧. تفعيل 2FA لباقي حسابات `owner`

في القاعدة ٣ حسابات `owner`. الإجبار شغّال (`MFA_ENFORCE`)، بس
التفعيل نفسه بيتم من كل حساب لوحده.

**على مين:** المالك.

---

### ٨. إشعار العملاء بتسجيل محادثات الواتساب

مسؤولية قانونية. المحادثات بتتسجّل في `wa_chats` من غير إخطار.

**على مين:** المالك.

---

### ٩. `style-src` لسه فيه `unsafe-inline`

**اتفحص في ٩ سبتمبر و اتقرر تأجيله.** شيله معناه إزالة مئات خصائص
`style="..."` من الواجهة كلها — إعادة كتابة كبيرة مقابل خطورة
منخفضة. و`script-src` (وهو اللي بيمنع تنفيذ الكود المحقون) متشدّد
خلاص ومفيهوش `unsafe-inline` على الصفحات الحساسة.

**الأولوية:** الأخيرة.

---

### اتقرر نسيبها عن قصد

نماذج الاستيراد عربي (الاستيراد بيقرا الأعمدة بالعربي) · رسايل
الواتساب للعملاء عربي (لغتها تتبع العميل مش الموظف) · الموديل اللغوي
سحابي (البديل المحلي بيقلل جودة الفهم).

---

### اللي اتقفل خلاص — متعملوش تاني

| البند | اتقفل بـ |
|---|---|
| حارس المعالجات بيفحص اتجاه واحد بس | `tools/audit_wiring.py` بيفحص الاتجاهين، وفي CI |
| نداء في الواجهة لمسار مش موجود | نفس الأداة — ٣٢٦ نداء متفحوصين |
| ملفات الشات محميّة بالاسم بس | اتوقّعت (`_SIGNED_PREFIXES`) |
| قفل الصفقة مابيدّيش XP | الواجهة اتوصّلت بـ`/api/actions/close-deal` |
| إدارة الحسابات للأونر وحده | اتفتحت للأدمن والمدير بحراس `ROLE_GRANTS` و`_can_manage_employee` |
| فريز شاشة الليدز | كلاسات بدل ستايل مضمّن — ١٥٧٧ملي → ١٠٤٠ملي |

---

# سجل التغييرات — سبتمبر ٢٠٢٦

> *المصدر: `docs/CHANGELOG_2026_09.md`*

## سجل التغييرات — سبتمبر ٢٠٢٦

كل اللي اتعمل بين ٤ و٩ سبتمبر ٢٠٢٦، بالسبب والقياس. الترتيب من الأحدث
للأقدم.

> **ليه الملف ده موجود:** كل بند هنا اتكشف من **قياس على الإنتاج** مش
> من قراءة كود. لو حد رجع للملف ده بعد شهور، محتاج يعرف الرقم اللي
> بنى عليه القرار، مش بس التغيير نفسه.

---

### ٩ سبتمبر — النظام وقف بالكامل، والسبب ملف واحد

> اليوم ده يستاهل قسم لوحده. كل أزرار لوحة الأدمن كانت ميتة —
> إضافة الحسابات، تعديلها، قفلها، وإضافة العملاء. محدش قدر يشتغل،
> ومفيش خطأ واحد اتسجّل في أي لوج.

#### العطل: ٣١٧ زرار ميت في صمت

**الأعراض:** «كل الصلاحيات واقفة حتى عندي أنا» — مش عارف يضيف حد
ولا يشيل حد ولا يضيف عميل.

**القياس:**

| | |
|---|---|
| معرّفات `data-h-*` في `templates/admin.html` | ٣١٩ |
| دوال في `static/js/handlers-generated.js` | **٢** |
| زرار ميت | ٣١٧ |

**السبب:** الدالتين الباقيتين كانوا `agentFilePicked` و`agentPickFile`
— بتوع `templates/agent.html` **المحذوفة**. يوم ٨ سبتمبر ٧:٣٩ مساءً
اتشغّل `node tools/convert_inline_handlers.js` **من غير وسيط الصفحة**،
فكتب على `.handlers-map.json` و`handlers-generated.js` بناتج فيه
المعالجين المتبقيين بس، ومسح جدول الأدمن كله.

**ليه مفيش خطأ اتسجّل:** الصفحة تحت CSP صارمة. الزرار بيدوّر على
`window.__H[id]` مايلاقيهوش، والمتصفح مابيعملش حاجة — لا استثناء ولا
رسالة. ده بالظبط عيلة الأعطال اللي `CLAUDE.md` بيحذّر منها.

**الحل:** رجّعنا الخريطة والملف المولّد المطابقين لـ`admin.html`.
مجموعة المعرّفات كانت متطابقة (٣١٩ = ٣١٩، صفر ناقص) فالإصلاح كان
دقيق مش تخمين.

⚠️ **الحارس مامسكهوش.** `check_handlers_resolve.js` بيفحص إن كل دالة
متنادية **موجودة** معرّفة — مش إن كل معرّف في القالب **له** دالة. فحص
الاتجاه الواحد ده سمح لـ٣١٧ زرار ميت يعدّوا. البند ده في «اللي لسه
فاضل».

---

#### الوقت اللي ضاع: مجلد مش مربوط بالمستودع

الشغل كان بيتعمل في `Desktop\gamified-crm-main` — ده اسم ملف ZIP
بيتنزّل من جيت هب، ومفيهوش `.git` أصلاً. المستودع الحقيقي في
`C:\gamified-crm`.

يعني تعديلات كانت بتتكتب في مكان **مستحيل** يوصل للسيرفر منه.

**القاعدة:** الشغل كله في `C:\gamified-crm`. أي مجلد تاني اسمه
`gamified-crm-main` نسخة ميتة.

---

#### والـSSH كان بيفشل لسبب تالت

`~/.ssh/config` كان فيه `HostName 148.135.138.47` — سيرفر قديم.
الدومين بيروح `169.58.27.253`. نفس المفتاح شغّال على العنوان الصح من
أول مرة.

---

#### تلات باجات أمنية اتكشفوا في الطريق

##### ١. حارس الصلاحيات كان **بيفشل مفتوح**

`_can_manage_employee` هو اللي بيمنع المدير من قفل الأونر. الشكل
القديم:

```python
with quiet('جلب دور الموظف الهدف', level='debug'):
    row = db.table('employees')...
    if target_role not in can_grant:
        return error_response(...)     # جوّه الكتلة
return None                            # = مسموح
```

و`quiet` **بيبلع الاستثناء**. فأي عطل في القراءة (قاعدة واقعة، شكل رد
مختلف، صف ناقص) بيخلّي الـ`return` ما يتنفّذش، والتنفيذ يكمل لـ«مسموح».

**النتيجة العملية:** لحظة عطل واحدة في القاعدة = المدير يقدر يقفل
الأونر بره نظامه، وميرجعش غير من قاعدة البيانات مباشرة.

بقى بيفشل **مقفول** (503). القاعدة: لو مش عارفين، الرد «لأ».

##### ٢. باب الأونر كان نصّ باب

`is_accounts_owner` بيتحقق بالإيميل **أو** الدور، والغرض المكتوب منه إن
صاحب النظام مايتقفلش أبدًا حتى لو دوره اتغيّر بالغلط. بس
`_can_manage_employee` كان بيقرا `ROLE_GRANTS` من الدور المكسور — فهو
بيعدّي البوابة ويتقفل عند الفحص التاني. بالظبط السيناريو اللي الباب
اتعمل عشانه.

##### ٣. سباق في الداشبورد

`loadOnlineUsers` بيكتب في `#online-count` و`#online-users-list` من غير
أي فحص. و`loadMyDashboard` بيستبدل `innerHTML` بتاع الشاشة كلها — فأي
نداء شبكة طاير وقت الاستبدال بيرجع يلاقي العناصر اتشالت ويرمي
`Cannot set properties of null`.

وأسوأ: الـ`catch` نفسه كان بيكتب في نفس العنصر الناقص، فبيرمي تاني
والاستثناء يهرب غير ممسوك.

بيحصل لأي حد بيسيب الداشبورد خلال ثانية من فتحه. اتكرر على ٧ شاشات في
الفحص.

---

#### إدارة الحسابات اتفتحت للأدمن والمدير

**⚠️ ده عكس قرار ٤ سبتمبر** (القسم بتاعه تحت). طلب المالك في ٩ سبتمبر.

**ليه بقى آمن دلوقتي:** الحاجتين اللي كانوا ناقصين وقت الواقعة اتبنوا
بعدها:

| الحارس | بيمنع إيه |
|---|---|
| `ROLE_GRANTS` | الأدمن مايمنحش `owner`، والمدير مايمنحش `admin` |
| `_can_manage_employee` | المدير مايتصرفش في أدمن ولا أونر |

يعني التصعيد مقفول عند **نقطة المنح والتصرف** — مش بقفل الشاشة على
شخص واحد.

**اللي فضل للأونر وحده:** تحميل البيانات وكشف أرقام العملاء. بوابة
منفصلة اسمها `can_manage_accounts` اتعملت عشان التوسيع مايسربش
للاتنين دول، وفيه اختبار بيحرس الفصل.

---

#### الأداء: شاشة الليدز كانت بتقفل الخيط الرئيسي

**القياس (بجهاز مبطّأ ×٦):** ١٥٧٧ملي — فوق حد الـ١٥٠٠.

**السبب (من بروفايل CPU حقيقي، مش تخمين):** كل صف فيه ١٢ خاصية
`style="..."` بالنص، كل واحدة فيها `var(--...)` لازم تتحل لكل عنصر
لوحده. ٢٥ صف × ١٢ = ٣٠٠ خاصية بتتفكّ وتتحسب من الأول في كل رسمة.

**بعد التحويل لكلاسات:**

| | قبل | بعد |
|---|---|---|
| دالة رسم الصف | 860ms | 400ms |
| `getPropertyValue` | 573ms | 231ms |
| `renderLeadsTable` | 358ms | 146ms |

المظهر مطابق بالحرف — نفس المتغيّرات، اتنقلت لـ`components.css` بس.

---

#### والفحص نفسه كان متذبذب

`smoke.js` بيقيس أطول قفلة من فتحة **واحدة باردة**. ٦ قراءات لنفس
الكود على شاشة الليدز:

```
أول قراءة (باردة): 1761ms   ← دايمًا الأعلى
الوسيط:            1057ms
المدى:         926 → 1761ms   (فرق 835ms)
```

يعني نفس البناء كان بيعدّي أو يسقط حسب الحظ — حصل فعلاً: قراءتين
متتاليتين طلّعوا 1577 و2046 وبينهم تحسين مقاس ٥٥٪.

الفحص بقى بيسخّن الشاشة مرة وبعدين يقيس. اللي بنحرسه هو **رسم الشاشة**،
مش أول جلب من الشبكة.

---

#### أدوات جديدة

| الأداة | بترد على إيه |
|---|---|
| `npm run test:buttons` | كل زرار في النظام يتضغط فعلاً — بيرمي ولا لأ |
| `npm run profile` | عيّنة CPU حقيقية لشاشة، مرتّبة بالوقت |
| `npm run stall:spread` | تذبذب القياس — وسيط ومدى بدل قراءة واحدة |
| `npm run lint:backend` | ruff + سقّاطة المعالجات الصامتة |

⚠️ **`test:buttons` بيشتغل على الإنتاج وفيه أزرار حذف حقيقية.** كل طلب
مغيّر (POST/PUT/PATCH/DELETE) بيتقفل على مستوى المتصفح ويترد عليه برد
وهمي. الزرار بيتنفّذ والكود بيجري، والسيرفر مايشوفش ولا طلب بيغيّر
حاجة. **متشلوش القفل ده** — من غيره الفحص بيمسح داتا الفريق.

---

#### الإثبات النهائي (على الإنتاج)

```
٢٧ شاشة        →  كلها نضيفة · صفر فريز · أقصى قفلة 1179ms
٥٦٢ زرار       →  اتضغطوا كلهم · صفر خطأ · ٤ طلبات مغيّرة اتحجبت
٤ صفحات بره    →  نضيفة
1371 اختبار    →  نجحوا
npm run check  →  exit 0
معالجات الإنتاج →  319 دالة (كانت 2)
لوج السيرفر    →  صفر أخطاء
```

---

### الأمان

#### التحقق بخطوتين (2FA) — اتعمل، واتفرض

**العطل:** حساب فعّل الـ2FA، خرج، دخل بكلمة السر لوحدها — **ودخل عادي**.

**السبب:** Supabase بتسجّل العامل و**مابتمنعش الدخول**. التوكن بيرجع
بمستوى `aal1` والقرار متروك للتطبيق، والتطبيق ماكانش بيعمله. ميزة أمان
متسجّلة ومش شغّالة أخطر من غيابها لأنها بتدّي طمأنينة كاذبة.

**قبل كده:** مسارات `/api/auth/mfa/*` في السيرفر كانت بتنده
`supabase.auth.mfa.*` على كلاينت مفتاح الخدمة — وهو مالوش جلسة — فبترد
«Auth session missing!» **دايمًا**. القياس: صفر حساب مفعّل في
`mfa_audit` من يوم ما اتكتبت.

**الحل — تلات طبقات:**
| الطبقة | الملف |
|---|---|
| التسجيل بجلسة المستخدم في المتصفح | `static/js/mfa.js` |
| رفض توكن `aal1` من حساب عنده عامل متحقق | `core.py` → `mfa_incomplete` |
| التفرقة بين «جلسة منتهية» و«كود ناقص» | `static/js/app/01-config-supabase.js` |
| نفس الحاجة في تطبيق الموبايل | `apps/mobile/lib/api.js` + `app/index.js` |

**الإثبات (على الإنتاج):**
```
دخول بكلمة السر لوحدها   401 · mfa_required   ← اتمنع
بعد إدخال الكود           200                  ← دخل
كود غلط                   422 · Invalid TOTP
```

**مفتاح طوارئ:** `MFA_ENFORCE=0` في `.env` بيرجّع السلوك القديم في ثانية.

⚠️ **تطبيق الموبايل محتاج بناء جديد** عشان الإصلاح يوصل للأجهزة.

---

#### الحسابات لمالك النظام وحده

**السبب:** يوم ٤ سبتمبر دور موظفة اتحوّل من `sales_agent` لـ`admin` من
شاشة «تعديل موظف»، وفضلت شايفة ليدز الفريق كله (٦٢٧ ليد) لحد ما اتكشف
من سجل التدقيق. الفحص القديم كان **بالدور** — وأي أدمن كان بيعدّي منه.

**اللي اتعمل:** الإضافة والتعديل والقفل والحذف بقوا لدور `owner` وحده،
والفحص **بالهوية مش بالدور** (`ACCOUNTS_OWNER_EMAIL`). والواجهة بتخفي
الزراير اللي مش هتشتغل — الزرار اللي بيرمي ٤٠٣ بيتقري «الحساب باظ».

> ⚠️ **القرار ده اتعكس يوم ٩ سبتمبر** — شوف «إدارة الحسابات
> اتفتحت للأدمن والمدير» فوق. الفتح بقى آمن بعد ما `ROLE_GRANTS`
> و`_can_manage_employee` اتبنوا، وهما اللي بيقفلوا التصعيد عند
> نقطة المنح بدل ما يقفلوا الشاشة كلها. تحميل البيانات فضل
> للأونر وحده.

---

#### تحميل البيانات لمالك النظام وحده

**القياس:** التصدير متفرّق في ٧ ملفات واجهة وبيتبني **في المتصفح** من
داتا على الشاشة أصلاً — فالسيرفر مايقدرش يمنعه.

**اللي اتعمل:**
- السيرفر: `require_data_owner` على تصدير الليدز وتصدير العمليات المالية.
- الواجهة: `static/js/downloads-guard.js` — بيغلّف دوال التصدير، ويخفي
  أي زرار معالجه بينده واحدة منها، ويلغي أي `<a download>`.

**اتقاس:** بحساب موظف عادي → `403` على المسارين، وصفر زرار تصدير ظاهر.

**نماذج الاستيراد فضلت مفتوحة** — ملفات فاضية والإضافة بالإكسل محتاجاها.

---

#### إخفاء أرقام العملاء — اتعمل واتقفل بقرار

اتجرّب على الإنتاج (`+9715•••••234`) مع كشف مسجَّل لكل رقم من
`/api/leads/<id>/contact`. القرار كان إن البيانات تبان عادي والمنع يبقى
على التحميل وحده. الكود سايب ومعطّل خلف `MASK_CONTACTS=1`.

---

#### صلاحيات المندوبين كانت **صفر**

```sql
select has_permission('sales_agent','leads.edit');  →  f
select has_permission('agent',      'leads.edit');  →  t
```

الجدول كان متسجّل فيه دور اسمه `agent` والنظام بيستخدم `sales_agent`.
اتصلح بـ`migrations/fix_sales_agent_permissions.sql`، والبذرة في
`schema_complete.sql` و`schema_local.sql` اتصلحت عشان التنصيب الجديد
مايرجّعش الباج.

---

### السيرفر — من ٧٨٪ لـ٩٨٪

| اللي اتعمل | التفصيل |
|---|---|
| مفتاح GitHub Actions | كان **شل root كامل** → اتقيّد على `/root/deploy.sh` |
| مفتاح الكتابة على GitHub | اتشال من السيرفر — اختراق السيرفر مابقاش يوصل للريبو |
| باسورد root | اتقفل (`passwd -l`) — المفتاح بس |
| حد المعدل في nginx | ١٥ ط/ث + burst ٦٠ · ٢٠ ط/د لمسارات الدخول |
| fail2ban | من جيل واحد لـ**٣** (SSH + ماسحي nginx + ضاربي الحد) |
| SSH | ٣ محاولات · مهلة ٣٠ث · مفيش أنفاق · تشفير مقاوم للكم |
| الكيرنل | `6.8.0-138` → `6.8.0-139` (ريستارت بأقل من دقيقة) |
| مقبس دوكر | `autoheal` مابقاش شايله — وسيط بيسمح بإعادة التشغيل بس |

**الأرقام اللي بنى عليها حد المعدل:** أعلى مستخدم حقيقي **٤ طلبات/ثانية**،
وماسح آلي عمل **٧٧٥ طلب في ثانية واحدة** (٢٤٧٧ إجمالاً) بيدوّر على `.env`
و`wp-config.php`. كلها رجعت 404.

**إثبات وسيط المقبس (من جوّه `autoheal`):**
```
/containers/json  200 ✓      /volumes  403 🔒
/_ping            200 ✓      /exec     403 🔒
```

---

### الترجمة — من «الأدمن بس» لكل النظام

**اللي اتكشف:** أداة الفحص كانت بتقرا **١٩ ملف** من `static/js/app/` وبس،
فكانت بتقول «تغطية ١٠٠٪» وهي عمرها ما بصّت على صفحة الهبوط ولا الخصوصية
ولا الخريطة ولا العالم ثلاثي الأبعاد.

| المصدر | الثغرات وقت الكشف |
|---|---|
| ملفات الواجهة (٥٥ ملف) | ٣٦٥ |
| رسايل `app.py` | ١٦٠ (١٢٢ ثابتة + ٣٨ فيها قيمة) |
| رسايل `modules/` و`core.py` | ٥٣ |
| إشعارات الموبايل | ٢٥ |
| ردود صائب | ١٧ قالب |

**التغطية دلوقتي: 3845/3845 · صفر ثغرة.**

**وأهم إصلاح فيها مكانش قاموس:** زرار اللغة كان بينده **المحرّك القديم**
(`static/i18n.js` بيتحمّل بـ`defer` فبيشتغل بعد الجديد ويغطّي
`window.toggleLang`) — فكان بيترجم القايمة الجانبية ويسيب باقي الصفحة
عربي لحد ما المستخدم يعمل refresh بإيده.

**ولغة الموظف بقت على السيرفر كمان** (`employees.language` +
`/api/me/language`) — لأن الإشعارات والفواتير وملفات CSV بتتبني على
السيرفر وعمرها ما بتعدّي على المتصفح.

---

### البوت والوكيل

#### شات الوكيل (صائب) كان بايظ بالكامل
```
Error code: 400 — Unsupported parameter: 'max_tokens' … Use 'max_completion_tokens'
```
الموديل `gpt-5.1`، و`generate_text` كانت متعاملة مع ده بالفعل —
لكن `call_with_tools` (اللي الشات بينديها) لأ. بقى في دالة واحدة
بيقرا منها الاتنين.

#### ليدز البوت كانت بتتعمل فاضية
تلات أسباب مستقلة:
1. **التحويل كان بيمسح `customer_data`** مع رجوع التحكم لخالد — حاجتين
   مالهمش علاقة ببعض.
2. **صف الليد مكانش فيه إيميل خالص** — الموديل بيجيبه والكود بيرميه.
3. **`_extract_name` كان بيرفض** «this is Ben Huang from Sunlit Solar»
   لأنها أكتر من ٣ كلمات.

دلوقتي بيتكتب: الاسم، الإيميل، اللغة، الجنسية، الملخّص في `ai_summary`،
والشركة والغرض والتوقيت في الملاحظات، و`source_detail` بيقول أنهي بوت.
وشاشة الليد بتقول **«➕ أضافه: 🤖 بوت يوسف»**.

#### مفتاح الدولة
ميتا بتبعت الرقم كـ`wa_id` من غير `+` (`8617729920083`) — فالمندوب
مايعرفش الرقم بتاع أنهي دولة، و`tel:`/`wa.me` بيتعاملوا معاه غلط.
دلوقتي بيتخزّن دولي، والشاشة بتقول **«+8617729920083 · الصين 🇨🇳»**
(٤٦ دولة).

---

### إصلاحات متفرقة

- **المستندات الشخصية مكانش ينفع تتفتح** — `esc()` كانت بتتنده مرتين على
  الرابط الموقّع، فـ`&` بقت `&amp;` والسيرفر شاف `amp;sig` مش `sig`.
  اتقاس: نفس الملف بالرابط السليم **200**، وبـ`&amp;` **403**.
- **نطاق GPS للحضور**: ١٠٠ → ١٥٠ متر، و`GPS_MAX_ACCURACY` ٥٠ → ١٥٠ —
  القياس: موظفين جوه المكتب مسافتهم **٢٦–٣٩ متر** بس دقة موبايلاتهم
  **١٠٥–١٢٠ متر**، فكانوا بيتحسبوا برّه.

---

### البنية والأدوات

- **مشغّل مهاجرات** (`scripts/migrate.py`) بجدول `schema_migrations` —
  اتعمل له baseline بـ**٣٧ ملف** على الإنتاج.
- **حارس الـ`except` الصامت** (`tools/lint_silent_except.py`) — ratchet
  عند ٢١٨، بينزل ومايطلعش. مسك فعلاً `except: return ''` كان هيعطّل فرض
  الـ2FA في صمت.
- **فحص نصوص بايثون** (`tools/i18n_scan_py.js`) — الفجوة اللي اتكشفت
  بالإيد مرتين بقت فحص.
- **الاختبارات: من ١٠٩٤ لـ١٣٣٣.**

---

### اللي لسه فاضل

> 📋 **القايمة الكاملة والمحدّثة في `docs/WORK_REMAINING.md`** — بحالة
> كل بند متحقّق منها على الإنتاج، وخطواته وخطره. الجدول تحت لقطة من
> ٨ سبتمبر وبعضه اتقفل خلاص.


| # | البند | على مين |
|---|---|---|
| ١ | بناء نسخة موبايل جديدة (عشان إصلاح الـ2FA يوصل) | المالك |
| ٢ | تفعيل الـ2FA لباقي حسابات `owner` | المالك |
| ٣ | إشعار العملاء بتسجيل محادثات الواتساب (مسؤولية قانونية) | المالك |
| ٤ | RLS في قاعدة البيانات | تطوير |
| ٥ | اختبارات المتصفح في CI | تطوير |
| ٧ | حارس المعالجات يفحص الاتجاهين (كل معرّف له دالة، مش بس كل دالة معرّفة) — ده اللي سمح ل٣١٧ زرار ميت يعدّوا | تطوير |
| ٨ | كنس الأزرار بحساب `owner` (الشاشات الإدارية مظهرتش بحساب المندوب) | المالك |
| ٦ | `style-src` لسه فيه `unsafe-inline` (خطورة منخفضة) | تطوير |

**اتقرر نسيبها عن قصد:** نماذج الاستيراد عربي (الاستيراد بيقرا الأعمدة
بالعربي)، ورسايل الواتساب للعملاء عربي (لغتها تتبع العميل مش الموظف)،
والموديل اللغوي سحابي (البديل المحلي بيقلل جودة الفهم).

---

# تشديد الأمان — ٧ سبتمبر

> *المصدر: `docs/HARDENING_2026_09_07.md`*

## تقسية قبل التوسّع لأكتر من شركة — 2026-09-07

> الشغل ده اتعمل استعدادًا لتشغيل النظام لأكتر من شركة عقارات على
> نفس السيرفر. كل بند تحت اتفتح واتقرا واتأكد قبل ما يتكتب.
> الاختبارات بعد الشغل: **١٢١٠ نجحوا**، وكل حواجز الجودة عدّت.

---

### الخلاصة في سطرين

اتقفلت **خمس فجوات** في الكود: تلاتة منهم في عزل الشركات، واتنين في
سلامة الوكلاء. فضل **خمس حاجات** — اتنين خطوات نشر على السيرفر،
وتلاتة قرارات مستنية حسين.

---

### ١. اللي اتعمل

#### ١.١ حارس الفلوس على مخرَج بوت الواتساب

| | |
|---|---|
| **الملف** | `bot_agents.py` — `money_guard()` + الربط في `call_bot()` |
| **الخطورة** | 🔴 الأعلى |
| **الاختبارات** | `tests/test_bot_money_guard.py` — ١١ اختبار |

**المشكلة:** `agent_brain.py` (اللي بيكلّم الأونر) كان عنده فحص في
الكود بيمسك أي رقم فلوس في رد الموديل ويستبدله. `bot_agents.py` —
اللي رده **بيتبعت تلقائيًا للعميل من رقم الشركة من غير ما حد
يشوفه** — كان معتمد على البرومبت وبس.

يعني الحارس البرمجي كان موجود في المكان الأقل خطرًا وغايب من الأخطر.
البرومبت ممكن يتلف عليه بالكلام؛ شرط `if` مايتلفش عليه.

**الحل:** فحص على المخرَج بيمسك حاجتين:

| النوع | أمثلة | النتيجة |
|---|---|---|
| **وعود** | خصم، تقسيط، ضمان، آخر سعر، `discount`، `guarantee` | الرد يتبدّل بتحويل لبني آدم |
| **أسعار مخترعة** | أي رقم ٤ خانات+ مش موجود في السياق المبعوت للموديل | نفس الشيء |

**اللي الحارس مابيمنعوش عن قصد:** الأسعار الحقيقية. يوسف شغله يعرض
عقارات بأسعارها، والسعر الجاي من `_match_listings` بيعدّي عادي.
والسنين (٢٠٢٤، ٢٠٢٧) مستثناة عشان ماتتحسبش أسعار. وبيفهم الأرقام
العربية (١٨٥٠٠٠٠) زي اللاتينية.

**ترتيب الحراس مقصود:** حارس الهوية (`_humanize_guard`) الأول،
وبعده حارس الفلوس. الأخطر بيتفحص آخر حاجة.

---

#### ١.٢ حارس وضع العزل — مستحيل تشغّل شركتين والعزل مقفول

| | |
|---|---|
| **الملف** | `core.py` — `tenant_mode_is_unsafe()` + الربط في `require_auth` |
| **الخطورة** | 🔴 الأعلى |
| **الاختبارات** | `tests/test_tenant_mode_guard.py` — ٥ اختبارات |

**المشكلة:** `MULTI_TENANT` بيقرا من متغير بيئة وافتراضيه `0`. يعني
**متغير واحد منسي في `.env` كان بيطفّي طبقة العزل بالكامل** —
والنظام يشتغل عادي من غير أي علامة: مفيش خطأ، مفيش لوج، مجرد
شركتين شايفين بيانات بعض.

ودي مش حالة نظرية — دي بالظبط اللي بيحصل أول ما ينزل عميل تاني على
سيرفر اتظبط أيام ما كان فيه عميل واحد.

**الحل:** بدل ما نعتمد على متغير بيئة، بنسأل القاعدة. لو فيها أكتر
من شركة والعزل مقفول، الطلب بيترفض بـ`503` ورسالة بتقول اعمل إيه.

**قرارين مهمين في التنفيذ:**

1. **ما خليناش الافتراضي `1`.** ده كان هيكسر كل نشر حالي بشركة
   واحدة (وكل الاختبارات) من غير داعي.
2. **الفشل مقفول بس لما نتأكد.** لو الاستعلام نفسه فشل، الطلب
   بيعدّي مع تحذير. رفض كل الطلبات بسبب استعلام متعثّر بيحوّل عطل
   مؤقت في القاعدة لتعطيل كامل للنظام.

الفحص بيجري **مرة واحدة لكل عامل (worker)** عند أول طلب موثّق — مش
عند الاستيراد، لأن القاعدة ساعتها لسه مش جاهزة.

---

#### ١.٣ عزل المستأجرين داخل الـRPCs

| | |
|---|---|
| **الملف** | `migrations/2026_09_07_rpc_tenant_scope.sql` |
| **الخطورة** | 🔴 الأعلى |

**المشكلة:** `core.py` → `_ClientProxy.table()` بيحقن فلتر الشركة في
كل استعلام جداول تلقائيًا (٤٨٩ استعلام). لكن `_ClientProxy.rpc()`
**بيمرّر الاستدعاء خام** — من غير أي فلترة. و«الماجيك» بتاع النظام
كله عايش في الـRPCs دي. يعني الفجوة مش في ركن جانبي — هي في القلب.

**اللي اتصلح:**

| الدالة | كانت بتعمل إيه | الخطورة |
|---|---|---|
| `refresh_leaderboard()` | `DELETE` للفترة كلها — شركة بتحدّث ترتيبها بتمسح ترتيب الباقيين | الأعلى — بتمسح مش بتقرا بس |
| `get_pipeline_stats()` | بتعدّ **كل** الليدز في القاعدة | لوحة أي شركة بتعرض أرقام الكل |
| `get_assigned_count()` | نفس المشكلة | تسريب أرقام |
| `get_pool_count()` | نفس المشكلة | تسريب أرقام |
| `get_table_counts()` | بتعدّ صفوف كل الجداول | تسريب **حجم** كل شركة |

**الطريقة:** كل دالة بتفلتر بـ`app.current_org()` **لو رجّعت قيمة**.
في نشر بشركة واحدة بترجّع `NULL` والسلوك بيفضل زي ما هو بالحرف.

> ⚠️ **الهجرة دي مالهاش أي أثر على التشغيل الحالي.** ده مقصود —
> بتتفعّل لوحدها لما العزل يشتغل.

**الترتيب إجباري:** لازم `2026_08_13_rls_tenant_isolation.sql`
(الجزء ١+٢) يتشغّل الأول — منه بتيجي `app.current_org()`. الملف
الجديد بيعمل نسخة احتياطية منها لو مش موجودة عشان مايفشلش، لكن
نسخة الـRLS أدق (بتقرا الـJWT والهيدرز كمان).

---

#### ١.٤ وقف تسريب بنية القاعدة عبر أخطاء أدوات الوكيل

| | |
|---|---|
| **الملف** | `agent_tools.py` — `run()` |
| **الخطورة** | 🟠 متوسطة |

**المشكلة:** `run()` كان بيرجّع نص الخطأ الخام للموديل. اللي بيترجع
من هناك بيدخل سياق المحادثة، والموديل بيصيغ منه رد بيتعرض
للمستخدم. أخطاء PostgREST بتحتوي على أسماء الجداول والأعمدة ونص
الاستعلام — وأحيانًا بيانات الصف اللي وقع.

يعني كنا بنحوّل عطل داخلي لتسريب بنية القاعدة لأي حد بيكلّم صائب،
ومن غير ما نقصد.

**الحل:** التفصيل بيروح للّوج، والموديل بياخد إن الأداة فشلت وبس —
وده كل اللي محتاجه عشان يقول للمستخدم إنه مش قادر يجيب الرقم.

---

#### ١.٥ دالة مكررة — نسخة منها كانت كود ميت

| | |
|---|---|
| **الملف** | `bot_agents.py` — `_parse_budget` |
| **الخطورة** | 🟡 منخفضة (فخ صيانة، مش عطل) |

`_parse_budget` كانت معرّفة **مرتين** في نفس الملف. بايثون بتاخد
**آخر** تعريف، فالنسخة الأولانية كانت كود ميت — أي حد كان بيصلّح
فيها مكان ما كان بيتغيّر أي حاجة في التشغيل.

النسختين كانوا بيختلفوا فعلًا: التحتانية (الشغّالة) بتفهم «مليون
ونص»، الفوقانية كانت بترجّع `None`. اتشالت الميتة وفضل تعليق مكانها
يمنع رجوعها.

**أثر جانبي:** عدّاد الاستثناءات الصامتة نزل من ٢١٩ لـ٢١٨،
والسقّاطة نزلت معاه (`tools/silent_except_baseline.json`).

---

### ٢. اللي لسه هيتعمل

#### ٢.١ خطوتين على السيرفر — لازم قبل أول عميل تاني

| # | الخطوة | ليه مش متعمولة |
|---|---|---|
| ١ | **تفعيل الـRLS (الجزء ٣)** من `2026_08_13_rls_tenant_isolation.sql` | محتاج اتصال بالقاعدة على السيرفر. ولازم يتجرّب على نسخة اختبار الأول — لو السياق مش واصل صح، بيقفل الوصول ويرجّع النظام فاضي |
| ٢ | **`MULTI_TENANT=1`** في `.env` | قرار نشر. الحارس الجديد (١.٢) هيمنع نسيانها |

> السياسات نفسها **مكتوبة بالكامل** وتوصيل الـJWT اللي كانت
> مستنياه **متعمول فعلًا** في `db_client.set_org`. الناقص هو
> التفعيل بس.

**التحقق بعد التفعيل** (من آخر ملف الهجرة):

```sql
SET ROLE alsaeb_api;
SET app.organization_id = '<شركة ب>';
SELECT count(*) FROM leads;   -- المتوقع: 0
SET app.organization_id = '<شركة أ>';
SELECT count(*) FROM leads;   -- المتوقع: ليدز الشركة دي بس
RESET ROLE;
```

---

#### ٢.٢ تلات قرارات مستنية حسين

| # | القرار | الوضع |
|---|---|---|
| ١ | **تغيير الاسم** | الاسم الجديد لسه ما اتحددش. الشغل: ٤٥٣ موضع في ١٢٢ ملف، فيهم أسماء كونتينرات داخلة في سكربتات النشر — يعني مش بحث واستبدال |
| ٢ | **المنع الشامل للفلوس على صائب** | الأدوات بتجيب الإيراد والعمولات وعائد الإعلانات، والحارس بيمنعه يتكلم فيهم. ده **قرار حسين** ومكتوب في البرومبت («الفلوس مش بابي، كلّم حسين»). لو النظام هيتباع لشركات تانية، صاحب كل شركة هيتوقع إن الوكيل يحلل أرقامه |
| ٣ | **ذاكرة صائب ٦ رسايل** | زيادتها سهلة، بس بتزوّد تكلفة كل سؤال. توازن مش عطل |

---

#### ٢.٣ مؤجّل بقرار — مش عطل

| البند | الحالة |
|---|---|
| **تفكيك `app.py`** (١٢,٧٩٢ سطر · ٢٧١ مسار) | فيه بداية تفكيك لـ`modules/` (٥ وحدات). ده مشروع لوحده |
| **٢١٨ استثناء صامت** | فيه سقّاطة بتمنع الزيادة. النزول تدريجي |
| **ربط الفواتير ببوابة الدفع** | الفواتير موجودة بالكامل، بس حالتها بتتغير لـ`paid` يدوي. سترايب مربوطة للاشتراكات بس (SaaS)، مش لتحصيل دفعات عملاء الشركة |

---

### ٣. خطوات النشر بالترتيب

```
١. git push                          (من ويندوز)
٢. bash /root/deploy.sh              (على السيرفر)
٣. الهجرات — بالترتيب ده بالظبط:
     a) 2026_08_13_rls_tenant_isolation.sql   (الجزء ١+٢ — آمن، مالوش أثر)
     b) 2026_09_07_rpc_tenant_scope.sql       (جديد)
٤. docker restart alsaeb-postgrest
```

الهجرتين **آمنتين لإعادة التشغيل بالكامل**، وفي آخر كل ملف
استعلامات تحقق شغّلها بعد الهجرة.

> ⚠️ الجزء ٣ من هجرة الـRLS (التفعيل) **مش** في القايمة دي عن قصد —
> شوف ٢.١.

---

### ٤. الملفات اللي اتلمست

| الملف | التغيير |
|---|---|
| `bot_agents.py` | + `money_guard()` والربط · − دالة مكررة ميتة |
| `core.py` | + `tenant_mode_is_unsafe()` والربط في `require_auth` |
| `agent_tools.py` | `run()` مابيسربش نص الخطأ الخام |
| `migrations/2026_09_07_rpc_tenant_scope.sql` | **جديد** — ٥ دوال |
| `tests/test_bot_money_guard.py` | **جديد** — ١١ اختبار |
| `tests/test_tenant_mode_guard.py` | **جديد** — ٥ اختبارات |
| `tools/silent_except_baseline.json` | ٢١٩ → ٢١٨ |

**ملاحظة على الاختبارات:** في الملفين الجداد فيه اختبارات بتثبت إن
الحراس **مش** بيرفضوا الحالات السليمة. من غيرها، حارس بيرفض كل حاجة
كان هينجح في باقي الاختبارات وهو كاسر النظام.

---

# مراجعة الوكيل — ١١ أغسطس

> *المصدر: `docs/AGENT_AUDIT_2026_08_11.md`*

## فحص شامل — وكيل «صائب»

> فحص كود كامل لـ`agent_brain.py` (٨١٩ سطر) و`modules/agent_chat.py` (٢٠٠ سطر).
> كل بند تحت اتفتح واتقرا. اللي مش متأكد منه مكتوب عليه.
> التاريخ: 2026-08-11

---

### ١. إيه هو صائب فعلاً

| | |
|---|---|
| **الملفات** | `agent_brain.py` (المخ) · `modules/agent_chat.py` (المسارات) |
| **المسارات** | ٥: `feed` · `chat` · `briefing` · `act` · `status` |
| **الموديل** | `ai_client.generate_text` — مفتاح واحد متاح في `.env` (OpenAI) |
| **الواتساب** | ❌ **مفيش أي اتصال** |
| **الأفعال المتاحة** | ٤: سحب · توزيع · تنبيه المستنيين · تقرير الواقفين |

#### الرد بيتبني إزاي

```
سؤال
  ↓
is_price_question()    ← فلوس؟ يتحوّل لحسين فوراً، الموديل مايشوفش السؤال
  ↓
_match_topic()         ← ٧ مواضيع بكلمات مفتاحية
  ↓
موضوع معروف؟ → رد ثابت من الداتابيز (مفيش موديل)
موضوع مجهول؟ → الموديل + `_facts_block` (أرقام حقيقية محقونة)
  ↓
حرس على **مخرَج** الموديل  ← لو خرج رقم فلوس، يتستبدل
```

---

### ٢. اللي **مبني صح** — ومتغيّرهوش

دي مش مجاملة، دي حاجات لو اتشالت هتوجع.

#### ٢.١ الحرس في الكود مش في البرومبت

`agent_brain.py:626` — بعد ما الموديل يرد، فيه فحص تاني على **مخرَجه**:

```python
if is_price_question(txt) and any(ch.isdigit() for ch in txt):
    return price_deflection()
```

ده الفرق بين نظام آمن ونظام بيتمنى. أي موديل ممكن يتلفّ عليه بالكلام؛ شرط `if` مايتلفّش عليه.

#### ٢.٢ مفيش صلاحيات خاصة

صائب بيشتغل بهوية اللي بيكلّمه. المندوب يشوف حركاته هو بس (`agent_chat.py:66`)، والأفعال محميّة بـ`@check_role(['admin','manager','owner'])`.

**فحصت شك كان عندي:** `/api/agent/chat` عليه `@rate_limit` بس من غير `@require_auth` ظاهر — بص شكله ثغرة. فتحت `core.rate_limit` ولقيته **بيلفّ `@require_auth` جوّاه**. مفيش ثغرة. (نفس النمط بتاع `require_permission` المكتوب في `CLAUDE.md`.)

#### ٢.٣ الأحكام على الموظفين بقواعد ثابتة

`employee_verdict` (سطر ٧٤٥) بيحكم بـ`if` مش بموديل — وده صح. الكلام ده بيتقال على ناس في شغلهم وممكن يتبني عليه قرار.

وفيه تفصيلة مهمة: بيفرّق بين **«مش شغّال»** و**«مش معاه شغل»**. الاتنين شكلهم واحد في الأرقام (صفر حركة)، والفرق بينهم هو الفرق بين اتهام عادل واتهام ظالم.

#### ٢.٤ التنفيذ بتأكيد + أثر باسم اللي وافق

`/api/agent/act` عليه `@audit_log('agent_action')`. الفعل بيتسجّل **باسم اللي دوس** مش باسم صائب.

---

### ٣. الثغرات — مرتّبة بالأهمية

#### ٣.١ 🔴 «اسحب» مابتشتغلش بالكتابة

`_TOPICS` (سطر ٤٣٦) فيه **٧ مواضيع**، و`distribute` هو **الوحيد** اللي بينتهي بزرار تنفيذ.

| اللي تكتبه | اللي بيحصل |
|---|---|
| «وزّع الليدز» | ✅ بيجهّز زرار توزيع |
| «اسحب الليدز» | ❌ مفيش موضيع اسمه reclaim — بيروح للموديل أو لرسالة «مش فاهم» |
| «وقف السحب» | ❌ مفيش مفهوم «إيقاف» خالص |
| «حلّل» | ❌ مفيش موضوع تحليل |

الفعل `reclaim_leads` **موجود ومتنفّذ** في `agent_chat.py:151` — بس الطريق الوحيد ليه إن الحارس يلاقي ليدز خاملة فيطلّع اقتراح وإنت تدوس. مافيش طريقة تطلبه إنت.

**يعني اللي إنت عايزه مش بناء من الصفر — ده ربط بين حاجتين موجودين.**

#### ٣.٢ 🔴 مفيش «وقف» ولا «تراجع»

مفيش أي مفتاح بيوقف عملية جارية أو يلغي فعل اتعمل. لو التوزيع اتنفّذ غلط، مفيش زرار يرجّعه.

ولا فيه مفتاح يقفل الحارس التلقائي مؤقتاً.

#### ٣.٣ 🟠 كل رد بيشغّل الحارس كامل

`suggestions()` (سطر ٣٤٥) بينده `lead_watchdog.run_watchdog(db, dry_run=True)` — ودي بتعمل:

- `find_unanswered_customers` (استعلام `whatsapp_messages`)
- `find_idle_leads` (٥٠٠ ليد)
- `reclaim_untouched_leads` جاف (٢٠٠ ليد)
- `find_inactive_employees` (استعلامين **لكل مندوب**)

و`suggestions` بتتنده من `/api/agent/briefing` ومن ٦ فروع في `answer()`. يعني **كل رسالة** بتكلّف الحارس كامل.

القياس المباشر من لوج السيرفر: `GET /api/agent/briefing` = **٤٣٩ مللي**.

#### ٣.٤ 🟠 الموديل بيتقاله إن النظام «خلص»

`_OMAR_SYSTEM` سطر ٥٤٨:

> «النظام خلص وشغّال ✅ — لو حد سأل «النظام خلص؟» قول أه بثقة»

ده كلام **ثابت في البرومبت** مش مقروء من الواقع. لو النظام وقع أو فيه بق، صائب هيقول «خلص» بثقة. والملف نفسه بيقول في أوله إن قاعدته الأولى «بيقول الحقيقة عن النظام».

`status_reply(db)` بيقرا الحالة الحقيقية — بس البرومبت بيتخطاه في الردود الحرة.

#### ٣.٥ 🟡 التوجيه بالكلمات هش

`_TOPICS` كلمات مفتاحية حرفية. «رجّع الليدز للبول» مافيهاش أي كلمة من القايمة. «مين مش شغّال؟» مافيهاش «مين شغال» بالظبط.

النتيجة: أسئلة معقولة بترد عليها «مش فاهم».

#### ٣.٦ 🟡 الذاكرة صفر

كل رسالة مستقلة. مفيش سياق محادثة. تقوله «وزّع» يقولك «دوس تحت»، تقوله «أيوة نفّذ» — مايعرفش إنت بتتكلم عن إيه.

---

### ٤. عن الواتساب — الوضع الحقيقي

**صائب مالوش أي اتصال بالواتساب.** فحصت `agent_brain.py` و`agent_chat.py` — الذكر الوحيد لكلمة whatsapp هو **قالب سرد** في `agent_brain.py:59` (جملة بيقولها لما موظف يبعت واتساب).

بوتات الواتساب (خالد · يوسف · سارة) منظومة **منفصلة تماماً** في `bot_agents.py` وبتشتغل على `bot_conversations`.

⚠️ **فالخوف مش واقع دلوقتي — بس هو خوف صح للمستقبل.** لو هنوصّله، لازم:

1. **قايمة أرقام مسموحة صريحة** من `employees` بدور admin/manager — وأي رقم بره القايمة **مايتردش عليه خالص** (مش رد مهذب — صمت).
2. **رقم مخصّص لصائب** غير رقم البوتات، عشان مايبقاش فيه احتمال يرد على عميل.
3. **الأفعال اللي بتغيّر بيانات ممنوعة من الواتساب** أو بتأكيد مزدوج. رسالة واتساب ممكن تتبعت بالغلط أو من موبايل مفتوح.
4. نفس فحص الدور بتاع اللوحة — الواتساب مايبقاش باب خلفي.

---

### ٥. خطة التطوير — مقسّمة بالأولوية

#### دفعة ١ — الأوامر بالكتابة (اللي طلبته)

1. **مواضيع جديدة:** `reclaim` · `stop` · `analyze` · `status_leads`
2. **كل أمر بيغيّر بيانات يرجّع زرار تأكيد** — نفس نمط `distribute` الموجود. صائب بيقترح والأونر بيقرر.
3. **مفتاح `pause_watchdog`** — يقفل السحب التلقائي لمدة محددة، بصف في `activity_feed` زي باقي الأقفال.

#### دفعة ٢ — يبقى أذكى

4. **كاش ٦٠ ثانية لـ`suggestions`** — يشيل ٤٣٩ مللي من كل رسالة
5. **الحالة الحقيقية في البرومبت** بدل «النظام خلص» الثابتة
6. **ذاكرة محادثة قصيرة** (آخر ٥ رسايل) عشان «أيوة نفّذ» تشتغل
7. **توسيع الكلمات المفتاحية** + السقوط على الموديل للتصنيف بدل «مش فاهم»

#### دفعة ٣ — الواتساب

8. قايمة أرقام مسموحة + رقم مخصّص + منع الأفعال المدمّرة

---

### ٦. اللي **مش** هعمله من نفسي

- **ما أدّيش صائب صلاحيات أعلى من اللي بيكلّمه.** ده باب خلفي حول `check_role`.
- **ما أخليش فعل يتنفّذ من كلمة من غير تأكيد.** التوزيع بيغيّر شغل ١٧ موظف في لحظة، والسحب بيشيل ليدز من إيد ناس. مفيش «تراجع».
- **ما أشيلش حرس الفلوس.**

---

# مراجعة الأداء — ١٠ أغسطس

> *المصدر: `docs/PERF_AUDIT_2026_08_10.md`*

## تقرير فحص: الهنج + السحب والتوزيع المتكرر

> ⚠️ **اتحدّث بعد الفحص على السيرفر.** التقرير الأصلي تحت اتكتب من
> الكود لوحده. بيانات السيرفر الحقيقية نفت تلات نقط منه — شوف
> «تصحيحات بعد بيانات السيرفر» و«اللي اتعمل» في آخر الملف.

> تاريخ الفحص: 2026-08-10 · فحص كود بس (مافيش وصول للسيرفر ولا للداتابيز)
> كل سطر تحت اتفتح واتقرا. اللي مش متأكد منه مكتوب عليه **يحتاج تأكيد**.

---

### الخلاصة في ٥ سطور

1. **مسار كرون واحد** (`/api/bot/followups/run`) بيعمل ٤ عمليات تقيلة في طلب واحد متزامن.
2. التوزيع والتصعيد عندهم **قفل يومي**، لكن **السحب (`run_watchdog` → `reclaim_untouched_leads`) مفيهوش أي قفل** — بيشتغل في كل ندهة للكرون.
3. لو الكرون بيجري كل دقيقة (وده اللي بتشوفه)، فالسحب + ٤٠ إشعار بيتكرروا كل دقيقة.
4. أخطر مصدر لهنج السيرفر: تعيين **ليد واحد** ممكن يسحب لحد **٢٥٠ ألف صف** من `actions_log` عبر HTTP.
5. المتصفح بيتجمّد لأن `admin.html` **٨٩١ كيلوبايت** + ٦ مراقبين على `document.body` + ٥ لوبات polling مش بتتوقف أبداً.

---

### أولاً — «الايجنت بيسحب ويوزع كل دقيقة»

#### السلسلة كلها في طلب واحد

`modules/messaging.py:370` — `POST /api/bot/followups/run`:

```
١. run_followups()          → بيبعت واتساب في loop متزامن، من غير سقف
٢. _run_auto_distribute()   → توزيع الليدز        [قفل يومي ✅]
٣. lead_watchdog.run_watchdog(db)  → السحب + ٤٠ إشعار   [مفيش قفل ❌]
٤. _run_target_escalation() → سحب تاني (سلّم الحدود)  [قفل يومي ✅]
```

#### الأقفال — مين محمي ومين لأ

| العملية | المكان | القفل |
|---|---|---|
| التوزيع التلقائي | `modules/messaging.py:509` | ✅ صف يومي في `activity_feed` (`_DISTRIBUTE_EVENT`) |
| سلّم الحدود (سحب) | `modules/messaging.py:631` | ✅ صف يومي (`_TARGET_EVENT`) |
| **حارس الليدز (سحب)** | `lead_watchdog.py:422` | ❌ **مفيش أي قفل** |
| **تنبيهات الحارس** | `lead_watchdog.py:452-462` | ❌ مفيش dedupe — نفس الليد بيتنبّه كل ندهة |
| **`/api/leads/followup-sweep`** | `app.py:1269` | ❌ مفيش قفل — بيسحب ويعيّن ٢٠٠ ليد في الندهة |

**النتيجة:** كل ندهة للكرون =
`reclaim_untouched_leads` (لحد ٢٠٠ ليد) + لحد `MAX_ALERTS=40` push notification.
كرون كل دقيقة = ٤٠ إشعار في الدقيقة لكل مندوب + سحب متكرر.

#### حاجة مطمّنة

- `followup_deadline` بيتكتب **يدوي بس** (`app.py:1260`) — يعني `followup-sweep`
  مش بيعمل لوب لانهائي مع نفسه.
- `AUTO_DISTRIBUTE` و`TARGETS_ENFORCE` مطفيين افتراضياً في الكود؛ بيتشغّلوا من `.env`.

#### 🔴 محتاج منك تأكيد

الكرون نفسه مش في الريبو. شغّل ده على السيرفر:

```bash
ssh root@169.58.27.253
crontab -l
cat /root/alsaeb-cron.sh
grep -E 'TARGETS_ENFORCE|AUTO_DISTRIBUTE|AUTO_DISTRIBUTE_FLOOR|WATCHDOG_' /root/gamified-crm/.env
docker logs alsaeb-crm --tail 300 | grep -i 'watchdog\|distribut\|sweep'
```

لو الجدولة `* * * * *` بدل `0 * * * *` — دي السبب المباشر، والإصلاح سطر واحد.

---

### ثانياً — هنج السيرفر

مرتّبين بالأثر الفعلي.

#### ١. تعيين ليد واحد = ٢٥٠ ألف صف 🔴🔴

`app.py:8374` `_auto_assign_lead()` بيلف على ١٠ مناديب وبينده لكل واحد
`sales_targets.is_on_hold()` (`sales_targets.py:345`). وكل ندهة بتعمل:

| الدالة | المكان | التكلفة |
|---|---|---|
| `_open_leads` | `sales_targets.py:286` | استعلام count |
| `compute_daily_baseline` | `sales_targets.py:128` | **`.limit(20000)` على `actions_log`** — **من غير أي كاش، بتتحسب من الأول لكل مندوب** |
| `_work_started_days_ago` | `sales_targets.py:244` | استعلام |
| `agent_days_below` | `sales_targets.py:179` | **`.limit(5000)` على `actions_log`** |

**١٠ مناديب × ٢٥,٠٠٠ صف = ٢٥٠,٠٠٠ صف JSON عبر PostgREST لتعيين ليد واحد.**

ولو جت ٣ ليدز من الويبهوك مع بعض، ده بيقفل ٣ threads من الـ٣٢ الموجودين لدقايق.
نفس المشكلة بالظبط في `_run_auto_distribute` (`modules/messaging.py:559`) بس على
**كل** المناديب مش ١٠.

> ⚠️ بيشتغل بس لو `TARGETS_ENFORCE=1`. لو مطفي، `is_on_hold` بترجع `False` فوراً.

#### ٢. تقرير الموظفين بيصفّح كل الليدز 🔴

`app.py:3132` `/api/admin/employees/report` فيه `while True` بيجيب الليدز
**١٠٠٠ في المرة لحد ما يخلصوا**. مع ~١٠ آلاف ليد = **١٠+ round trips متتالية**
في طلب واحد.

والواجهة بتنده المسار ده في `ensureAgentsPanel` (`templates/admin.html:6395`)
**كل ما تفتح شاشة الليدز**.

#### ٣. thread جديد على كل طلب بيغيّر حالة 🟠

`app.py:9460` `@app.after_request _admin_action_notify` — على كل
POST/PATCH/DELETE بيعمل `Thread(...).start()` جديد. الثريد بيعمل insert في
`activity_feed` + `send_push_to_employee` لكل أدمن (واللي هي كمان بتفتح ثريد
تاني — `core.py:698`). مفيش pool ولا سقف ولا queue.

#### ٤. `check_role` بيستعلم على كل طلب 🟠

`core.py:490` — كل مسار عليه `@check_role` بيعمل استعلام `employees` من غير
كاش. مقارنة: `_is_user_locked` (`core.py:406`) معاه كاش ٣٠ ثانية،
و`_verify_token_cached` معاه ٥ دقايق. ده الوحيد اللي اتنسي.

#### ٥. إعدادات gunicorn 🟠

`Dockerfile` — `-w 4 --threads 8` من غير:

- `--timeout` (الافتراضي ٣٠ ثانية) → أي طلب أتقل من كده بيموّت الـworker
- `--max-requests` / `--max-requests-jitter` → مفيش recycle، والكاشات في
  الذاكرة (`_token_cache`, `_last_seen_throttle`, `_locked_cache`,
  `_admin_push_throttle`, `_act_role_cache`) بتكبر من غير حد

#### ٦. N+1 في مسارات بعينها 🟡

٢٧ لوب فيها استعلامات جوّه. الأهم:

| المسار | السطر | المشكلة |
|---|---|---|
| `/api/leads/followup-sweep` | `app.py:1302` | لكل ليد: استعلام actions + استعلام حِمل كل المرشحين + استعلام اسم |
| مسار جماعي على الليدز | `app.py:4525` | `for lid in lead_ids:` — استعلام لكل ليد |
| تقرير الحملات | `app.py:4392` | استعلام count لكل حملة |
| `find_inactive_employees` | `lead_watchdog.py:329` | استعلامين لكل مندوب |

#### ٧. إرسال واتساب متزامن في لوب 🟡

`modules/messaging.py:382` — `whatsapp_client.send_text()` جوّه `for` من غير
سقف عدد. كل رسالة = HTTP call لميتا. ١٠٠ متابعة = دقايق والـthread مقفول.

---

### ثالثاً — تجمّد المتصفح

#### ١. حجم الصفحة 🔴

`templates/admin.html` = **٨٩١ كيلوبايت** ملف واحد، + ~٢٥ ملف JS/CSS منفصل
(منهم `i18n-dict.js` ٧٨ كيلوبايت). الـparse والـDOM لوحدهم تقال على أي جهاز
متوسط.

#### ٢. Polling مش بيتوقف أبداً 🔴

| اللي بيندهه | المدة | بيتلغي؟ |
|---|---|---|
| `static/js/notify-poll.js:48` | ١٥ ث | ❌ **مفيش `clearInterval` في الملف خالص** |
| `static/js/session-persist.js` | — | ❌ مفيش clear |
| `admin.html:8721` (الـfeed) | ٨ ث | ⚠️ بيتلغي **بس** لو ضغطت على عنصر `[data-nav]`. أي navigation تاني (hash / زرار الرجوع) بيسيبه شغّال للأبد |
| `admin.html:5521` (المتصلين) | ٣٠ ث | ❌ مابيتلغيش لما تسيب الصفحة |
| `admin.html:11017` (QR واتساب) | ٣ ث | يحتاج مراجعة |

يعني تبويب مفتوح ساعة = آلاف الطلبات على السيرفر من مستخدم واحد قاعد ساكت.

#### ٣. ٦ مراقبين على `document.body` بـ`subtree:true` 🟠

| الملف | السطر | الحماية |
|---|---|---|
| `admin.html` (smart-select) | 14082 | rAF، بس بيعمل `scan(document)` كامل — `querySelectorAll` على كل الصفحة |
| `static/js/polish.js` | 21 | rAF ✅ |
| `static/js/quick-actions.js` | 51 | ❌ من غير throttle |
| `static/js/i18n.js` | 57 | بيخرج بدري لو اللغة عربي ✅ |
| `static/js/dashboard.js` | 10, 11 | ❌ من غير throttle |
| `static/js/attendance-boost.js` | 24 | rAF ✅ |

كل `innerHTML =` لجدول ليدز بيولّع الستة دول مع بعض.

#### ٤. طلبات ضخمة من الواجهة 🟡

`admin.html:10553` — `api('/api/listings?per_page=2000')` لشاشة الخريطة.
وكمان `per_page=300` في مكانين و`per_page=200` في أربعة.

#### ٥. الرندر كله string concat + innerHTML 🟡

مئات الصفوف بتتبني كسترنج وتتحقن مرة واحدة. مفيش virtualization ولا
`DocumentFragment`.

---

### خطة الإصلاح — مرتّبة بالعائد

#### دفعة ١ — يوقّف النزيف (تغييرات صغيرة، أثر كبير)

1. **قفل يومي على `run_watchdog`** — نفس نمط `_DISTRIBUTE_EVENT` بالظبط.
2. **dedupe للتنبيهات** — ماتبعتش لنفس `lead_id` أكتر من مرة في اليوم.
3. **قفل على `/api/leads/followup-sweep`**.
4. **كاش لـ`compute_daily_baseline`** — القيمة دي واحدة للفريق كله وبتتغيّر مرة
   في اليوم. كاش في الذاكرة ٦٠ دقيقة بيشيل ٩٥٪ من حِمل البند (١) و(٢) فوق.
5. **كاش لـ`check_role`** — ٣٠-٦٠ ثانية، زي `_is_user_locked`.
6. **`--timeout 60 --max-requests 1000 --max-requests-jitter 100`** في `Dockerfile`.
7. **الكرون كل ساعة مش كل دقيقة** (بعد ما تأكّد من `crontab -l`).

#### دفعة ٢ — الواجهة

8. **إلغاء كل التايمرات عند تغيير الشاشة** — سجل مركزي للتايمرز و`navigate()`
   بينضّفه. ده أهم إصلاح فرونت إند.
9. **وقف الـpolling لما التبويب مخفي** — `document.visibilityState`.
10. **دمج مراقبي `document.body`** في مراقب واحد مـthrottled.
11. **`per_page=2000` → تحميل حسب حدود الخريطة**.

#### دفعة ٣ — الاستعلامات

12. **`/api/admin/employees/report`** → RPC واحدة في PostgreSQL
    (`GROUP BY assigned_to, status`) بدل الـ`while True`.
13. **`_auto_assign_lead`** → احسب الـbaseline والـon-hold مرة واحدة برّه اللوب.
14. **`followup-sweep`** → احسب حِمل كل المناديب مرة واحدة قبل اللوب.
15. **`_admin_action_notify`** → queue واحد + worker ثابت بدل thread لكل طلب.

---

### ملاحظات

- `.env` اللي في الريبو هو نسخة التطوير (مافيهاش `LOCAL_POSTGREST_URL` ولا
  `CRON_SECRET` ولا `TARGETS_ENFORCE`). كل الاستنتاجات عن الإعدادات محتاجة
  تأكيد من `.env` بتاع السيرفر.
- `pytest` و`ruff` ماتشغّلوش هنا (مش متثبتين في الساندبوكس) — شغّلهم من ويندوز.
- الفهارس على `leads` سليمة (`schema_local.sql:246-260`) — المشكلة مش فهارس
  ناقصة، المشكلة عدد الاستعلامات وحجم الصفوف المسحوبة.

---

## تصحيحات بعد بيانات السيرفر (2026-08-10)

قياس فعلي من `169.58.27.253`:

```
activity_feed  1,478   ·  leads  10,486
actions_log      571   ·  whatsapp_messages  17
```

| اللي كان مكتوب فوق | الحقيقة على السيرفر |
|---|---|
| «٢٥٠ ألف صف من `actions_log` لكل تعيين ليد» | `actions_log` فيه **٥٧١ صف**. الـ`limit(20000)` بترجّع ٥٧١. الحِمل ده **مش موجود** — بس التكرار (١٠ استعلامات بنفس النتيجة) حقيقي واتصلّح بالكاش. |
| «`activity_feed` متضخّم ومحتاج فهرس مركّب» | ١,٤٧٨ صف، والاستعلام `EXPLAIN ANALYZE` بيقول **٠.١٥ مللي ثانية**. الفهارس الحالية كفاية. **مافيش migration.** |
| «الكرون كل دقيقة» | `crontab -l`: `followups` كل ساعة، `escalations` كل ١٥ دقيقة (تذكيرات handoff بس، مافيهاش سحب). |

**السبب الحقيقي اللي البيانات كشفته:** `/api/my/notifications` كان بياخد
٣٠٠-٥٠٠ مللي — مش من الداتابيز (٠.١٥ مللي) لكن من **نداء شبكة لـSupabase**
للتحقق من التوكن. ١٤٣ نداء في ٥٠٠٠ سطر لوج، بمعدل **واحد كل دقيقتين**،
لأن TTL كان ٥ دقايق × ٤ workers لكل واحد كاش لوحده. والواجهة بتنده على
المسار ده كل ١٥ ثانية لكل مستخدم.

الإعدادات المؤكّدة من `.env`: `TARGETS_ENFORCE=1` · `AUTO_DISTRIBUTE=1` ·
`AUTO_DISTRIBUTE_FLOOR=50` · `WATCHDOG_MAX_ALERTS=15`.

---

## اللي اتعمل

٩ ملفات · ٤٤٢ سطر مضاف · **مافيش migration** · `pytest` كله أخضر · `ruff` نضيف.

#### الباك إند

| # | الملف | التغيير | ليه |
|---|---|---|---|
| ١ | `core.py` | `_TOKEN_CACHE_TTL` من ٥ دقايق لـ**٤٥ دقيقة** (`TOKEN_CACHE_TTL` في البيئة) | يشيل ~٩٠٪ من نداءات Supabase |
| ٢ | `core.py` | `_cap_by_token_exp()` — الكاش بيتقصّ على `exp` بتاع التوكن | اللي بيخلّي TTL الطويل آمن: توكن منتهي مايعديش |
| ٣ | `core.py` | كاش دور ٦٠ ثانية (`_role_of`) بيستخدمه `check_role` و`_my_role` و`has_permission` | كان استعلام `employees` على كل طلب — الوحيد اللي مكانش متكاشش |
| ٤ | `app.py` | `invalidate_role_cache()` بعد تغيير دور موظف | الترقية تسري فوراً مش بعد دقيقة |
| ٥ | `sales_targets.py` | كاش ساعة لـ`compute_daily_baseline` | كان بيتحسب مرة لكل مندوب جوّه لوب — نفس النتيجة ١٠ مرات |
| ٦ | `lead_watchdog.py` | `run_watchdog(reclaim=...)` | فصل السحب (فعل) عن التنبيه (قراءة) |
| ٧ | `modules/messaging.py` | قفل يومي للسحب (`watchdog_reclaim`) + dedupe للتنبيهات (`watchdog_alert`) | السحب كان بيجري ٢٤ مرة/يوم، والتنبيه بيتكرر لنفس الليد كل ساعة |
| ٨ | `app.py` | `followup-sweep`: حِمل المناديب بيتحسب **مرة واحدة** قبل اللوب | كان استعلام كل الليدز المفتوحة **لكل ليد** — ٢٠٠ × ١٠ آلاف صف |
| ٩ | `app.py` | طابور محدود (٥٠٠) + عامل واحد بدل `Thread` لكل طلب | كان ثريد جديد على كل POST/PATCH/DELETE من غير سقف |
| ١٠ | `app.py` | صفحة تقرير الموظفين ١٠٠٠ → ١٠,٠٠٠ | ١١ ذهاب وعودة بقوا ٢ |
| ١١ | `Dockerfile` | `--timeout 90 --graceful-timeout 30 --max-requests 1000 --max-requests-jitter 100` | الافتراضي ٣٠ ث كان بيقتل الـworker وسط إرسال الواتساب |

#### الفرونت إند

| # | الملف | التغيير |
|---|---|---|
| ١٢ | `notify-poll.js` | ١٥ ث → **٦٠ ث**، وبيقف خالص لما التبويب يتخفي |
| ١٣ | `admin.html` | سجل تايمرات مركزي — `navigate()` بينضّف كل تايمرات الشاشة، والتايمرات بتقف مع `visibilitychange` |
| ١٤ | `admin.html` | الـfeed ٨ ث → ٢٠ ث، والليسنر القديم (اللي كان بيلغي بالكليك بس) اتشال |
| ١٥ | `admin.html` | smart-select: بيفحص العناصر المضافة بس بدل `querySelectorAll` على الصفحة كلها |

#### الاختبارات

| # | الملف | التغيير |
|---|---|---|
| ١٦ | `tests/conftest.py` | fixture `autouse` بينضّف كاش الدور وكاش الأساس قبل وبعد كل اختبار |

#### اللي **ما**اتعملش وليه

- **فهرس مركّب على `activity_feed`** — الاستعلام ٠.١٥ مللي. مش مشكلة.
- **تحويل تقرير الموظفين لـRPC** — ١٠ آلاف ليد بس، وتكبير الصفحة كفاية. الـRPC كان هيحتاج migration من غير عائد.
- **قفل يومي على `followup-sweep`** — المسار ده بيمسح المؤقّت بعد ما يتصرّف، فهو **مايقدرش** يعيد نفس الليد. القفل كان هيأخّر متابعة مشروعة. اتصلّح الـN+1 جوّاه بدل كده.
- **تغيير `per_page=2000` في الخريطة** — تحميل حسب حدود الخريطة تغيير سلوك مش أداء. سايبها.
- **دمج مراقبي الـDOM** — لما فتحتهم لقيت خمسة منهم مربوطين بعنصر واحد (`#leads-body`، `#dash-quick-stats`، `#pipeline-cards`) مش بالصفحة كلها، وتلاتة منهم متـthrottled أصلاً. الوحيد اللي كان بيفحص الصفحة كلها هو smart-select — واتصلّح (بند ١٥).

#### تغيير سلوك يستاهل الانتباه

تنبيهات الحارس بقت بتتسجّل كمان في `activity_feed` (`watchdog_alert`)،
يعني المندوب هيشوفها في لوحة الإشعارات مش بس كـpush. ده مقصود — هو
اللي بيمنع التكرار، وفايدته الجانبية إن فيه أثر لكل تنبيه اتبعت.

---

# سياسة الأمان

> *المصدر: `SECURITY.md`*

## سياسة الأمان — AlSaeb CRM

### الإبلاغ عن ثغرة

ابعت على **heshamhussin961@gmail.com** بعنوان يبدأ بـ`[SECURITY]`.

متفتحش issue عامة على GitHub لثغرة أمنية. الريبو خاص، بس الـissues
بتوصل لكل حد عنده وصول، والثغرة المفتوحة بتبقى معروفة قبل ما تتقفل.

في الرسالة حاول تحط: المسار المتأثر، خطوات إعادة الإنتاج، وإيه اللي
قدرت توصله فعلاً. لقطة شاشة أو طلب `curl` بيوفّروا وقت كتير.

الرد المتوقع خلال **٧٢ ساعة**. الثغرات اللي بتكشف بيانات عملاء أو
مستندات شخصية بتتعامل كأولوية قصوى.

### اللي بيتعامل كثغرة

- الوصول لبيانات ليد أو موظف من غير صلاحية (BOLA / IDOR)
- تخطي فحص الدور على مسار إداري
- الوصول لمستند شخصي (جواز/هوية/عقد) من غير توقيع صالح
- حقن سكربت (XSS) في أي واجهة
- تسريب مفتاح خدمة أو سر في الرد أو في الريبو
- تخطي التوثيق أو انتحال هوية مستخدم تاني

### اللي مش بيتعامل كثغرة

- نتايج ماسحات آلية من غير إثبات استغلال فعلي
- `unsafe-inline` و`unsafe-eval` في الـCSP — دي مقيّدة معروفة لأن
  مفيش خطوة بناء (Tailwind CDN بيولّد ستايل وقت التشغيل). الحل
  الحقيقي هو build step، مش تعديل الهيدر.
- هجمات محتاجة وصول فعلي للسيرفر أو لجهاز مستخدم مسجّل دخول
- انعدام rate limit على مسار قراءة عادي

### الطبقات الحالية

| الطبقة | الحالة |
|---|---|
| التوثيق | JWT من Supabase، `@require_auth` على كل مسار بيانات |
| الصلاحيات على الدور | `@check_role` / `@require_permission` |
| الصلاحيات على الكائن | `lead_guard` — الليد لصاحبه أو الأدمن أو شريك نشط |
| المستندات الشخصية | روابط موقّعة HMAC، صلاحية محدودة، nginx بيمرّرها لفلاسك |
| رفع الملفات | قايمة امتدادات مسموحة + قايمة منع + حد حجم لكل فئة |
| CSRF | هيدر مطلوب على كل طلب بيغيّر حالة |
| سجل التدقيق | `admin_audit_log` مع تنقية الحقول الحسّاسة |
| تحديد المعدل | `@rate_limit` على المسارات الحساسة (استخدم `RATE_LIMIT_BACKEND=db` في الإنتاج) |

### قبل كل نشر

```bash
python tools/audit_security.py          # فحص جزئي للكود
python tools/check_csp.py               # الـCSP مطابق للمصادر الفعلية
bash  tools/server_check.sh             # فحص النظام الشغّال (على السيرفر)
```

وفي CI: `pip-audit` و`bandit` و`gitleaks` بيشتغلوا على كل push.

### متغيّرات بيئة مطلوبة للأمان

| المتغيّر | لو ناقص |
|---|---|
| `FILE_SIGN_KEY` | السيرفر مش هيقوم في الإنتاج — روابط المستندات مش محميّة من غيره |
| `POSTGREST_JWT_SECRET` | حاوية PostgREST مش هتقوم |
| `LOCAL_PG_PASSWORD` | الحاويات مش هتقوم |
| `CRON_SECRET` | مسارات المهام المجدولة بترفض الطلبات |
| `RATE_LIMIT_BACKEND=db` | الحد بيبقى لكل عامل — يسمح بأربع أضعاف مع 4 workers |

---

# الشغل من أي مكان

> *المصدر: `REMOTE_SETUP.md`*

## دليل الشغل من أي مكان (سفر / لاب توب تاني)

الملف ده فيه كل اللي محتاجه عشان تشتغل على المشروع من أي جهاز، من غير
ما تفك الهارد ولا تنقل ملفات بإيدك.

> **القاعدة الأساسية:** الكود كله على GitHub. الحاجة الوحيدة اللي **مش**
> على GitHub هي ملفات كلمات السر — ودي بتتسحب من السيرفر مباشرة.

---

### أول مرة بس — تجهيز الجهاز الجديد

#### ١. البرامج المطلوبة

نزّلهم بالترتيب ده:

| البرنامج | الرابط | ليه |
|---|---|---|
| **Git** | https://git-scm.com/download/win | تنزيل الكود ورفعه |
| **Node.js** (نسخة LTS) | https://nodejs.org | الواجهة وبناء التطبيق |
| **Python 3.11+** | https://www.python.org/downloads/ | السيرفر |
| **VS Code** | https://code.visualstudio.com | محرر الكود |

> ⚠️ وقت تثبيت Python، **علّم على `Add Python to PATH`** في أول شاشة.
> لو نسيت، الأوامر مش هتشتغل ولازم تعيد التثبيت.

#### ٢. نزّل الكود

افتح PowerShell واكتب:

```powershell
cd C:\
git clone https://github.com/heshamhussin961-design/gamified-crm.git
cd gamified-crm
```

#### ٣. اسحب ملفات كلمات السر من السيرفر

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

#### ٤. ثبّت المكتبات

```powershell
pip install -r requirements.txt
npm install
cd apps\mobile
npm install
cd ..\..
```

#### ٥. سجّل دخول على EAS (لبناء التطبيق)

```powershell
npx eas-cli login
```

الحساب: **etch.2002**

> لو ظهرلك خطأ `running scripts is disabled`، شغّل ده مرة واحدة:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```

---

### الشغل اليومي

#### قبل ما تبدأ — دايمًا

```powershell
git pull
```

بيجيب آخر التعديلات. **ماتنساهاش**، وإلا هتشتغل على نسخة قديمة.

#### بعد ما تخلص — دايمًا

```powershell
git add .
git commit -m "وصف التعديل"
git push
```

#### تشغيل السيرفر محليًا للتجربة

```powershell
python app.py
```

بعدها افتح المتصفح على: `http://localhost:5000`

#### فحص الواجهة قبل الرفع

```powershell
npm run check
```

بيتشغّل تلقائيًا مع `git push` كمان. لو طلّع أخطاء، **صلّحها قبل ما ترفع**.

---

### النشر على السيرفر الحقيقي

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

### بناء تطبيق الموبايل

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

### معلومات السيرفر

| الحاجة | القيمة |
|---|---|
| الآي بي | `169.58.27.253` |
| المستخدم | `root` |
| مجلد المشروع | `/root/gamified-crm` |
| أمر النشر | `bash /root/deploy.sh` |
| الموقع | https://al-saeb-crm.online |

#### أوامر مفيدة على السيرفر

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

### الطريقة التانية: تشتغل على السيرفر مباشرة من VS Code

مفيدة لو عايز تعدّل حاجة سريعة من أي جهاز من غير تجهيز.

1. في VS Code، نزّل إضافة **Remote - SSH**
2. `Ctrl+Shift+P` → اكتب `Remote-SSH: Connect to Host`
3. اكتب: `root@169.58.27.253`
4. افتح فولدر `/root/gamified-crm`

**⚠️ خد بالك:** ده السيرفر الحقيقي اللي الفريق شغال عليه. أي غلطة
تظهر للكل على طول. ومش هتقدر تبني التطبيق من هناك (البناء محتاج
حساب EAS على جهازك).

---

### لو حصلت مشكلة

| المشكلة | الحل |
|---|---|
| `python` مش متعرّف | ثبّت Python تاني وعلّم على "Add to PATH" |
| `npx` بيقول scripts disabled | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `scp` مش شغال | استخدم **Git Bash** بدل PowerShell |
| السيرفر المحلي مش بيشتغل | اتأكد إن ملف `.env` موجود في الفولدر الرئيسي |
| `git push` مرفوض | اعمل `git pull` الأول وبعدين `push` |
| التطبيق بيكرش بعد تعديل | `cd apps\mobile && npx expo-doctor` |

---

### قائمة تأكيد قبل السفر ✈️

- [ ] `git push` — كل الشغل مرفوع
- [ ] جرّبت `git clone` على اللاب توب **وانت لسه هنا**
- [ ] سحبت الـ٣ ملفات من السيرفر ونسختها في مكان آمن
- [ ] `python app.py` اشتغل على اللاب توب
- [ ] `npx eas-cli login` نجح
- [ ] باسورد السيرفر معاك

---

# Gateway README

> *المصدر: `gateway/README.md`*

## 📲 AlSaeb WhatsApp Gateway (Baileys)

سيرفر Node منفصل بيمسك جلسة WhatsApp-Web لكل حساب مربوط، وبيبرّدج الرسائل للـ Flask CRM.

> ⚠️ **غير رسمي** — بيستخدم بروتوكول واتساب ويب (Baileys). استخدم رقم مخصّص؛ في خطر حظر الرقم مع الأتمتة الكثيفة.

---

### التشغيل محلياً

```bash
cd gateway
cp .env.example .env        # واملأ WA_GATEWAY_SECRET (لازم يطابق اللي في Flask .env)
npm install
npm start                   # يشتغل على :8088
```

### التشغيل بـ Docker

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

### كيف يشتغل

1. الـ CRM ينده `POST /accounts/:id/start` → الـ gateway يبدأ جلسة ويطلّع QR.
2. الأدمن يجيب الـ QR من `GET /accounts/:id/qr` ويمسحه من واتساب الموبايل (الأجهزة المرتبطة).
3. أول ما يتربط: يبعت `status=connected` + الرقم للـ Flask، ويسحب كل الشاتات → `/api/wa/gateway/history` للتحليل.
4. أي رسالة واردة → `/api/wa/gateway/inbound` (الـ Flask يوجّهها للبوت ويرد).
5. الإرسال: `POST /accounts/:id/send {to, text | media}`.

### الـ API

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

### متغيرات البيئة

| المتغير | الوصف |
|--------|-------|
| `PORT` | منفذ السيرفر (افتراضي 8088) |
| `FLASK_URL` | عنوان الـ CRM |
| `WA_GATEWAY_SECRET` | سر مشترك مع Flask |
| `WA_SESSIONS_DIR` | مجلد جلسات الحسابات |
| `LOG_LEVEL` | مستوى الـ logs |

### تنبيهات للإنتاج
- خلي رقم مخصّص (مش شخصي)، وابدأ بإرسال خفيف (warm-up).
- متعملش إرسال جماعي — أكبر سبب للحظر.
- خلي الـ `sessions/` على volume دائم + backup.

---

# Mobile README

> *المصدر: `apps/mobile/README_البناء.md`*

## تطبيق AlSaeb CRM — نسخة Expo (أندرويد + آيفون)

كل الشغل ده من **الويندوز** — مفيش أي حاجة تحتاج Mac. البناء بيتم على سحابة Expo (EAS).

---

### أولًا: تجربة سريعة على موبايلك (دقيقتين، مجاني)

ده أسرع اختبار — بيشغّل التطبيق على موبايلك مباشرة من غير أي بناء.

1. نزّل تطبيق **Expo Go** من جوجل بلاي / آب ستور على موبايلك
2. على اللاب توب، افتح PowerShell في مجلد المشروع:

```powershell
cd "F:\cyber tools\CRM\AlSaebExpo"
npm install
npx expo start
```

3. هيطلع **QR code** — امسحه من تطبيق Expo Go (أندرويد) أو الكاميرا (آيفون)
4. التطبيق هيفتح على موبايلك فورًا — جرّب الدخول والليدز والمشاريع

> لو ظهر أي خطأ في الشاشة، صوّره وابعتهولي.

---

### ثانيًا: بناء ملف نهائي للمتاجر (APK / IPA)

#### مرة واحدة: تجهيز

```powershell
npm install -g eas-cli
eas login          # اعمل حساب Expo مجاني لو مش عندك
```

#### بناء أندرويد (APK للتجربة)

```powershell
cd "F:\cyber tools\CRM\AlSaebExpo"
eas build -p android --profile preview
```

بعد ~15 دقيقة هيديك **لينك تحميل APK** — سطّبه على أي موبايل أندرويد.

#### بناء آيفون (IPA) — من الويندوز، من غير Mac

```powershell
eas build -p ios --profile preview
```

- أول مرة هيسألك عن حساب **Apple Developer** ($99/سنة)
- EAS بيبني على سحابته (فيها Mac) ويوقّع التطبيق — **إنت مش محتاج Mac خالص**
- بعد ~20 دقيقة هيديك ملف IPA جاهز

#### الرفع للمتاجر مباشرة

```powershell
eas submit -p android    # لجوجل بلاي
eas submit -p ios        # لآب ستور
```

---

### الشاشات الموجودة

- تسجيل الدخول (Supabase)
- العملاء + إضافة عميل
- تفاصيل العميل: اتصال / واتساب / تغيير الحالة / ملاحظات
- المشاريع (أوف-بلان بالصور والأسعار وخطط السداد)
- المهام
- الشراكات
- حسابي + الحضور
- الإشعارات

كله عربي RTL، ويتصل بنفس السيرفر: `al-saeb-crm.online`

---

# Desktop README

> *المصدر: `apps/desktop/README.md`*

## AlSaeb CRM — برنامج الويندوز (Electron)

برنامج Desktop بيلف السيستم كله (الأدمن + المندوب + اللعبة 3D + الخريطة) ويتصل بالسيرفر بتاعك.

### أول مرة بس — تجهيز جهازك
1. نزّل Node.js LTS من https://nodejs.org (لو مش متسطب)

### بناء البرنامج (exe)
افتح PowerShell جوه فولدر `desktop`:

```powershell
npm install
npm run dist
```

هتلاقي ملف التسطيب هنا: `desktop/dist/AlSaeb CRM Setup 1.0.0.exe`
وزّعه على أي حد في الفريق — يسطّبه عادي زي أي برنامج.

### تجربة سريعة بدون بناء
```powershell
npm install
npm start
```

### أول تشغيل
البرنامج هيطلب رابط السيرفر (مثلاً `https://crm.alsaeb.com`) — بيتحفظ مرة واحدة.
من القايمة فوق تقدر تنقل بين: الأدمن / المندوب / اللعبة / الخريطة، أو تغيّر رابط السيرفر.

### ملاحظات
- الأيقونة: `icon.png` — استبدلها بلوجو الشركة لو حبيت (256×256 أو أكبر).
- التحديثات: أي تعديل في السيستم على السيرفر بيوصل للبرنامج فوراً (مفيش حاجة محتاجة إعادة بناء إلا لو غيّرت ملفات فولدر desktop نفسه).
