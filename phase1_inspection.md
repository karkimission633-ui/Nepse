# Phase 1 Inspection Report

## What is built and appears complete

| Item | Files | Notes |
|---|---|---|
| **Migration SQL** | [`001_initial_schema.sql`](file:///c:/Portfolio%20project/Nepse%20sim/supabase/migrations/001_initial_schema.sql) | All 9 tables, `is_admin()` function, RLS enabled on all tables, SELECT-only policies, indexes, seed config values. Looks complete. |
| **Supabase clients** | [`client.ts`](file:///c:/Portfolio%20project/Nepse%20sim/lib/supabase/client.ts), [`server.ts`](file:///c:/Portfolio%20project/Nepse%20sim/lib/supabase/server.ts), [`admin.ts`](file:///c:/Portfolio%20project/Nepse%20sim/lib/supabase/admin.ts) | Browser (anon), Server (anon), Admin (service-role). Correctly separated. Service-role only in admin.ts. |
| **Seed admin script** | [`seed-admin.ts`](file:///c:/Portfolio%20project/Nepse%20sim/scripts/seed-admin.ts) | Reads `ADMIN_USERNAME`/`ADMIN_PASSWORD` from env, validates, creates auth user + profile + account. Has rollback. Skips if exists. |
| **Login page** | [`login/page.tsx`](file:///c:/Portfolio%20project/Nepse%20sim/app/login/page.tsx) | Username → `@nepsesim.local` mapping, validation, Suspense boundary for `useSearchParams`. |
| **Change password** | [`change-password/page.tsx`](file:///c:/Portfolio%20project/Nepse%20sim/app/change-password/page.tsx) | Validates 8+ chars, match confirmation, calls Supabase `updateUser`, then POSTs to `/api/clear-password-flag`. |
| **Clear password flag API** | [`clear-password-flag/route.ts`](file:///c:/Portfolio%20project/Nepse%20sim/app/api/clear-password-flag/route.ts) | Verifies session, uses admin client to clear `must_change_password`. |
| **Middleware** | [`middleware.ts`](file:///c:/Portfolio%20project/Nepse%20sim/middleware.ts) | Unauth → `/login`, disabled → redirect with param, `must_change_password` → `/change-password`, `/admin` → 404 rewrite for non-admin. |
| **Admin create-user API** | [`create-user/route.ts`](file:///c:/Portfolio%20project/Nepse%20sim/app/admin/api/create-user/route.ts) | Verifies admin, validates input, creates auth user + profile + account, audit log, rollback on failure. |
| **Admin toggle-user API** | [`toggle-user/route.ts`](file:///c:/Portfolio%20project/Nepse%20sim/app/admin/api/toggle-user/route.ts) | Enable/disable with Auth ban + profile flag. Prevents self-disable. Audit log. |
| **Admin UI** | [`admin/page.tsx`](file:///c:/Portfolio%20project/Nepse%20sim/app/admin/page.tsx), [`admin-users-client.tsx`](file:///c:/Portfolio%20project/Nepse%20sim/app/admin/admin-users-client.tsx), [`admin/layout.tsx`](file:///c:/Portfolio%20project/Nepse%20sim/app/admin/layout.tsx) | Users list, create-user form, enable/disable buttons, admin layout with nav. |
| **Audit log page** | [`admin/audit/page.tsx`](file:///c:/Portfolio%20project/Nepse%20sim/app/admin/audit/page.tsx) | Lists recent 100 audit entries with admin/target username joins. |
| **Dashboard** | [`dashboard/page.tsx`](file:///c:/Portfolio%20project/Nepse%20sim/app/dashboard/page.tsx), [`dashboard-client.tsx`](file:///c:/Portfolio%20project/Nepse%20sim/app/dashboard/dashboard-client.tsx) | Placeholder with cash/starting balance display, sign-out, admin link. |
| **Persistent footer** | [`layout.tsx`](file:///c:/Portfolio%20project/Nepse%20sim/app/layout.tsx) | "Simulated trading with virtual money. Not financial advice." |
| **RLS test script** | [`rls_test.sql`](file:///c:/Portfolio%20project/Nepse%20sim/supabase/tests/rls_test.sql) | Structural checks (RLS enabled, policies exist, no write policies on restricted tables). |
| **Docs** | [`decisions.md`](file:///c:/Portfolio%20project/Nepse%20sim/docs/decisions.md), [`fees-verification.md`](file:///c:/Portfolio%20project/Nepse%20sim/docs/fees-verification.md) | 7 decisions documented, fee schedule documented as UNVERIFIED. |
| **`.env.example`** | [`.env.example`](file:///c:/Portfolio%20project/Nepse%20sim/.env.example) | Already exists with all 7 variable names. |

## What is missing or half-finished

| # | Item | Status | Detail |
|---|---|---|---|
| 1 | **`/docs/progress.md`** | ❌ Missing | Required by `nepse-progress-review`. Must be created at end of phase 1. |
| 2 | **`.env.local` missing vars** | ⚠️ Partial | Has the 3 Supabase keys. Missing: `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `NEXT_PUBLIC_ALLOW_SIGNUP`. You'll add the first two yourself. |
| 3 | **`.gitignore` excludes `.env.example`** | 🐛 Bug | `.env*` glob matches `.env.example`. Need to add `!.env.example` exclusion so it gets committed. |
| 4 | **`lib/config.ts`** | ❌ Missing | Master skill says config values from `app_config` should be accessible via `lib/config.ts`. Not strictly needed until phase 4, but the seed script hard-codes `50000` instead of reading from config. Acceptable for now. |
| 5 | **`NEXT_PUBLIC_ALLOW_SIGNUP` not wired** | ⚠️ Not used | The flag is in `.env.example` but no code references it. Acceptable per skill ("do NOT build the UI until the owner asks"), but the variable should at least be in `.env.local`. |
| 6 | **No `not-found.tsx` page** | ⚠️ Gap | Middleware rewrites non-admin `/admin` visits to `/not-found`, but there's no custom `not-found` page. Next.js default may work, but an explicit one is safer. |
| 7 | **Admin "reset password" action** | ❌ Missing | `nepse-auth-admin` lists: "Admin sets a new one; `must_change_password = true`". No API route or UI for this. |
| 8 | **Admin "delete user" action** | ❌ Missing | `nepse-auth-admin` lists: "Confirmation dialog requiring the username typed in. Deletes auth user (cascade)." No API route or UI. |
| 9 | **Middleware doesn't exclude API routes from `must_change_password`** | ⚠️ Potential bug | If the user's session has `must_change_password=true`, the middleware would redirect `/api/clear-password-flag` to `/change-password`, which would mean the POST to clear the flag would fail with a redirect. Needs investigation — the matcher might exclude API routes, but the pattern `/((?!_next/static|...))` matches `/api/*`. |
| 10 | **Phase 1 has no automated tests** | ⚠️ Noted | No `npm test` script or test files exist. The RLS test is manual SQL. The progress-review skill calls for `npm test`; it will be N/A for this phase. |

## Suspected issues or security concerns

| # | Issue | Severity | Detail |
|---|---|---|---|
| A | **Middleware redirect loop for `must_change_password` + API calls** | 🔴 High | When a user with `must_change_password=true` POSTs to `/api/clear-password-flag`, the middleware will redirect that POST to `/change-password`. The change-password page will never be able to clear the flag. This is a **blocking bug**. |
| B | **Middleware `/change-password` listed as public path** | 🟡 Medium | `/change-password` is in `isPublicPath`, meaning an **unauthenticated** user can visit it. The page then calls `supabase.auth.updateUser()` which would fail without a session, but it's better to protect the route so only authenticated users reach it. |
| C | **`.gitignore` blocks `.env.example`** | 🟡 Medium | The file won't be tracked by git. Easy fix. |
| D | **`create-user` default cash is hard-coded `50000`** | 🟢 Low | Should come from `app_config.default_starting_cash` via a config helper. Acceptable shortcut for phase 1 but should be noted. |
| E | **Audit log foreign keys block user deletion** | 🟡 Medium | `audit_log.admin_id` and `audit_log.target_user_id` reference `profiles(id)`. When deleting a user (cascade from `auth.users`), `profiles` row deletes, but `audit_log` rows referencing that user as `target_user_id` would fail with FK violation. Need `ON DELETE SET NULL` on `target_user_id` (it's already nullable). `admin_id` has `NOT NULL` which is fine if admins are never deleted, but should be considered. |

## Summary

The repo is **well-structured and ~75% complete for Phase 1**. The major functional pieces (schema, auth, admin create/disable, login, change-password, middleware routing, audit log) are all present and appear correct.

**Critical fix needed:** The middleware must not redirect API routes when `must_change_password` is true, or the change-password flow is broken.

**Missing Phase 1 items to build:**
1. Fix middleware API route exclusion (bug A)
2. Fix middleware `/change-password` public path logic (concern B)
3. Fix `.gitignore` to allow `.env.example` (concern C)
4. Add admin "reset password" API + UI
5. Add admin "delete user" API + UI (with typed confirmation)
6. Add `app/not-found.tsx` page
7. Fix `audit_log.target_user_id` FK to `ON DELETE SET NULL`
8. Create `/docs/progress.md`
