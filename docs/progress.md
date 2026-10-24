# NEPSE Simulator — Progress Log

## Phase 1: Schema + Auth + Admin Shell  |  2026-10-23  |  Status: PARTIAL

Built:
- Full Postgres schema (9 tables: profiles, accounts, audit_log, instruments, daily_prices, app_config, orders, lots, trades)
- `is_admin()` SECURITY DEFINER helper function
- RLS enabled on all tables; SELECT-only policies (own rows for users, all rows for admins)
- No INSERT/UPDATE/DELETE policies on restricted tables (profiles, accounts, lots, trades)
- Supabase clients: browser (anon), server (anon), admin (service-role)
- Seed admin script (`scripts/seed-admin.ts`) reading ADMIN_USERNAME / ADMIN_PASSWORD from env
- Login page (username → `@nepsesim.local` mapping)
- Change-password page with `must_change_password` flow
- Middleware: unauth → /login, disabled → signout + message, must_change_password → /change-password, /admin → 404 for non-admin
- Admin panel: create user, enable/disable user, reset password, delete user (typed confirmation)
- Audit log: every admin action writes a row; Activity Log page in admin
- Dashboard shell with cash/starting balance display
- Persistent footer: "Simulated trading with virtual money. Not financial advice."
- Custom 404 page (`app/not-found.tsx`)
- `.env.example` with all variable names (no secrets)
- `docs/decisions.md` (7 decisions), `docs/fees-verification.md` (fee schedule, UNVERIFIED)
- Migration 002: `audit_log.target_user_id ON DELETE SET NULL` for safe user deletion

Verified:
- `npm run lint` → exit code 0, no errors
- `npm run typecheck` (tsc --noEmit) → exit code 0, no errors
- `npm run build` → exit code 0, all 12 routes compiled (6 static, 6 dynamic)
- Security: `SERVICE_ROLE` not found in `.next/` build output (JS or HTML)
- Security: No `NEXT_PUBLIC_SUPABASE_SERVICE` prefix anywhere in repo
- Security: No JWT-like strings (`eyJ`) leaked in build output
- Security: `createAdminClient` only imported in 5 server-only `route.ts` files, never in client components
- `.gitignore` correctly excludes `.env*` but allows `!.env.example`
- Middleware excludes `/api/` routes from `must_change_password` redirect (fixes critical bug)

NOT verified:
- Admin creates user; user logs in — requires Supabase project + migration applied + seed-admin run (needs human)
- User gets 404 on /admin — requires running app with real Supabase connection
- User A cannot read User B's data — requires 2 users + Supabase connection; RLS structural checks in `rls_test.sql` can be run manually
- Disabled user is blocked — requires live app + Supabase
- Audit row written on admin actions — requires live app + Supabase
- Delete user cascades correctly — requires migration 002 applied to Supabase
- `npm test` — no test suite exists for phase 1 (RLS test is manual SQL)

Known issues / shortcuts:
- Next.js 16 deprecation warning: "middleware" convention → "proxy" (cosmetic; does not affect functionality)
- Default starting cash hard-coded to 50000 in create-user route and seed-admin; should read from `app_config.default_starting_cash` via `lib/config.ts` in a later phase
- `NEXT_PUBLIC_ALLOW_SIGNUP=false` is in `.env.example` but no code references it yet (per spec: "do NOT build the UI until the owner asks")
- Fee values in `app_config` seed are UNVERIFIED — owner must confirm against current NEPSE/SEBON/IRD schedules

Decisions:
- Admin accounts cannot be deleted (only disabled) to preserve audit trail integrity (`audit_log.admin_id` is NOT NULL)
- `audit_log.target_user_id` changed to ON DELETE SET NULL so user deletion doesn't fail
- API routes excluded from `must_change_password` middleware redirect so `/api/clear-password-flag` works
- `/change-password` removed from public paths (requires authentication)
- All decisions also recorded in `/docs/decisions.md`

Needs human:
1. Run migration 002 (`002_audit_log_fk_fix.sql`) in Supabase SQL Editor
2. Confirm migration 001 was already applied (check if `profiles` table exists)
3. Add to `.env.local`: `ADMIN_USERNAME=<your choice>` and `ADMIN_PASSWORD=<your choice>` (min 8 chars)
4. Add to `.env.local`: `NEXT_PUBLIC_ALLOW_SIGNUP=false`
5. Run `npm run seed-admin` to create the first admin user
6. Manually test: log in as admin → create a user → log in as that user → verify 404 on /admin → verify change-password flow
7. Run `rls_test.sql` in Supabase SQL Editor to verify RLS structural checks
8. Verify fee values in `docs/fees-verification.md` against current schedules
