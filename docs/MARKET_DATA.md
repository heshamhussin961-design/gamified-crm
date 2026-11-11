# Company market data

`/app/market-data` displays DXBinteract Dubai and DARI/ADREC Abu Dhabi source observations inside the CRM. These are **not company transactions or accounting revenue**. Existing project data remains in `/app/offplan`; a name search is not a verified project identity match.

## Capture and import

Use the owner's existing Chrome and the source's visible export controls. Do not export browser sessions, cookies, credentials, protected fields or tokens. Stop at login, access or rate-limit warnings. API access is separate: the public DXBinteract MCP link currently requires authorization. No subscription or automated account registration is enabled by this feature.

Keep each original export and a dated receipt with its source page, visible scope, filters, source total and capture timestamp outside Git. DARI's official Recent Sales CSV has fourteen exact columns. `tools/import_market_data.py` validates those columns, every row, ISO sale dates and finite nonnegative numeric values. It preserves duplicate-looking transactions: the source export does not supply stable transaction IDs.

```text
python tools/import_market_data.py --organization COMPANY_UUID --source dari --file ORIGINAL.csv --captured-at ISO_TIMESTAMP --source-total SOURCE_COUNT --full-export
```

The default is a read-only preview. Add `--apply` only after count reconciliation, company verification and a recoverable backup. Full-export coverage requires an exact observed source count. DXBinteract's visible table snapshot format is JSON containing `rows`, with five text cells per row (location/status, pricing, specifications, sale date/seller, history). Partial captures remain labelled samples. Square-foot display values are converted with exactly 0.09290304 square metres per square foot; original rounded/estimated values are retained. Seller category does not establish primary/resale sequence. Do not infer developer, ownership share or currently available stock from a sale.

Imports are atomic, organization-scoped and idempotent by original file checksum. Older snapshots are retained. Queries use the newest DARI snapshot and the newest Dubai snapshot for each captured sale day. Dubai imports must cover a single day, so daily refresh preserves prior days without double-counting a re-capture. Capture dates and transaction dates are separate. Filters always use the actual sale date. Source changes never modify company accounting records or project inventory.

## Access and refresh

Authenticated owners, admins, managers, sales agents and telesales can read their own company's snapshots. Accountants cannot use these property-market routes. Private rows are never shared across companies. Salma's `search_market_sales` uses the same tenant and catalogue permission gates and returns bounded rows, original source coverage and dates. The server records these facts in colleague handoff evidence.

Refresh in the page reloads saved data; it does **not** contact the source. On 11 November the owner required daily source refresh on the server, independent of his PC. See MARKET_DAILY_REFRESH.md for scheduling, source-specific access limitations and the verified importer. This is not a paid source API connection. English and Arabic interface labels are provided; original project/location names and documents remain unaltered.

## Verification and rollback

Run `tests/test_market_data.py`, `tests/test_market_delivery.py` and the opt-in `tests/test_market_postgres.py` against a disposable schema. Database checks cover isolation, idempotency, rollback on invalid rows, duplicate preservation and latest-snapshot aggregation. Validate the real export count/date/value totals, source/file checksums, page filters and company isolation after import. Keep at least eight GiB free on the server. The migration is additive; a code rollback may leave the two market tables intact. Never restore old accounting or AI-budget data to remove this feature.
