# NEPSE Simulator — Session Report
**Date:** 2026-10-23  
**Scope:** Phase 1 fixes, Next.js 16 migration, seed/tooling improvements

---

## Round 1: Phase 1 Issue Audit

**Request:** Fix 5 specific issues (A–F) found in an earlier inspection.

**Result:** All 5 items were already implemented — no changes needed.

| Issue | Description | Status |
|-------|-------------|--------|
| A | API routes excluded from `must_change_password` redirect | Already fixed ([proxy.ts:73](file:///c:/Portfolio%20project/Nepse%20sim/proxy.ts#L73)) |
| B | `/change-password` requires session | Already correct ([proxy.ts:40-47](file:///c:/Portfolio%20project/Nepse%20sim/proxy.ts#L40-L47)) |
| C | `.gitignore` tracks `.env.example` | Already present ([.gitignore:35](file:///c:/Portfolio%20project/Nepse%20sim/.gitignore#L35)) |
| E | Migration 002 for audit FK | Already exists ([002_audit_log_fk_fix.sql](file:///c:/Portfolio%20project/Nepse%20sim/supabase/migrations/002_audit_log_fk_fix.sql)) |
| F | `app/not-found.tsx` 404 page | Already exists ([not-found.tsx](file:///c:/Portfolio%20project/Nepse%20sim/app/not-found.tsx)) |

**Verification:** `npm run lint` ✅ · `npx tsc --noEmit` ✅ · `npm run build` ✅

---

## Round 2: Next.js 16 Middleware → Proxy Migration

**Request:** Rename the `middleware` convention to `proxy` for Next.js 16 to eliminate the deprecation warning.

**What changed:**

| File | Change |
|------|--------|
| `middleware.ts` → [`proxy.ts`](file:///c:/Portfolio%20project/Nepse%20sim/proxy.ts) | Renamed by official codemod |

**Method:** Ran the official codemod:
```
npx @next/codemod@canary middleware-to-proxy . --force
```

**What the codemod did automatically:**
1. Renamed `middleware.ts` → `proxy.ts`
2. Renamed `export async function middleware` → `export async function proxy`
3. All routing logic left unchanged

**Verification:** `npm run lint` ✅ · `npx tsc --noEmit` ✅ · `npm run build` ✅ (deprecation warning gone)

**Browser test:** Dev server confirmed `proxy.ts` in request logs. Unauthenticated `/dashboard` correctly redirected to `/login`.

---

## Round 3: Seed Script & Tooling Fixes

**Request:** Fix seed-admin failures, add check-db script, harden migration 002.

### Files Changed

#### 1. [`scripts/seed-admin.ts`](file:///c:/Portfolio%20project/Nepse%20sim/scripts/seed-admin.ts) — Rewritten

**Problems fixed:**
- `dotenv/config` import removed — `tsx --env-file=.env.local` handles env loading natively
- Added **pre-flight table check**: queries `profiles` and `accounts` before doing anything; exits with "Run the SQL migrations in Supabase first" if they're missing
- **Idempotent / re-runnable**: if auth user already exists but profile or account row is missing, repairs the missing rows instead of skipping or failing
- **Rollback on failure**: if profile or account insert fails after auth user creation, deletes the auth user and reports the real error
- Never prints passwords or keys

#### 2. [`scripts/check-db.ts`](file:///c:/Portfolio%20project/Nepse%20sim/scripts/check-db.ts) — New

Verifies all 9 required tables exist:

```
profiles         OK
accounts         OK
audit_log        OK
orders           OK
lots             OK
trades           OK
app_config       OK
daily_prices     OK
instruments      OK
```

Also attempts to verify the `audit_log.target_user_id` FK uses `ON DELETE SET NULL`. Since PostgREST doesn't expose `information_schema`, it prints a SQL query the user can run in the Supabase SQL Editor for manual verification.

#### 3. [`package.json`](file:///c:/Portfolio%20project/Nepse%20sim/package.json) — Updated scripts

```diff
-"seed-admin": "npx tsx scripts/seed-admin.ts"
+"seed-admin": "npx tsx --env-file=.env.local scripts/seed-admin.ts",
+"check-db": "npx tsx --env-file=.env.local scripts/check-db.ts"
```

#### 4. [`supabase/migrations/002_audit_log_fk_fix.sql`](file:///c:/Portfolio%20project/Nepse%20sim/supabase/migrations/002_audit_log_fk_fix.sql) — Hardened

```diff
-DROP CONSTRAINT audit_log_target_user_id_fkey;
+DROP CONSTRAINT IF EXISTS audit_log_target_user_id_fkey;
```
```diff
+-- Reload PostgREST schema cache so new constraints are visible immediately
+NOTIFY pgrst, 'reload schema';
```

**Verification:** `npm run lint` ✅ · `npx tsc --noEmit` ✅ · `npm run build` ✅

---

## Commands for the User

Run migrations first (paste into Supabase SQL Editor in order):
1. [`001_initial_schema.sql`](file:///c:/Portfolio%20project/Nepse%20sim/supabase/migrations/001_initial_schema.sql)
2. [`002_audit_log_fk_fix.sql`](file:///c:/Portfolio%20project/Nepse%20sim/supabase/migrations/002_audit_log_fk_fix.sql)

Then from the terminal:
```bash
npm run check-db      # verify all tables exist
npm run seed-admin    # create the admin user (needs ADMIN_USERNAME + ADMIN_PASSWORD in .env.local)
```

---

## Files Not Touched

No changes were made to any application code, components, pages, API routes, or the 001 migration. No features were added or removed.
