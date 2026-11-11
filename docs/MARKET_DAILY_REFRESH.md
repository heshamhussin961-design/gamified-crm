# Salma daily market refresh

Owner explicitly requested daily refresh on 11 November 2026. Schedule: 09:00 Asia/Dubai, via the Codex local heartbeat on the owner's computer and existing Chrome. The cloud CRM cannot control a powered-off computer. This is the collection mechanism for Salma's market knowledge, not a claim that the language model independently has browser access. No paid model call is required to collect, validate or import data. Salma's normal chat reads the saved results and preserves source evidence in colleague handoffs.

## Before a run

Read HANDOFF.md and current Saeb rules, verify deployed release contains this file, and inspect whether another browser collection/import is active. Do not overlap Reelly catalogue collection or another market update in the shared Chrome. Use a new dated private folder under `%LOCALAPPDATA%/CodexTaskData/SaebMarketData/`; resume an unfinished folder rather than repeating successful imports. Record failed/access-blocked attempts honestly. Do not reset any budget ledger. The separate Reelly update remains every three days.

## Source capture through the owner's Chrome

Use browser-use browser_exec and ordinary visible controls. Never read/copy credentials, cookies, hidden session fields, authorization headers or browser-profile storage. Stop for login, CAPTCHA, access or rate-limit warnings; notify the owner if their intervention is needed. Do not buy subscriptions. Retain source originals unchanged and do not translate documents.

1. DARI: reuse the tab at `https://www.dari.ae/adrec/MarketDetails.html`. Use the visible Recent Sales Export control, record the source's displayed row count and capture time, and retain the official fourteen-column CSV. The initial capture was 127,220 rows through 9 November. Do not hard-code that count for later captures.
2. DXBinteract: reuse the owner's tab, select the whole Dubai region, Sales, all property/status/seller categories, and the previous completed Dubai calendar day. Complete both date-range selections and Apply, then wait for the table and total to update (the label changes before the rows). Read only the visible `#report_table_soldhistory tbody tr` cells, five per row. Paginate via visible numbered links and Next Set, using normal CDP mouse clicks. Keep a per-page receipt and verify every row belongs to the selected day. If pagination ends below the displayed total, mark `visible_sample`; never forge completeness or bypass the limit. Initial observation: 300 accessible rows from a displayed 376 on 10 November, across 24 pages. No assumption that future limits/counts are identical.
3. Save Dubai JSON with `rows` (five visible cell strings), `captured_at`, `source_url`, and `scope` containing selected date/region/source total. Keep all duplicate-looking rows; sources provide no stable transaction IDs. Do not use clipped PDF names to silently fill gaps. Empty/error results must not replace an existing source snapshot.

## Validate and apply

Write `manifest.json` beside the original CSV and JSON:

```json
{"sources":[{"source":"dari","file":"recent_sales.csv","sha256":"actual_sha256","captured_at":"actual_timezone_timestamp","source_total":127220,"coverage":"full_export"},{"source":"dxbinteract","file":"dubai.json","sha256":"actual_sha256","captured_at":"actual_timezone_timestamp","source_total":376,"coverage":"visible_sample"}]}
```

Values above are examples from the first capture, never substitutes for observed receipts. Reconcile all rows, dates, source scope and value sums. Transfer only these public source files/manifest to a dated private directory on Saeb (169.58.27.253), verify checksums, and run the deployed `tools/refresh_market_data.py --manifest PATH --organization 00000000-0000-0000-0000-000000000001` first without `--apply`. Confirm the Saeb owner/domain, recoverable backup, no active refresh, and enough disk capacity for the import plus the eight-GiB reserve. Then run with `--apply` inside the app environment, using existing server credentials without printing them.

The importer is idempotent by file checksum and serialized per company. It records `market_refresh_last_run:<organization>` with agent Salma, timestamps, per-source receipts and zero provider calls. DARI uses its latest full snapshot. Dubai keeps each captured sale day and replaces only that day's prior snapshot in active totals; older snapshots remain preserved. Never combine overlapping multi-day Dubai exports. Unchanged files do not create another snapshot. Failed partial imports are visible and safely resume by checksum; do not erase source history to claim success.

Verify the actual source counts/sums and `/app/market-data` after import, including source coverage, capture dates, daily history and Salma's company-scoped read tool. A local scheduling attempt is not proof of refreshed data: only saved source receipts establish success. If collection cannot run, retain the previous data and report the real reason. Keep full receipts private; notify the owner of completion, a source gap change or required action.

## Scheduling and status

The Codex automation is the scheduler. `market_refresh_schedule:<organization>` only describes the verified automation; it must not be enabled before automation creation succeeds. Record its returned ID, timezone and run time. The page describes the desktop/Chrome dependency explicitly. Do not invent a server timer or an API integration. Use the Automations tool to change scheduling, not raw scheduler-file edits.
