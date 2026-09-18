# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## How Hussein wants work done (read this first)

**1. Consult the skills library before building.** Hussein maintains a skills
collection at `C:\Users\hussi\OneDrive\Desktop\skills claude` (mounted in the
sandbox as `/sessions/<session>/mnt/skills claude/`). Before starting a task,
look up the skill that matches it and follow its approach — don't invent a
method when a vetted one exists. Search by topic; never scan all ~2,800 skills.

| Task | Where to look |
|---|---|
| Writing / changing features, TDD, code review, debugging, architecture | `skills-main/skills/engineering/` (`implement`, `tdd`, `code-review`, `diagnosing-bugs`, `codebase-design`, `triage`) |
| Security work | `Anthropic-Cybersecurity-Skills-main/skills/` |
| UI / UX / visual design | `ui-ux-pro-max-skill-main/` |
| Anything else | `agentic-awesome-skills-main/skills/` (~1,900; has `skills_index.json` + `CATALOG.md` — search these, don't list the folder) |

**2. "مش اكتر" — stop at what was asked.** This is Hussein's strongest
preference, stated repeatedly. Deliver the best version of *the requested
thing* and stop. No extra features, no speculative abstractions, no
gold-plating, no "while I was in there I also…". If something adjacent looks
worth doing, mention it in one line and let him decide.

**3. Aim for consistency, not perfection.** He wants a uniform standard across
the system rather than a few over-hardened corners next to weak ones. He
described the security target as "65%" — solid and even everywhere, not
obsessive. Apply the same idea to UI: one consistent look across all pages
beats one beautiful page.

**4. Verify before you claim.** Never report a bug, vulnerability, or missing
piece without confirming it first. Check external files and helper decorators
before concluding something is broken — `require_permission` wraps
`require_auth`, and `toggleLang` lives in `static/i18n.js`, not `admin.html`.
Two false alarms have already come from scanning one file in isolation.

**5. Deploy flow is manual and ordered.** Steps, in this order: `git push`
from Windows → `bash /root/deploy.sh` on the server → `python scripts/migrate.py`
→ `docker restart alsaeb-postgrest`. Note when a step is not needed. Git index
locks on the Windows mount can't be deleted from the sandbox — rename them
(`mv`) instead.

⚠️ **Work in `C:\gamified-crm`. Nowhere else.** That is the clone with the
GitHub remote. `Desktop\gamified-crm-main` is a downloaded ZIP with **no
`.git`** — it has `.gitignore` and `.github/`, which makes it look like a
repo, but nothing written there can ever reach the server. A full day of work
went into that folder on 9 Sept before anyone noticed. Check `git rev-parse
--show-toplevel` before starting, not after.

⚠️ **The server is `169.58.27.253`** (`ssh root@169.58.27.253`). On 9 Sept
`~/.ssh/config` still pointed `Host alsaeb` at `148.135.138.47` — a decommissioned
box — so every connection failed with `Permission denied (publickey)` and looked
like a key problem. The key was fine. Confirm the target with
`nslookup al-saeb-crm.online` rather than trusting the SSH config.

⚠️ **The migration step is no longer "run the SQL by hand".** `scripts/migrate.py`
tracks what was applied in a `schema_migrations` table, applies pending files in
order (dated `2026_09_08_*.sql` first, then legacy undated ones), runs each in
its own transaction, and refuses to continue if a file changed after it was
applied. `--status` shows pending, `--dry-run` shows what would run.

**One-time on the existing server: `python scripts/migrate.py --baseline`** —
the 37 current files are already applied in production, and baseline records
them without re-running them. Skip that and the tool tries to replay all of
them. Name new migrations with a date prefix so alphabetical order stays
chronological.

## الشغل اللي لسه فاضل

📋 **`docs/WORK_REMAINING.md`** — كل بند مفتوح، بحالته المتحقّق منها
على الإنتاج، وخطواته وخطره وطريقة التأكد منه. اقراه قبل ما تبدأ
شغل جديد: فيه بنود اتفحصت واتقرر تأجيلها بسبب (زي `style-src`)،
وبنود لو اتعملت غلط بتوقّع النظام كله (زي RLS).

⚠️ آخر قسم فيه اسمه «اللي اتقفل خلاص — متعملوش تاني». الأعطال اللي
اتصلحت في ٩ سبتمبر ليها حرّاس دلوقتي؛ إعادة فتحها بتكسر الحرّاس.

## Project

AlSaeb CRM (a.k.a. "Lead Hunter") — Flask backend with **dual-database architecture** (Supabase for auth + local PostgreSQL via PostgREST for all CRM data) that turns sales-team CRM actions (WhatsApp, calls, meetings, deals) into an RPG with XP, levels, coins, quests, store, leaderboard, and competitions. Four browser UIs are served from `templates/` (unified SPA, **3D open-world city game**, cyberpunk city map, skills tree); there is **no frontend build step** (an optional bundler for the small files exists: `npm run build:assets`) — everything is vanilla JS + Tailwind CDN + Supabase JS SDK + **Three.js (ES-module open-world engine under `static/game/`)**. Documentation lives in `docs/`; **`docs/REFERENCE.md` is the system reference** — read it first.

## Commands

```powershell
# install
pip install -r requirements.txt

# run dev server (port 5000)
python app.py

# tests (uses FakeSupabase fixture — never hits network)
pytest                              # all tests
pytest tests/test_phase9.py         # one file
pytest -k "permissions"             # one test by name

# lint (ruff configured in pyproject.toml — line-length 100, ignores E501/E402 for Arabic comments + late load_dotenv)
ruff check .
ruff check --fix .

# ── frontend quality gates (added Aug 2026 — see "Frontend guards" below) ──
npm run check       # static, seconds, no browser. Runs automatically on git push.
npm run verify      # check + 27-screen browser sweep + the full lead flow
npm run test:e2e    # 27 admin screens        (E2E_MOBILE=1 · E2E_CPU=6)
npm run test:pages  # /map /skills /world /privacy — the non-SPA pages
npm run test:flows  # leads + transactions + attendance, against the real DB
npm run test:buttons        # clicks EVERY button on all 27 screens (mutating requests blocked)
npm run profile leads       # CPU sample for one screen — which function is slow
npm run stall:spread leads 6  # is that stall number real? median + range
npm run typecheck   # "is every name that gets called actually defined?"
npm run lint:frontend
npm run lint:backend  # ruff + the silent-except ratchet
npm run split:check # proves static/js/app/* still concatenates to the original

# docker
docker compose up --build           # gunicorn 4 workers, 8 threads, healthchecked at /api/config

# bulk operations (need .env with SUPABASE_SERVICE_KEY)
python import_leads.py --file عمرو.xlsx           # clean + dedupe Excel → SQL or Supabase
python distribute_leads.py                         # round-robin assign leads from عمرو_leads.json
```

`.env` is required. See `env.example` for the full list. Key variables: `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_ANON_KEY` (auth), `LOCAL_POSTGREST_URL` + `LOCAL_PG_DSN` (CRM data — if unset, falls back to Supabase for everything), `FILE_STORAGE_PATH` + `FILE_STORAGE_URL` (local file uploads), and WhatsApp/AI keys (fail gracefully when absent).

## Architecture

### Dual-Database Mode (Supabase Auth + Local PostgreSQL)

The system splits its database layer in two:

- **Supabase** — auth only (`supabase_auth`). JWT verification, user management, `supabase.auth.*` calls. The anon key is still served to the browser via `/api/config` for client-side auth.
- **Local PostgreSQL** — all CRM data (`db`). Tables, RPCs, file storage. Accessed via PostgREST (same REST API as Supabase's data layer — both use `postgrest-py`). Runs on the VPS alongside Flask.

Key files: `db_client.py` (dual-DB layer — `_LocalDB` wraps PostgREST, `_SupabaseFallback` wraps Supabase), `storage_local.py` (local file uploads replacing Supabase Storage), `schema_local.sql` (PostgreSQL schema without RLS/auth.uid — used by `docker-compose.yml` init).

**Fallback mode**: if `LOCAL_POSTGREST_URL` is not set in `.env`, everything routes through Supabase (original single-DB behavior). This keeps the system deployable without a VPS.

In `app.py`: `db.table(...)` and `db.rpc(...)` go to local PostgreSQL; `supabase.auth.*` goes to Supabase. Never use `supabase.table()` for data — always use `db`.

### Backend = `app.py` + `core.py` + `modules/` (Blueprints)

⚠️ **This changed on 18 Sept 2026.** The project no longer "intentionally stays
in one file" — Hussein's rule now is: **any file over 10,000 lines gets split.**
`app.py` is 13,166 lines / 271 routes, and the split is underway.

The layout that already exists and works — follow it, don't invent another:

- **`core.py`** (1,931 lines) — the shared layer: `db`, `supabase`, every decorator
  (`check_role`, `require_auth`, `audit_log`, `rate_limit`, `require_permission`,
  `require_data_owner`), the response helpers, `quiet`, `ROLE_GRANTS`. Route modules
  import from here **only** — that's what keeps imports from going circular.
- **`modules/*.py`** — 7 Blueprints, 6,924 lines already moved: `messaging`,
  `gamification`, `accounting`, `agent_chat`, `offers`, `system_health`, `bot_admin`.
- **`app.py`** — the rest, still organized by `# ===== SECTION =====` banners, plus
  the composition root (`app.register_blueprint` loop ~line 1131).

Blueprints are registered with **no `url_prefix`** — paths stay byte-identical.

⚠️ **Never move a route without the route-table proof.** A route that loses its
`@check_role` while being moved leaves the system working, every functional test
passing, and the endpoint open to everyone. `tests/route_table.golden.json` holds
all 413 rules with their guards; `python tools/route_snapshot.py` compares and runs
inside `npm run lint:backend`. A deliberately new route means
`npm run routes:snapshot` **plus a reason in the commit message** — updating the
snapshot with no stated reason is the same as deleting the guard.

Full method, order of work, and rules: **`docs/SPLITTING_APP.md`**.

When adding endpoints: if a `modules/` file covers the domain, put it there;
otherwise find the matching banner in `app.py`.

### Heavy use of PostgreSQL RPCs (NOT app-side logic)

The "magic" lives in PostgreSQL functions (defined in `schema_complete.sql` for Supabase, `schema_local.sql` for VPS). Critical RPCs:

- `award_xp_and_coins` — **the only path that mutates XP/coins/level/title.** Never write `UPDATE employees SET total_xp = ...` directly; route everything through this RPC so leveling, title transitions, and side-effects (quest progress trigger) stay consistent.
- `change_lead_status` — state-machine validator for lead status transitions; also writes `lead_status_history`.
- `distribute_leads_to_agents` — single-statement round-robin distribution using `ROW_NUMBER() OVER ... % num_agents` for thousands of leads at once.
- `acquire_lead_lock` / `release_lead_lock` — pessimistic lock with TTL so two agents don't work the same lead.
- `increment_employee_counter` — atomic counter bump (use this instead of `SELECT … then UPDATE` to avoid races on `total_messages` / `total_calls` / `total_deals`).
- `drain_stamina` / `regen_stamina` — game stamina mechanics; blocks actions at 0, regens in break room.
- `update_position` — multiplayer position upsert for the 2D office game.
- `award_badge` — server-side badge award with duplicate prevention.
- `claim_hot_lead` — race-condition safe atomic claim of random hot lead events; first player wins.
- `send_high_five` — social interaction between two players with 5-minute cooldown per pair.
- `generate_daily_highlights` — end-of-day cinematic data: best dealer, most calls, most improved, MVP, team stats.
- `purchase_store_item`, `generate_daily_quests`, `progress_matching_quests`, `refresh_leaderboard`, `refresh_competition_scores`, `finalize_competition`, `check_rate_limit`, `auto_archive_stale_leads`, `gdpr_delete_employee`, `has_permission`.

Schema files: `schema_complete.sql` (Supabase — includes RLS policies + `auth.uid()` references), `schema_local.sql` (VPS PostgreSQL — no RLS, uses `current_setting('app.user_id')` instead of `auth.uid()`). Both are safe to re-run (use `IF NOT EXISTS` / `OR REPLACE` / `EXCEPTION` blocks). To reset, run `schema_DROP_ALL.sql` first. For demo data, run `seed_demo.sql` after schema.

### File Storage (Local)

`storage_local.py` replaces Supabase Storage. Files are saved to `FILE_STORAGE_PATH` (default `/app/uploads`) organized by category (documents, avatars, listings, brochures, imports, misc). In dev mode, Flask serves files; in production, Nginx serves them (see `nginx-files.conf`). Frontends upload via `POST /api/documents` with FormData instead of Supabase JS SDK.

### Auth & RBAC decorators (compose them in this order)

Defined in `app.py` lines ~104-186. Stack on each endpoint:

```python
@app.route(...)
@check_role(['admin'])                  # 1. role check (calls @require_auth internally)
@audit_log('action_name', 'target')     # 2. logs to admin_audit_log AFTER the handler runs
@rate_limit('endpoint_key', max_per_min=30)  # alternative: rate-limit instead of role-check
def handler(...): ...
```

Auth is Supabase JWT via `Authorization: Bearer <token>`. The decorator attaches `request.user_id` and `request.user`. `@audit_log` reads `kwargs` (looks for `project_id`, `team_id`, `comp_id`, `lead_id`, `user_id`) to determine the audit target — so name path params consistently.

**Account management vs data export — two different gates, keep them apart.**

| Gate | Who passes | Guards |
|---|---|---|
| `can_manage_accounts()` | owner, admin, manager | add / edit / lock / delete employees |
| `is_accounts_owner()` | owner only (role **or** `ACCOUNTS_OWNER_EMAIL`) | data export (`require_data_owner`), unmasking customer phone numbers |

Account management was owner-only from 4 Sept (after a role was changed by
accident and an agent saw the whole team's leads); it was opened to admin and
manager on 9 Sept at the owner's request. That is only safe because two other
guards exist: `ROLE_GRANTS` (an admin cannot grant `owner`, a manager cannot
grant `admin`) and `_can_manage_employee` (a manager cannot act on an admin or
owner). Escalation is blocked at the point of granting and acting, not by
hiding the screen. **Do not "simplify" the two gates into one** — that would
hand every admin the customer phone numbers and the data export. A test guards
the separation.

⚠️ **Permission checks fail CLOSED.** `_can_manage_employee` used to read the
target's role inside `with quiet(...)`, which swallows exceptions — so a single
database hiccup skipped the `return error_response(...)` and fell through to
`return None`, meaning *allowed*. One bad moment and a manager could lock the
owner out of the system. If a permission check cannot determine the answer, it
must deny (503), never allow. Never put a `return`-based check inside `quiet()`
or `contextlib.suppress()`.

### Frontends (no build step)

- `templates/admin.html` — **the unified SPA** for every role: admin, manager, and sales agent (Tailwind + Supabase JS SDK from CDN; PWA manifest in `static/manifest.json`, service worker in `static/sw.js`). Professional dark theme. What a user sees is gated by role, not by a separate page.
  - ⚠️ There is **no `templates/agent.html`** — the separate agent PWA was removed and merged here (commit `9c6bcf6` deleted 3,800 lines of dead code). `/agent` 302-redirects to `/admin`. Don't recreate it, and don't trust older docs that mention it.
  - ⚠️ **`/admin` runs under a strict CSP with no `'unsafe-inline'` in `script-src`.** That means **zero** `onclick="…"` attributes and **zero** inline `<script>` blocks on this page. If you add either, the browser silently refuses to run it — the button just does nothing, with no error the user can see.
    - The SPA logic lives in **`static/js/app/`** — six ordered parts (`01-config-supabase.js` … `06-accounts-integrations.js`), plus nine small blocks in `static/js/inline/`.
      ⚠️ These were **one 10,632-line file** (`app-admin.js`) until Aug 2026. They were cut at top-level statement boundaries **in the original order**, so concatenating them reproduces the original byte for byte. That means: **don't reorder the `<script>` tags in `admin.html`, and don't move a function between parts** without checking that no load-time code in an earlier part calls it (hoisting only works within one file). `tools/split_app_admin.js` performs and re-verifies the split; `npm run split:check` re-runs the proof.
    - Event handlers go through delegation: `static/js/handlers.js` attaches one listener per event type on `document`. Static markup uses `data-h-click="17"` with the code in the generated `static/js/handlers-generated.js`; markup built at runtime inside template literals uses `${__on('click', () => …)}`, which registers a closure and returns the attribute.
    - After editing handlers in the template, regenerate and verify:
      `npm run csp:convert-template && npm run csp:verify-template && npm run csp:check-handlers`
    - Strict-CSP routes are listed in `_CSP_STRICT_PATHS` in `app.py`: `/admin`, `/privacy`, `/map`, `/skills`, and the landing routes. All five other templates were cleaned of inline handlers in Aug 2026 (49 of them), so `tools/lint_frontend.js` and `tests_e2e/pages.js` now guard them too.
      Two are still permissive, each for a reason written in `app.py`: `world.html` needs an inline `<script type="importmap">` (the spec requires it inline), and `offer.html` has a script block containing Jinja. Both have **zero** `on…=` attributes — only the inline block keeps them out.
    - To clean another page: `node tools/convert_inline_handlers.js <page>` (delegates the attributes, writes `handlers-generated-<page>.js`) then `node tools/extract_inline_scripts.js <page>` (moves `<script>` blocks to `static/js/pages/`). Both refuse to touch markup built at runtime inside a `<script>` — that path is `__on()`.
    - ⚠️⚠️ **Never run `convert_inline_handlers.js` without the page argument.**
      This took the whole system down on 8 Sept. Run bare, it writes to the
      unsuffixed `tools/.handlers-map.json` + `static/js/handlers-generated.js`
      using whatever inline handlers it happens to find. `admin.html` had
      already been converted, so it found only the **2 leftovers from the
      deleted `agent.html`** (`agentFilePicked`, `agentPickFile`) and
      overwrote the admin table of 319 with those 2. Result: 317 dead buttons
      — accounts, lead creation, everything — with **no console error and
      nothing in any log**, because strict CSP fails silently. Nobody could
      work for a day. Always: `node tools/convert_inline_handlers.js admin`.
    - After ANY change to the handler table, verify both directions:
      `node tools/convert_inline_handlers.js admin --verify` (map ↔ template ↔
      generated) and count `data-h-*` ids in the template against `: function`
      entries in the generated file. They must match exactly.
    - Violations are collected in the `csp_reports` table (aggregated by signature, pruned after 30 days), and browser JS errors go to `/api/_clientlog` via `static/js/error-reporter.js`.

### Frontend guards — read before touching `static/js/`

**Every bug the sales team reported in Aug 2026 was the same thing: a button that
does nothing.** No exception, no console error, nothing in any log. The backend
fails loudly; the frontend fails *silently*, because the CSP hardening replaced
`onclick="fn()"` with a string-id lookup (`data-h-click="d1479"` → `window.__H`).
When that link breaks, the browser just… doesn't do anything.

Real instances, all found and fixed on 2026-08-21:

| What broke | How it broke |
|---|---|
| A lead opens, the next one doesn't | the handler sweeper deleted ids for markup not yet injected |
| 8 buttons (partner invite, employee lock, doc delete) | `onclick=` written inside JS-generated markup → blocked by CSP |
| Double-click on any audit-log row | copy-pasted closure referenced `o`; the loop variable was `e` |
| "Add lead did nothing" | duplicate phone returns 200, UI claimed "created ✅" |
| Page freezes on render | the legacy i18n engine walked every text node on every DOM change |

Five guards now exist so this family cannot come back. **Run `npm run check`
before you push — the `.githooks/pre-push` hook does it for you** (enable once
with `git config core.hooksPath .githooks`).

| Guard | Question it answers | Cost |
|---|---|---|
| `tools/lint_frontend.js` | `on…=` in JS markup? `setAttribute('onclick')`? duplicate object key? unguarded whole-page `MutationObserver`? | <1s |
| `tools/typecheck.js` | is every called name actually defined? (filters tsc down to TS2304/2552 only — the other ~470 diagnostics are noise on untyped JS) | ~30s |
| `tools/check_handlers_resolve.js` | does every generated handler still resolve? ⚠️ **one direction only** — it checks that functions the table references exist, NOT that every `data-h-*` id in the template has a function. That gap let 317 dead buttons ship on 8 Sept. Until it checks both directions, verify by hand (see the handler section above). | <1s |
| `tools/check_csp.py` | is every external source the pages use actually allowed by the CSP? | <1s |
| `tests_e2e/smoke.js` | 27 admin screens: render? handlers alive? no inline attrs? no main-thread stall? | ~2min |
| `tests_e2e/pages.js` | the 4 non-SPA pages: render? enforced-CSP violations? dead handlers? | ~1min |
| `tests_e2e/flows.js` | leads (add→dup→edit→status→delete), transactions (add→delete), attendance | ~3min |
| `tools/lint_silent_except.py` | did a new `except` get added that swallows the error with no log, no `raise`, no `error_response`? Ratchet: the count may fall, never rise (`--update` lowers the line, `--list` shows where) | <2s |
| `tools/audit_wiring.py` | three silent-failure classes at once: a `data-h-*` id in a template with **no function** (the 8 Sept outage — and the direction `check_handlers_resolve.js` misses), a frontend `api()` call to a route that **doesn't exist** (404 swallowed by a `catch`), and a duplicate `@app.route` shadowing another. Runs inside `npm run lint:backend`. `--orphans` lists routes with no UI consumer — a warning, not a failure, since cron/game/mobile call many of them. | ~10s |
| `tests_e2e/buttons.js` | every visible button on all 27 screens is actually **clicked** — does it throw? `smoke.js` only proves the handler exists; this proves it runs. ⚠️ every mutating request (POST/PUT/PATCH/DELETE) is blocked in the browser and answered with a stub, so delete buttons cannot touch real data. **Do not remove that block.** | ~8min |
| `tests_e2e/profile-screen.js` | which function is actually burning the time on a slow screen? Real CPU sample, ranked. Use this before optimising — guessing at performance is usually wrong. | ~1min |
| `tests_e2e/stall-spread.js` | is that stall number real or luck? Repeats the measurement and reports median + range. The first (cold) read on a screen is always the outlier — leads measured 926→1761ms across 6 runs. | ~2min |

- Both browser suites **prove they can fail**: `E2E_SELFTEST=1` plants the three
  defect types and asserts the suite catches all of them. A test that cannot fail
  is not a test — if you add checks, extend the self-test too.
- `tests_e2e/flows.js` writes to the **real database**. Every row is prefixed
  `E2E_<timestamp>` with phones in a reserved range, and cleanup runs in
  `finally` so it happens even when the test dies midway. Keep it that way.
- Credentials come from `.env.e2e` (git-ignored) or the environment.
- CI runs only the static guards (`.github/workflows/ci.yml` → `frontend` job).
  The browser suites need a browser on the runner plus `E2E_EMAIL`/`E2E_PASSWORD`
  in GitHub Secrets — not wired up yet; the pre-push hook covers it locally.
- `E2E_CPU=6` emulates a weak machine. Budget is 1500ms of main-thread block per
  screen; the worst screen currently sits at ~1179ms. If a change pushes a screen
  over, that's a real regression — profile it, don't raise the limit.
- ⚠️ **Confirm a stall before acting on it.** `smoke.js` now warms each screen
  once and measures the second render, because the cold first read is always the
  outlier — leads measured 926→1761ms across 6 identical runs (`stall:spread`).
  A single reading once said 1577ms and then 2046ms on a build that was
  measurably 55% *faster*. Use `npm run profile <screen>` to find the real cost
  before changing anything; the last win came from moving 12 inline `style="…"`
  attributes per table row into CSS classes, which halved style recalculation.
- `templates/skills.html` — standalone skills-tree page (`/skills`).
- `templates/privacy.html` — privacy policy (`/privacy`), required for Google Play submission.
- `templates/world.html` — **3D open-world city game** (Three.js r0.160 via importmap; served at `/world`, `/game`, `/game3d`). The actual engine is a set of ES modules under `static/game/`, loaded by `static/game/main.js`:
  - `engine/` — `quality.js` (device tiers → density/draw-distance knobs), `roadgraph.js` (procedural road grid), `assets.js` (GLB load/cache/instancing; `ASSET_ROOT = /static/game3d/assets`), `agents.js` (ambient pedestrians + traffic cars + birds; `tintVehicle`/`CAR_COLORS` for paint variety), `time.js` (day/night cycle), `weather.js` (rain), `multiplayer.js`, `audio.js`.
  - `world/` — `city.js` (Dubai-themed open world: 10 journey districts Deira→Burj Khalifa, roads/sidewalks/traffic lights, instanced buildings, landmarks + CRM feature zones, parked + drivable cars), `office.js` (interior HQ: dynamic desks from leaderboard size, NPC chatbots, basketball/darts minigames, decor), `home.js`.
  - `player/` — `controls.js` (`Input`, rigged Mixamo `WalkController`, `CarController` driving physics), `camera.js`.
  - **No Phaser** — the old 2D `game.html` was replaced by this Three.js engine. Features carried over: stamina, multiplayer, badges, Hot Leads, High Fives, Power Hours, Daily Highlights, Break Room, CEO visits, Squads.
- `templates/map.html` — cyberpunk city journey map. SVG neon city with 20 unique landmark buildings, 120+ procedural background buildings, neon signs, street lamps, stars, car avatar driven by XP progress.

The browser still uses Supabase **anon key** (from `/api/config`) for **auth only**. All data queries go through Flask → PostgREST (local PostgreSQL). Never leak the service key or PostgREST URL to the client.

### AI & WhatsApp clients

`ai_client.py` — `analyze_lead(lead, messages)` is the single entry point. Provider priority is **`OPENAI_API_KEY` → `ANTHROPIC_API_KEY` → heuristic `_fallback`** (OpenAI first — this doc previously said the reverse). Default models: `gpt-4o` for OpenAI, `claude-sonnet-4-5` for Anthropic; `AI_MODEL` overrides both. Always returns the same JSON shape: `{suggestion, lead_score, sentiment, recommended_action, recommended_template}`.

All externally-sourced text (customer messages, lead names, campaign names) is wrapped in `<<<…>>>` data fences by `_as_data()` before entering a prompt, and the system prompt declares that fenced content is data, never instructions. `bot_agents.py` does the same — and matters more, because its replies are auto-sent to the customer over WhatsApp rather than shown to an employee.

`whatsapp_client.py` — wraps Meta Graph API. **All methods fail gracefully** when credentials are missing, returning `{ok: False, skipped: True}` so the CRM stays usable in dev. Don't add `if WHATSAPP_TOKEN:` guards in callers — the client already does this.

### Tests use a FakeSupabase fixture

`tests/conftest.py` defines `FakeSupabase`, a fluent stub for the Supabase Python SDK that records calls and returns scripted data. The `client` fixture stubs `supabase.auth.get_user` to always return `test-user-id`. The `admin_supabase` fixture additionally sets the employee role to `admin` so `@check_role` passes. No tests hit the real database. When adding endpoints, write tests in this style — assert on `fake_supabase.calls()` and `fake_supabase.rpc_calls()` instead of network responses.

## Conventions

- **XP/coins/counters** — always go through the matching RPC (`award_xp_and_coins`, `increment_employee_counter`). Direct table updates will desync gamification side-effects. Call `get_power_hour_multiplier()` before awarding XP in action endpoints — it returns the active Power Hour multiplier (or 1.0).
- **Action logging** — endpoints that earn XP also insert a row into `actions_log` with `action`, `xp_earned`, `coins_earned`, `details` (JSONB). The `progress_matching_quests` trigger reads from this table.
- **Response shape** — use `success_response(data, message, status)` and `error_response(message, status)` helpers (defined ~line 191) for consistency. They wrap everything with `status`/`message`/`timestamp`.
- **Arabic in code** — comments, log messages, and user-facing strings are often Arabic. Ruff `E501` (long lines) is ignored because of this; preserve Arabic strings exactly.
- **`load_dotenv()` runs before `import ai_client` / `import whatsapp_client`** — that's why `E402` is globally ignored. Don't reorder these top-of-file imports.
- **Data queries use `db`, auth uses `supabase_auth`** — `db.table(...)` / `db.rpc(...)` for all CRM data; `supabase.auth.*` for JWT/user management. Never call `supabase.table()` in new code.
- **File uploads** — use `storage_local.save_file()` / `storage_local.save_bytes()` for server-side file storage. Frontends POST FormData to `/api/documents`.
- **Migration** — `python scripts/migrate_to_local.py` copies data from Supabase to local PostgreSQL. Supports `--tables`, `--dry-run`, `--storage` flags. Safe to re-run (ON CONFLICT DO NOTHING).