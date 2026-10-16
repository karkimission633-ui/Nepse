# NEPSE Simulator: Antigravity Skill Pack

## Install
1. Create your project folder and open it in Antigravity.
2. Copy the `.agent/` folder from this pack into the project root, so you have `.agent/skills/nepse-*/SKILL.md`.
3. In Antigravity, confirm the six skills appear (they load by their `description`).

## First prompt to give Antigravity
> Read the nepse-sim-master skill and follow its build order. Start with phase 1 (schema, auth, admin shell). Stop at the phase 1 checkpoint and report what you built and how you tested it. Do not start phase 2 until I say so.

Repeat per phase: "Proceed to phase N, stop at the checkpoint."

## What YOU must provide (the agent cannot)
- A Supabase project: `SUPABASE_URL`, anon key, service-role key (keep the service key out of git).
- A GitHub repo with the secrets `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` for the collector.
- `ADMIN_USERNAME` / `ADMIN_PASSWORD` for the first admin seed.
- Later: confirm every value in `/docs/fees-verification.md` against current NEPSE/SEBON rules.
- Before public launch: contact NEPSE about licensed data access.

## Skills
| Skill | Use |
|---|---|
| nepse-sim-master | Goal, stack, build order, global rules |
| nepse-data-collector | NEPSE data fetching, backfill, cron |
| nepse-trading-engine | Orders, fills, fees, tax, T+2, tests |
| nepse-auth-admin | Login by ID, roles, RLS, admin panel |
| nepse-ui-design | Design system, pages, dark/light |
| nepse-progress-review | Evidence-based checks, progress log, per-phase gates |
