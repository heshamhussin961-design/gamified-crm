# Authenticated app store review

The owner explicitly requested a new isolated review account on 13 November 2026.
Native store builds remain unchanged (iOS19 / Android21). There is no alternate
demo authentication or embedded password. Supabase authenticates the real review
identity; only admin-owned `app_metadata.crm_review_scope` selects its workspace.

## Isolation

- Review identity is absent from `employees`, all lead distributions, payroll,
  targets, team notifications and customer messaging.
- Sample leads, notes, profile and device tokens live in `mobile_review_accounts`.
  Direct PostgreSQL only; RLS enabled, no PUBLIC or PostgREST role grant.
- `mobile_review.guard` runs before production handlers. Unknown routes, staff
  data, customer lead IDs, transfers, exports, bots, and admin APIs are denied.
  The independent `require_auth` guard also denies review identities.
- A database or fixture failure returns 503, never real customer data.
- The public developer project catalogue, photos and signed document links are
  available, using server-selected company scope. They contain source project
  information, not employee/customer records.
- Review push tests only target a device registered to the same review account;
  accepted by a provider is not reported as delivered.
- Set `REQUIRE_EMPLOYEE_ROW=1` on this installation before provisioning. Keep it
  enabled on rollback so a review identity without an employee row cannot fall
  through an older server release. Do not remove review app_metadata.

## Owner workflow

1. Owner opens `/api/admin/mobile-review/setup` and prepares the account. This
   server route avoids the production reverse proxy's `/app/*` SPA fallback.
2. Server creates an initially inactive, passwordless identity. No invitation
   or customer email is sent. Duplicate preparation returns its existing state.
3. Owner personally enters and submits a 12+ character password on that page.
4. Owner tests normal sign-in in the installed app and enters the credential in
   App Store Connect's App Review Information. Never put it in logs or chat.
5. Submit only after reviewing the credential and verifying sign-in. An unknown
   provider result must be inspected before any retry; don't take over an
   existing unrelated identity with the same email.

Review notes: This account is for Apple/Google review. Leads, profile and notes
are synthetic and isolated; project catalogue data is developer information.
Use Leads to open a sample record, record a contact outcome, add a note or create
a sample lead. Use Projects for search, filters, photos and original documents.
Use Profile to switch Arabic/English and opt into/test device notifications.
Sample phone numbers use the reserved +1 202 555 0100–0199 range.

## Validation

Local suite: 2308 passed, 49 environment-dependent tests skipped. Focused Linux
tests against disposable isolated PostgreSQL: 61 passed, test DB removed, no
real provider calls. Tests cover no employee creation, account separation,
persistent sample writes, deny-by-default APIs, missing workspace, grants,
owner-only setup, profile privilege injection and notification target ownership.
Live password entry and normal native sign-in remain owner-assisted steps.
