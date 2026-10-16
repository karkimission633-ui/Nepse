---
name: nepse-sim-master
description: Master brief for the NEPSE paper-trading simulator web app. Use this FIRST whenever working anywhere in this repo, planning features, deciding architecture, ordering build phases, or when unsure which other nepse-* skill applies. Covers product goal, stack, repo layout, build order, and global rules.
---

# NEPSE Simulator: Master Brief

## Product
A web app where Nepali beginners practice trading NEPSE stocks with virtual money, using REAL NEPSE prices. Users get a virtual starting balance (default Rs 50,000, set per user by admin). Goal: teach when profit and loss happen, including real fees and rules. It is a SIMULATOR, not a market.

## Core design decision (do not change)
**Price-taker model.** Orders execute against real NEPSE prices from our own database. There is NO internal order book and NO bots. A virtual order can never move a price, so "market crash from big buyers" is impossible. Realism comes from rules (see nepse-trading-engine), not from simulating other traders.

## Stack
- Frontend + server: Next.js (App Router) + TypeScript + Tailwind CSS
- Database + auth: Supabase (Postgres, Auth, Row Level Security)
- Data collector: Python 3.11, runs on GitHub Actions cron, writes to Supabase
- Charts: TradingView `lightweight-charts` (keep its required attribution)
- Hosting: Vercel (app) + Supabase (db). Free tiers are fine for prototype.

## Repo layout
```
/app                Next.js routes (user app under /(app), admin under /admin)
/components         UI components
/lib                supabase clients, trading-engine, formatters, config
/supabase/migrations  SQL schema + RLS policies
/collector          Python data collector (see nepse-data-collector)
/docs               fees-verification.md, decisions.md
```

## Build order (stop and report at each checkpoint; do not run ahead)
1. **Schema + auth + admin shell.** Migrations, RLS, seed first admin, login, admin creates users. Checkpoint: admin creates a user, that user logs in, cannot reach /admin.
2. **Data collector + backfill.** Adapter pattern, 1 to 2 years of history, daily cron. Checkpoint: `daily_prices` populated, 5 random symbols manually matched to nepalstock.com.
3. **Market pages.** Symbol list, stock detail with candlestick chart, "data as of" banner.
4. **Trading engine.** Orders, fills, fees, holdings, T+2, CGT. Unit tests mandatory. Checkpoint: test suite green.
5. **Portfolio + order history + P&L.**
6. **Admin features.** Disable/delete users, set/reset balance, view all portfolios and trades.
7. **Polish.** Dark/light, empty states, mobile layout, accessibility.
8. **Later (not now):** public signup (flag only), leaderboard, challenges.

## Global rules
- Never expose `SUPABASE_SERVICE_ROLE_KEY` to the browser. No `NEXT_PUBLIC_` prefix on it, ever.
- Users must never be able to change their own cash, holdings or fills from the client. Money changes only inside server code or SECURITY DEFINER SQL functions.
- All fee rates, limits and rules live in the `app_config` table / `lib/config.ts`, never hard-coded in logic.
- Every page that shows prices must show the data date. Prices are end-of-day, not live. Say so in the UI.
- Show a persistent footer: "Simulated trading with virtual money. Not financial advice."
- Write unit tests for all money math. Use `numeric` in SQL and integer paisa or a decimal library in TypeScript; never floating point for money.
- Ask the human before: adding paid services, changing the stack, or scraping anything beyond what nepse-data-collector allows.
- Record every non-obvious decision in `/docs/decisions.md`.
- At the end of every phase, follow nepse-progress-review: run the checks, update `/docs/progress.md`, report with evidence, and wait for approval before the next phase.

## Related skills
nepse-data-collector, nepse-trading-engine, nepse-auth-admin, nepse-ui-design, nepse-progress-review
