# Al Saeb staff app 3.0

Native React Native / Expo screens for existing Al Saeb employees and sales representatives. This replaces the former WebView entry point; the web CRM itself is unchanged.

## Included

- Staff sign-in with the existing Supabase account, verified TOTP MFA, encrypted native session storage and sign-out.
- Leads: search, status filters, current fifty-result batch, earlier follow-ups, details, contact outcomes, notes, permitted phone calls and manual lead creation.
- Projects: paginated catalogue, developer/emirate/sales filters, newest construction first, photos, current Arabic descriptions or English originals, payment plans, units, map location and original-language document links.
- Profile: name, phone, picture and Arabic/English interface preference.

The server remains the authority for company isolation, lead ownership, locked accounts, roles and allowed status transitions. No credentials or customer data ship with the app. Catalogue API access currently permits owner/admin/manager/sales_agent; other staff roles see an access error, never expanded permissions.

## Local development

Use Node 24, then `npm ci`, `npm run typecheck`, `npm test`, `npx expo-doctor` and `npx expo start`. Native sign-in targets `https://al-saeb-crm.online`; the app contains only public auth bootstrap configuration fetched from that server.

For the isolated design preview, set `EXPO_PUBLIC_DEMO_MODE=1` and run `npx expo start --web`. All preview records are fictional and writes stay in memory. Unset it for real use. The preview does not verify real authentication, native device behavior or production writes.

## Builds

Preserve the existing `com.alsaeb.crm` iOS/Android identity and EAS project. `staff-preview` creates an Android APK; `staff-store` creates store binaries. Neither profile submits or publishes automatically. Both force sample data off and run a build guard. Existing `production` profiles belong to the legacy release flow; use the staff profiles for this app.

This app has no monorepo package dependencies. Before packaging, set `EAS_NO_VCS=1` and `EAS_PROJECT_ROOT` to the absolute `apps/mobile` directory. The allowlist in `.easignore` restricts the upload to app source/config/assets. Inspect the archive with `eas build:inspect --stage archive` first. Never upload CRM datasets, server keys, local auth files or Play service-account JSON. Record the fixed source commit in the build message.

Use `--freeze-credentials --non-interactive`, without `--auto-submit`. If an existing signing profile is unavailable or expired, stop for the owner instead of replacing credentials. Check `eas account:usage etch.2002 --json` before consuming build quota. Do not buy a plan.

## Release checks still required

Native binary compilation and an Android/iOS device run, existing staff login/MFA, server permission checks for at least two staff roles, a consenting test lead write, image picker, signed document download, session refresh and sign-out. Then store screenshots, declarations and owner approval for submission. Passing JS export or the sample-data browser preview is not evidence that these steps passed.

The old `lib/` helpers and Arabic legacy build instructions are retained for history but are not imported by `index.ts`. Optional native push registration, a notification inbox and a self-test are enabled. Background location tracking and WebView behavior are not enabled.

## Store review account

The owner prepares an authenticated review identity at `/api/admin/mobile-review/setup` and personally sets its password. This is not an employee and cannot receive CRM leads. The server stores sample leads, notes, profile and review device tokens in the separate `mobile_review_accounts` table; default-deny middleware and a second auth guard prevent access to production customer/employee APIs. Public developer catalogue data remains available. All review changes stay in the separate workspace. No demo login or credential ships in the binary.
