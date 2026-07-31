<p align="center">
  <img src="https://img.shields.io/badge/Flask-Backend-blue?style=for-the-badge&logo=flask" />
  <img src="https://img.shields.io/badge/PostgreSQL-Database-336791?style=for-the-badge&logo=postgresql" />
  <img src="https://img.shields.io/badge/WhatsApp-API-25D366?style=for-the-badge&logo=whatsapp" />
  <img src="https://img.shields.io/badge/AI-Gemini%20%7C%20Claude%20%7C%20OpenAI-FF6600?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Three.js-3D%20Engine-000000?style=for-the-badge&logo=threedotjs" />
</p>

# AlSaeb CRM - Lead Hunter

> A gamified CRM system that transforms daily sales operations into an RPG experience with XP, levels, coins, quests, leaderboards, and competitions.

**Live:** [https://al-saeb-crm.online](https://al-saeb-crm.online)

---

## Overview

AlSaeb CRM (a.k.a. "Lead Hunter") is a full-featured Customer Relationship Management system designed for real estate sales teams. It combines professional CRM functionality with RPG-style gamification to boost team productivity and engagement.

### Key Features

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

## Tech Stack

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

## Security (9/10)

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

## Quick Start

### Prerequisites
- Python 3.10+
- Supabase project for auth (free tier works)
- PostgreSQL + PostgREST for CRM data (or leave `LOCAL_POSTGREST_URL` empty to run Supabase-only)
- `.env` file (see `env.example`)

### Installation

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

### Docker

```bash
docker compose up --build
```

### Production Deployment

```bash
# Gunicorn (4 workers, 8 threads)
gunicorn app:app -w 4 --threads 8 -b 0.0.0.0:5003

# With Nginx reverse proxy + Certbot SSL
```

---

## Commands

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

## Project Structure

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

## Database Architecture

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

## API Endpoints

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

## License

Copyright (c) 2026 **Hesham Hussin** - All Rights Reserved.

This software is proprietary. See [LICENSE](LICENSE) for details.

---

## Author

**Hesham Hussin**
- GitHub: [@heshamhussin961-design](https://github.com/heshamhussin961-design)
- Project: AlSaeb Construction CRM

---

<p align="center">
  <strong>AlSaeb CRM</strong> - Turn your sales team into heroes
</p>


---

## Documentation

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

## Tests

```bash
pytest          # 40+ suites, all green
ruff check .    # clean
```
