# Salma source refresh on the Saeb server

Owner instruction, 11 November 2026: daily market collection and the existing
24-hour off-plan collection must run on the server because the desktop is not
always available. The old Codex desktop automations are paused. They must never
run a duplicate browser collection.

## Execution

`saeb-source-browser.service` runs dedicated sandboxed Chromium as non-root
`saeb-browser`. Playwright attaches over loopback CDP. Its profile was created on
Saeb; the owner signs in manually. Desktop profiles, cookies, headers, passwords
and session storage are never read or imported. The browser persists its own
normal login. noVNC is a temporary owner control window over a local SSH tunnel,
not a dependency of the collector.

`saeb-source-refresh.timer` checks every fifteen minutes. The supervisor's Dubai
clock gate starts daily market collection at or after 09:00. Reelly is due after
24 hours since the previous successful run, including overnight.
Persistent scheduling catches up after restart. One source attempt per Dubai
day prevents repeated access errors. A `storage_low` attempt can resume after
30 minutes once the unchanged eight-GiB reserve plus 300 MiB working headroom
is available. Every phase still enforces its own reserve. Access warnings and
disabled sources never use this storage retry. Supervisor, browser and company database
locks prevent duplicate work. Disabled sources require review before enabling.
The manual `--force` option skips the schedule only. A source marked
`enabled: false` remains disabled. The supervisor saves and publishes each
attempt separately. If an attempted refresh fails, other due sources still
run and the supervisor exits with code 1. A later timer check with no work
returns 0 and preserves the last failed attempt. Use each source's
`status`, `reason`, `last_attempt`, `last_success` and `receipt.captured_at`
to judge freshness. A successful timer tick alone cannot confirm an import.

Organization: `00000000-0000-0000-0000-000000000001`, verified against the Saeb
owner before activation. Collection requires no model call or paid source API.
Salma reads the saved company catalogue and passes source evidence to colleagues.

## Source receipts

Each job creates a dated directory under `/srv/saeb-browser/captures`; unfinished
jobs resume their directory. Successful captures are not repeated just because
import failed. Original CSV/JSON receipts are retained. Only the bounded import
copy inside the app is removed afterward. Private state/logs are under
`/var/lib/saeb-source-refresh`; `source_refresh_server:<organization>` publishes
source-specific attempts, successes and failures, without private file paths.

Reelly imports now stream the index, status and one immutable project snapshot
at a time into the application. They do not create a second full catalogue on
the server disk. The eight-GiB reserve and 12x working-input space factor are
checked both before each streamed record and at the actual database writer.
The importer still proves all accessible identities were collected; interruption
or missing records cannot become a successful refresh. Original captures remain
unchanged. DARI's validated CSV copy keeps its existing full-file space check.

DARI uses the visible Recent Sales Export button and records the selected date
scope and displayed total. Its official fourteen-column CSV is validated before
import. The server export on 11 November had 127,264 rows, matching the source.
Full export means that source's selected range, not the entire UAE market.
The collector opens one dedicated tab and closes it on both success and failure.
It checks the visible page for access warnings while waiting for a sales
counter. Grouped numbers, Arabic digits and sales ranges are supported.
Page numbers, conflicting totals and zero placeholders cannot authorize an
export. Every CSV row must contain the expected fourteen fields. The supervisor
checks the manifest against the validation preview and the saved import receipt
before advancing `last_success`. A matching prior snapshot reports
`created: false` and preserves the original capture time.

| Job reason | First check |
| --- | --- |
| `source_access_warning` | Stop and check access with the source owner. |
| `dari_counter_missing` | Verify the sales counter is visible and unambiguous on the source page. |
| `dari_source_unavailable` | Check the status of the page navigation. |
| `dari_unexpected_filter` | Check the selected source filters before capture. |
| `step_timeout` / `dari_export_timeout` | Check the timed-out step or download in the private capture log. |
| `dari_export_failed` / `dari_export_count_mismatch` | Check the download and compare all row widths and the source total. |
| `market_import_unverified` | Compare the manifest, preview and final import receipt. An interrupted import may have already committed. Resume with the same capture and checksum. |

Dubai's saved record is a visible sample: 300 rows of 376 displayed for
10 November. Server onboarding returned a Cloudflare security challenge (403).
**DXBinteract server collection is disabled and not yet verified.** Do not mark
it refreshed, copy desktop sessions, bypass a challenge, switch IPs to evade it,
or buy an API subscription. The owner can complete a normal security check if
offered. Then finish and verify Dubai/date UI selection and visible pagination
on the server. Preserve partial coverage when pagination ends below the count.
No clipped PDF names, invented transactions, or hidden session extraction.

`tools/refresh_market_data.py` validates one or both independent source receipts:
sibling paths, checksums, count, timezone, single-day Dubai scope and disk reserve.
Unchanged source content is idempotent. DARI uses its latest full snapshot;
Dubai retains captured day history without double-counting recaptures. Failed
collection/import leaves the previous source available.

## Reelly, files and cost

Salma also has an on-demand read-only Reelly MCP connection for authorized
internal Saeb chats. `أحدث مشاريع ريللي`, `Reelly: Creek Vista Heights`
and `Reelly: 2` retrieve live source data and save the answer in that chat.
These explicit lookups use the Reelly request allowance with zero model calls.
The direct result carries its source URL and retrieval time. It does not change
the full-import checkpoint. Deployments opt in with
`deploy/server/compose.salma-reelly.yml` and a private per-organization OAuth
grant outside uploads. Reelly Settings → MCP can revoke the connection.

On Saeb, `/var/lib/saeb-source-refresh/reelly-clients.enabled` selects the
Reelly Clients API in the existing daily server job. Provision the contracted
full-catalogue key inside the existing private Salma mount as
`<organization UUID>.full-catalog.key` (readable by the app UID, mode 0600).
The worker records a blocked attempt when the key is missing. It reads every UAE
list page, fetches the detailed card for new/changed projects, and verifies all
reported IDs against stored cards before committing the run and its updates in
one transaction. Replaying a completed Dubai day returns its saved receipt.
Older source sections and projects absent from a later listing are retained.
The dashboard distinguishes failed attempts from the last successful import.

The legacy browser adapter reuses the reviewed `tools/reelly_browser` JavaScript inside
the account's ordinary browser. Fourteen sections, pacing and pagination checks
remain; 401/403/429 stop the job. The account's 2,096 accessible identities and
project/media/location reads were verified. A probe is not a fresh full import.
Optional source 5xx gaps remain recorded as incomplete; required sections cannot
be silently lost. No automatic login or challenge bypass is attempted.

The native session collects on one ordinary project page for the whole run;
it no longer reloads the document every minute. Completed snapshots are saved
continuously and the final in-page queue is fully drained before import. A
terminal 401/403/429 stops the attempt immediately. The earlier snapshot-based
reader, periodic navigation and three-second settling workaround are superseded
by the native client below. A Vercel Security Checkpoint is an access warning,
not a parser error: preserve the run and wait for legitimate owner/provider
verification; do not retry it or alter browser identity/network to evade it.

On 12 November, an ordinary page diagnostic confirmed `Signature has expired`:
the source's own client renewed the existing session and returned the same
project successfully. The server now uses `saeb-reelly-native.js` instead of a
captured-request replay. It finds the regular `api` export in the loaded public
application bundle and delegates only allowlisted GETs to that client. Public
code is fetched with cookies omitted; credentials, storage and headers are not
read or exported. No auth helper or admin client is invoked. Session renewal is
the website's existing behavior, not a collector retry loop. A final
401/403/429 still stops. An unknown bundle/client layout fails closed and needs
review. The older snapshot hook remains only for legacy desktop evidence; the
desktop automation stays paused.

Imports preserve manual projects/history. Existing archiving keeps image
quality70/full dimensions and verifies brochure image compression against
text/pages/geometry; signed/protected files remain unchanged. Documents retain
their language. No `--documents`, `--ocr` or document-translation pipeline is
invoked. Changed metadata alone uses the existing cumulative USD20 ledger;
unknown paid outcomes stay blocked and budgets never reset. Archive/translation
failures are reported separately without preventing future fresh source capture.

## Bounded market history storage (14 November)

Before a DARI refresh, `archive_market_history.py` compresses superseded DARI
snapshots inside their existing tenant-protected database summary. The latest
snapshot and every active Dubai day remain normal query rows. Original source
CSV files, snapshot identities, counts and provenance remain unchanged.
Every archived payload contains the exact PostgreSQL COPY columns and values,
SHA256 checksums and counts. It is restored into a temporary table and compared
in both directions with `EXCEPT ALL` before replacing historical query rows.
Archive persistence and row replacement commit together under the importer's
source lock. A mismatch rolls back; regular VACUUM makes old pages reusable
without rewriting or exclusively locking the live table. No history is discarded.

Recovery: run the same tool inside the application environment with the company
`--organization` and `--restore SNAPSHOT_UUID`; preview verifies the payload,
and `--apply` restores exact original rows. It refuses wrong-company archives,
checksum/schema mismatches or snapshots that already contain query rows.
Never remove the archive JSON manually. Eight GiB plus 300 MiB temporary work
space is required by the maintenance command.

The UI separately shows each source's attempt, successful import and receipt
capture timestamp, and explicitly identifies disabled sources. A resumed older
capture must not be described as newly collected today.

## Operation

Check the two systemd units, private state/logs and CRM source status. Chromium
has a 2.5-GiB memory ceiling and 2.1-GiB pressure threshold. Leave eight GiB free
plus working space. Storage pressure pauses refresh and preserves existing
data; never remove customer assets or snapshots to hide it.

Bounded process groups and in-container timeouts stop actual workers, not just
their SSH clients. A timeout does not prove that a paid request was not made;
review its durable receipt. Stop the timer before maintenance and retain the
profile/receipts. No messages, publishing, subscriptions or payment changes.
