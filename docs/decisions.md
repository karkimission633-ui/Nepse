# Architecture & Design Decisions

## Phase 1 Decisions

### 1. Username-to-email mapping
- **Decision:** Map `username` → `${username}@nepsesim.local` internally for Supabase Auth
- **Reason:** Supabase Auth requires an email. Users type a short ID; the fake email is never shown in the UI.
- **Date:** 2026-10-16

### 2. Role storage
- **Decision:** Role (`user` | `admin`) stored in `profiles` table, not in JWT claims or Supabase user metadata
- **Reason:** Prevents client-side tampering. Role checked server-side on every admin request. RLS uses `is_admin()` SQL function.
- **Date:** 2026-10-16

### 3. Admin route hiding
- **Decision:** `/admin/*` returns 404 (not 403) for non-admin users
- **Reason:** Avoids advertising the existence of the admin panel to regular users.
- **Date:** 2026-10-16

### 4. Service-role key isolation
- **Decision:** `SUPABASE_SERVICE_ROLE_KEY` never has `NEXT_PUBLIC_` prefix, only imported in server-side files (`lib/supabase/admin.ts`, scripts)
- **Reason:** Prevents the key from reaching the browser. Key bypasses all RLS.
- **Date:** 2026-10-16

### 5. must_change_password flow
- **Decision:** Admin-created users have `must_change_password = true`. Middleware forces them to `/change-password`. After changing, a server route clears the flag using service-role.
- **Reason:** Users can't update their own profile row (RLS blocks it), so the flag must be cleared server-side.
- **Date:** 2026-10-16

### 6. Money representation
- **Decision:** `numeric` type in PostgreSQL for all monetary values. No floating point.
- **Reason:** Avoids rounding errors in fee calculations and balance tracking.
- **Date:** 2026-10-16

### 7. Disable user = ban in Auth + profiles flag
- **Decision:** Disabling a user sets `profiles.is_active = false` AND bans them in Supabase Auth (long ban duration). Enabling reverses both.
- **Reason:** Double protection: middleware checks the profile flag, and Supabase Auth itself rejects sign-in attempts.
- **Date:** 2026-10-16

### 8. audit_log.target_user_id ON DELETE SET NULL
- **Decision:** Changed `audit_log.target_user_id` FK from default NO ACTION to ON DELETE SET NULL via migration 002. `admin_id` remains NOT NULL / NO ACTION.
- **Reason:** Prepares for user deletion in phase 6. Without this fix, any cascade delete of a user who appears in audit log entries would fail with a FK violation. SET NULL preserves the audit row (the deleted username is recorded in `details` jsonb).
- **Date:** 2026-10-23

### 9. API routes excluded from must_change_password redirect
- **Decision:** Middleware does not redirect `/api/*` paths when `must_change_password` is true.
- **Reason:** The change-password page POSTs to `/api/clear-password-flag` to clear the flag. Without this exclusion, the POST itself gets redirected, making the flow impossible to complete.
- **Date:** 2026-10-23

### 10. /change-password requires authentication
- **Decision:** Removed `/change-password` from middleware's public paths. Only authenticated users can reach it.
- **Reason:** The page calls `supabase.auth.updateUser()` which requires a session. Unauthenticated access would show a form that can't work. Authenticated users with `must_change_password=true` still reach it via the middleware redirect.
- **Date:** 2026-10-23

### 11. TLS verification workaround scoped to one collector client
- **Decision:** `nepse-data-api` disables TLS verification for every request it makes (`market.py:148` and `security.py:94` set `session.verify = False`, plus `TCPConnector(ssl=False)` in all async methods). We do not inherit that as a project-wide setting. If the library is used, it is imported in exactly one module (`collector/nepse_client.py`) and nowhere else; that module must either re-enable verification on its own `requests.Session` or, only if NEPSE's certificate chain cannot be validated, disable it for that one client instance, with a comment naming the host and no automatic redirects. No other Python or Node code may set `verify=False` / `NODE_TLS_REJECT_UNAUTHORIZED=0`.
- **Reason:** Global certificate checking off turns every collector request into a MITM opportunity and hides the fact that we talk to a reverse-engineered endpoint. Confining it to one small module keeps the blast radius auditable and lets a future swap to an in-house client remove it in one place. Whether verification can be re-enabled against `www.nepalstock.com.np` is NOT VERIFIED.
- **Date:** 2026-11-05

### 12. Pin the collector library and split fetch from load
- **Decision:** (a) `nepse-data-api` is pinned to an exact version (`nepse-data-api==1.0.0.4`), never a range or `latest`; any upgrade is a reviewed change with a re-run of the research probe. (b) The daily job runs as **two separate processes**: a **fetch stage with no secrets** that calls the library and writes the raw response to a JSON file (plus fetch metadata: requested date, returned `businessDate`, row count, HTTP outcome), and a **load stage that holds the Supabase service key** and only parses that JSON and writes to Supabase. The library is never imported or called in a process that has `SUPABASE_SERVICE_ROLE_KEY` in its environment.
- **Reason:** The library is a 5-commit, single-author wrapper with TLS verification disabled and reverse-engineered endpoints — an upgrade or a compromised response could execute arbitrary code. Pinning makes the audited version the only one that can run. Splitting fetch and load means parser/library code never shares an address space with the key that bypasses RLS, and the JSON file becomes the audit boundary for exactly what the source returned.
- **Date:** 2026-11-05

