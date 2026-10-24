# NEPSE Simulator — Progress Log

## Phase 1: Schema + Auth + Admin Shell  |  2026-10-24  |  Status: PASSED

Built:
- Full Postgres schema (9 tables: profiles, accounts, audit_log, instruments, daily_prices, app_config, orders, lots, trades)
- `is_admin()` SECURITY DEFINER helper function
- RLS enabled on all tables; SELECT-only policies (own rows for users, all rows for admins)
- No INSERT/UPDATE/DELETE policies on restricted tables (profiles, accounts, lots, trades)
- Supabase clients: browser (anon), server (anon), admin (service-role)
- Seed admin script (`scripts/seed-admin.ts`)
- Login page (username → `@nepsesim.local` mapping, disabled-user detection via `/api/login-status`)
- Change-password page with `must_change_password` flow (`window.location.assign`, 15s slow warning)
- Proxy (middleware): unauth → /login, disabled → signout + message, must_change_password → /change-password, /admin → 404 for non-admin
- Admin panel: create user, enable/disable user
- Audit log: every admin action writes a row; Activity Log page in admin
- Dashboard shell with cash/starting balance display
- Custom 404 page (`app/not-found.tsx`) with plain `<a>` link
- `/api/login-status`: server-side disabled-account check (service-role, returns only `{disabled: bool}`)
- `.env.example` with all variable names (no secrets)
- `docs/decisions.md`, `docs/fees-verification.md`
- Migration 002: `audit_log.target_user_id ON DELETE SET NULL`
- RLS test script (`scripts/test-rls.ts`) with 22 automated checks

Verified:
- `npm run lint` → 0 errors, 3 warnings (2× intentional `window.location.assign`, 1× unused `clientB` in test script)
- `npx tsc --noEmit` → exit code 0, no errors
- `npm run build` → exit code 0, 13 routes (7 static, 6 dynamic)
- `npm run test-rls` → 22/22 PASS (cross-user isolation, write blocks, allowed reads, anon denial)
- Admin logs in and reaches /admin ✓ (manual browser)
- Admin creates a user ✓ (manual browser)
- New user forced to change password, then reaches dashboard ✓ (manual browser)
- Normal user gets 404 on /admin ✓ (manual browser)
- Logged-out visit to /change-password redirects to /login ✓ (manual browser)
- Disabled user blocked, sees "Account disabled. Contact the admin." ✓ (manual browser)
- Wrong password shows generic invalid message ✓ (manual browser)
- Audit page shows create and disable rows ✓ (manual browser)
- 404 page "Go to Dashboard" link works ✓ (manual browser)
- Change-password page finishes promptly ✓ (manual browser)
- Security: `SUPABASE_SERVICE_ROLE_KEY` only in server files (lib/supabase/admin.ts, scripts/*.ts)
- Security: No `SERVICE_ROLE` key values in `.next/` build output (only SDK doc comments in SSR chunks)
- Security: No `eyJ` JWT strings leaked in build output
- Security: `createAdminClient` only imported in server-side `route.ts` files, never in client components

NOT verified:
- Reset-password and delete-user admin actions (not built, phase 6)
- Fee calculation correctness (fee values in app_config are UNVERIFIED, see docs/fees-verification.md)
- No automated unit test suite in phase 1 (only RLS integration test)

Known issues / shortcuts:
- Default starting cash hard-coded at 50000 in the create-user route (should read from app_config)
- Reset-password and delete-user not built yet (phase 6)
- `/api/login-status` reveals whether a username is disabled — rate-limit or remove before public signup
- No automated unit tests in phase 1 (RLS test is the only automated check)
- Fee values in config are UNVERIFIED (see docs/fees-verification.md)
- `NEXT_PUBLIC_ALLOW_SIGNUP` flag exists in .env.example but is not wired into any code

Decisions:
- Admin accounts cannot be deleted (only disabled) to preserve audit trail integrity
- `audit_log.target_user_id` changed to ON DELETE SET NULL so user deletion doesn't fail
- API routes excluded from `must_change_password` proxy redirect so `/api/clear-password-flag` works
- `/change-password` removed from public paths (requires authentication)
- `window.location.assign` used instead of Next.js router for post-auth navigation (proxy needs full page load)
- All decisions also recorded in `/docs/decisions.md`

Needs human:
- Verify fee values in `docs/fees-verification.md` against current NEPSE/SEBON/IRD schedules
- Approval to proceed to Phase 2
