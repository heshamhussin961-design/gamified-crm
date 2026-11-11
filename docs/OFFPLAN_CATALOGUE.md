# Saeb UAE off-plan catalogue

Owner request: use his already authenticated Chrome account, collect every accessible UAE project and its detailed visible sections, retain originals in Saeb, provide Arabic alongside English, and refresh every 24 hours. No paid Reelly API subscription or copied browser credentials.

## Collection and coverage

`tools/reelly_browser/collect.py --tab OWNER_CHROME_TAB --output PRIVATE_RUN_DIRECTORY`
requires the existing Codex desktop browser harness Python environment. Use a **new dated directory for each daily refresh**. Reuse the same directory only to resume an interrupted run. The complete accessible marker manifest is reconciled against project snapshots. A fresh directory is essential: completed files are skipped within a run.

The current server collector uses the website's existing regular API client for allowlisted catalogue GET requests. The website handles its own normal existing-session renewal. The collector does not inspect cookies, tokens, browser storage or request headers, and does not implement login or token refresh. Terminal authorization/rate-limit errors still stop collection. Fourteen observed project sections are paginated and recorded. If the source requires a fresh login, the owner signs in on the server. The owner's computer is not a dependency.

## Import and originals

Hussein subsequently requested 70% image compression instead of expanding storage. Raster images are encoded as WebP at quality 70 without resizing; keep the source bytes if this does not reduce size. Source URL, original SHA/bytes and the actual stored SHA/bytes remain distinct. Animated or oversized images stay unchanged. Identical stored content shares storage through hard links within the same organization. Report measured savings rather than promising a 70% file-size reduction.

After a real brochure shrank from 12.7MB to 5.6MB with identical text, page count and geometry, Hussein explicitly also approved compression of images inside brochures. Only source-classified brochures qualify. A bounded separate process compresses eligible raster images at quality 70; text, page count and geometry must compare identically before accepting the smaller output. Protected/signed PDFs and non-brochure documents remain byte-for-byte original. Failures retain the original document, never an unverified smaller copy.

If a known optional section returns a source 5xx while every other expected section and all mandatory identity/media/location data are captured, import the project with `source_complete=false` and retain the exact error. Show the missing section to the owner and Salma. This never counts as a complete source sync; access restrictions, lost pagination, unknown failures and missing mandatory data remain rejected.

Transfer the completed snapshot directory through the existing SSH connection to Saeb, without credentials. Run `tools/import_reelly_catalog.py --directory PRIVATE_RUN_DIRECTORY --organization ORG --run-id UUID`. Imports are idempotent by organization/source/source ID. Only source-confirmed `AE` projects are imported. Missing countries/emirates remain unverified rather than being guessed. Existing manual projects and historical records are preserved; disappearance from the source does not delete a project.

`tools/archive_offplan_assets.py --organization ORG --limit 100000` copies public original S3 files into the existing private upload volume, with content length, SHA-256 and MIME checks. It uses a single organization job lock and three download workers. No cross-company files are served. Signed local links replace source links only after a successful copy. Incomplete copies remain clearly labelled. Every 24 hours unchanged URLs are revalidated with ETags. Stop at eight GiB free space or a source access/rate-limit warning; do not fill the production disk or bypass access controls.

Public Google Drive file links in the source are also archived when the anonymous download returns an actual PDF. No Google session, cookies, consent flow or redirects are used. Unavailable private/blocked documents remain pending review. External interactive tours remain external experiences; they are not downloadable original photo/PDF files and must not be reported as locally archived applications.

## Translation

Original JSON, photos and PDFs are immutable evidence; Arabic is a separate layer. English strings and field labels are translated with the approved OpenAI model and exact numeric placeholders, preserving dates, prices, IDs and links. Content hashes avoid repeated charges across projects and refreshes. Changed sources invalidate stale translations. Long text is segmented without truncation. Unknown paid outcomes are recorded and never blindly retried.

Hussein approved a separate **cumulative USD20 ceiling on 7 November 2026** for initial catalogue translation. The organization-scoped `offplan_translation_budgets` ledger records `approved_usd` and `spent_and_reserved_usd` under atomic row updates. Default approval is zero. This budget does not reset daily and does not increase the ordinary company-agent cap. Configure only the owner-approved value, record the approval, and stop before exceeding it.

`tools/translate_offplan_catalog.py --organization ORG --limit 10000` translates project metadata only. On 7 November 2026 Hussein explicitly cancelled document translation to avoid further token spend: English documents stay English, Arabic documents stay Arabic. Do not use `--documents`, resume old document translation pipelines, or transcribe scanned pages for translation. Existing translations and cost records are retained, but document translation coverage is no longer a completion requirement. Original-language PDFs remain directly viewable and downloadable. File-copy and source-coverage checks still apply.

## Application and Salma

Authenticated search/detail/status endpoints use explicit organization predicates. Large catalogues and nested unit lists are paginated. Salma's search/detail tools read this same catalogue from her original chat, with bounded context and recorded provider cost for every tool round. Project values are snapshots with source/capture timestamps, not guaranteed live inventory or booking availability.

The server supervisor performs a fresh manifest collection, import, original-file revalidation, changed-text translation within the remaining approved budget, and a coverage report every 24 hours. Old desktop automations stay paused to prevent duplicates. It must not mark success merely because a collector process exited or a source-link record exists. See `docs/MARKET_DAILY_REFRESH.md` for server units and operational controls.
