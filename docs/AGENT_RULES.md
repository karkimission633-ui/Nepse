# Agent Rules: NEPSE Paper-Trading Simulator
Read this file and docs/HANDOFF.md before doing anything. Several different AI agents work on this repo one at a time; these rules keep them consistent. A supervisor (Claude) writes your task. Do ONLY that task.

## Product
Web app where invited beginners practise trading NEPSE stocks with virtual money (default Rs 50,000) using real end-of-day NEPSE prices. Value = teaching layer: transparent costs, explained order outcomes, trade journal and review. NEPSE's own demo trading and ShareKheladi already offer plain virtual trading, so do not compete on market information.

## Stack
Next.js 16 (App Router, TypeScript, Tailwind, `proxy.ts` not middleware), Supabase (Postgres, Auth, RLS), Python collector on GitHub Actions. Windows + PowerShell dev machine (use `npm.cmd`/`npx.cmd` if scripts are blocked).

## Core design (do not change)
- Price-taker model: orders fill against real prices in our DB. No internal order book, no bots.
- End-of-day data only. Orders placed today fill on the next trading day's data.
- Engine takes `as_of_date` as a parameter and never reads "today"; replay-ready via optional `session_id` later.
- All fee/tax/limit values live in `app_config`, are UNVERIFIED, and must never be called official.
- Trading week is Mon-Fri; a weekday can still be a holiday.

## Build order (v1 = phases 1 to 6)
1 Schema/auth/admin shell: DONE. 2 Data collector (research gate first). 3 Market pages. 4 Trading engine. 5 Portfolio, ledger, cost breakdown. 6 Trade journal + review. 7 Admin extras. 8 Polish.
OUT OF SCOPE unless the supervisor says so: historical replay, scenario lab, strategy comparison, leaderboards, classroom, AI features, public signup, intraday data.

## Security rules (non-negotiable)
- NEVER read, print, quote, upload or commit `.env.local` or any `.env*` file except `.env.example`. You may check that a variable NAME exists, never its value. If you need a value, tell the human the variable name.
- `SUPABASE_SERVICE_ROLE_KEY` is server/script-only. Never `NEXT_PUBLIC_`, never in client components.
- Clients must never write cash, lots or trades. Money changes only in server code or SECURITY DEFINER SQL.
- Use `numeric` in SQL and a decimal approach in code. Never floating point for money.
- Do not scrape NEPSE or any site in bulk. Max ~1 request/second, clear User-Agent. Data source stays behind the `PriceSource` adapter. Aggregator sites are not a primary source.
- Never run anything against the real database or run a backfill unless the task says so. Prefer `--dry-run`.
- Do not weaken, skip or delete tests to make them pass.

## How to work
1. Do one task at a time, the smallest change that satisfies it. Do not refactor or add features.
2. New SQL goes in a NEW numbered migration file. Never edit an applied migration.
3. Before saying "done": run `npm run verify` (lint, typecheck, build, secret scan) and the task's own tests. Show real output. Anything you could not run is "NOT VERIFIED".
4. Keep chat output short. Do not paste long files back.
5. Finish with: files changed, commands run with results, what is NOT verified, risks, and what you assume. Then stop and wait.
6. When stopping or running out of budget, update docs/HANDOFF.md (state, next task, known issues) and tell the human to commit.
