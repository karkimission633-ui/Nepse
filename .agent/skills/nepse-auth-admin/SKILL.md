---
name: nepse-auth-admin
description: Authentication, roles, row-level security and the admin panel for the NEPSE simulator, including admin-created user accounts, disabling and deleting users, resetting balances, and viewing all portfolios and trades. Use whenever the task involves login, sessions, user creation, roles, permissions, RLS policies, the /admin area, or a future public-signup switch.
---

# Auth + Admin

## Requirements (from the product owner)
- Prototype: **admin creates every account** (ID + password) and hands them out. No public signup yet.
- Later: public signup. Build it behind a flag now, disabled.
- Admin window is separate from the user app and can: create / disable / delete users, set or reset a user's balance, view all users' portfolios and trades.

## Login by ID, not email
Supabase Auth needs an email. Users type a short **username/ID**; map it internally to `${username}@nepsesim.local` (lowercase, validated `[a-z0-9_.-]{3,24}`). Never show the fake email in the UI. Login form: "User ID" + "Password".

## Roles
- `profiles(id uuid pk references auth.users on delete cascade, username text unique, display_name text, role text check (role in ('user','admin')) default 'user', is_active boolean default true, created_at timestamptz, must_change_password boolean default true)`
- Role lives ONLY in `profiles`, never in client-editable metadata.
- First admin: one-time seed script `scripts/seed-admin.ts` reading `ADMIN_USERNAME` / `ADMIN_PASSWORD` from env. Document it, do not commit secrets.

## Admin operations (server-only)
All live in Next.js route handlers or server actions under `/app/admin`, using the Supabase **service-role client created only in server code**. Every handler first verifies: session exists, `profiles.role = 'admin'`, `is_active = true`.

| Action | Implementation |
|---|---|
| Create user | `auth.admin.createUser({ email, password, email_confirm: true })`, insert `profiles`, insert `accounts` with chosen starting cash (default from config). Show the generated/entered password once for the admin to copy. |
| Disable | `profiles.is_active = false` and ban in Auth (`ban_duration`); open orders cancelled and cash reservations released. Reversible. |
| Enable | Reverse of the above. |
| Delete | Confirmation dialog requiring the username typed in. Deletes auth user (cascade). Warn that history is lost. |
| Reset password | Admin sets a new one; `must_change_password = true`. |
| Set balance | Set `accounts.cash`. Optional checkbox "Also reset portfolio" (cancel open orders, delete lots, clear trade history after archiving). Require confirmation. |
| View all | Read-only pages: users list (search, status), per-user portfolio, orders, trades, P&L. |

**Audit log:** `audit_log(id, admin_id, action, target_user_id, details jsonb, created_at)`. Every admin action writes a row. Add an "Activity" tab in admin.

## Row Level Security (enable on every table)
- `profiles`, `accounts`, `orders`, `lots`, `trades`: users can SELECT only their own rows. Admin can SELECT all via a `is_admin()` SQL helper (SECURITY DEFINER, checks `profiles`).
- INSERT/UPDATE/DELETE from the client: denied on `accounts`, `lots`, `trades`, `profiles`. Orders are created through a SQL function / server action that validates everything.
- `daily_prices`, `instruments`: SELECT for any authenticated user; writes only by service role (collector).
- Write a SQL test script that tries cross-user reads and writes and confirms they fail.

## Middleware
- Unauthenticated -> `/login`. Inactive user -> sign out + message "Account disabled, contact admin."
- `/admin/*` requires admin role, otherwise 404 (not 403) to avoid advertising it.
- `must_change_password` -> force `/change-password` before anything else.

## Security basics (non-negotiable)
- Password minimum 8 characters. Rate-limit login attempts (Supabase settings + simple server-side throttle).
- Service-role key only in server env. Search the final build output for it before finishing.
- No passwords or keys in logs, URLs, or error messages.

## Public signup (prepare, keep OFF)
- `NEXT_PUBLIC_ALLOW_SIGNUP=false` hides the signup route. When enabled later: email verification, CAPTCHA, per-IP rate limit, default starting cash from config. Do NOT build the UI until the owner asks, but do not hard-code anything that blocks it.

## Checkpoint tests
- [ ] Admin creates user; user logs in with ID + password
- [ ] Normal user visiting `/admin` gets 404
- [ ] User A cannot read User B's orders via the Supabase client
- [ ] Disabled user cannot log in and has no open orders
- [ ] Set balance + reset portfolio writes an audit row
