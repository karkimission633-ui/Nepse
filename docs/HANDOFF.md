# Handoff State (update this at the end of every session)
Last updated by: Buffy (Freebuff) on 2026-11-06
Last commit: (uncommitted working tree; commit before the next session)

## Where we are
- Phase 1 (schema, auth, admin shell): DONE, manually tested, RLS isolation script 22/22 pass, pushed to the private GitHub repo.
- Phase 2 (data collector): **research gate DONE (2026-11-05)**, plus a follow-up history-depth probe (11 requests, cap 14) the same day. Findings and verdict in `docs/phase2-research.md`: `nepse-data-api` 1.0.0.4 is **USABLE WITH LIMITS** — forward end-of-day collection plus a one-year daily backfill. No adapter, backfill, daily job, workflow or collector tests exist yet — do not start them without the supervisor's go-ahead.
- Migration `003` exists locally but is NOT applied; it is missing the `source` and `fetched_at` columns required for provenance. Do not apply it as is.
- `collector/smoke_test.py` was actually run (11 dated snapshots). `collector/research_probe.py` was rewritten as a request-capped read-only probe; both print to stdout only.
- **Latest-session check 2026-11-06 (6/6 requests, cap 6)**: market closed (`isOpen: "Pre Open CLOSE"`, `asOf 2026-11-06T10:45`), 2026-11-05 is a final session with 349 rows, 0 null closes, and NABIL/SBL matched ShareSansar exactly. Addendum in `docs/phase2-research.md` §7 and probe in `collector/latest_session_check.py`. Volume was NOT read (wrong field name, cap spent). Nothing was applied, backfilled or written to a database.

## Key research facts (details in docs/phase2-research.md)
- Works today: 570 non-delisted securities / 651 companies; latest completed session 2026-11-04 with 358 complete OHLCV rows. 4 Nov and 3 Nov values matched public pages 6/6.
- Library sends data only to `www.nepalstock.com.np`, needs no credentials, and silently disables TLS verification (decision 11 scopes any workaround to a single client module).
- **Symbol-level history endpoint is dead**: `/api/nots/market/graphdata/{id}` returns HTTP 500 for every symbol tried.
- **Dated market snapshots do work back to 2025-11-05** (312 rows; 2026-09-28 → 357, 2026-09-29 → 363). 2025-05-05/06 and 2024-11-04/05 return HTTP 500. So a ~12-month backfill is feasible at one request per trading day; a two-year backfill is not.
- Dated snapshots return `[]` on both holidays and failures (no exception). Treat an empty/short result as an error and compare `businessDate`.
- Live endpoint is intraday (`closePrice = null`, row count still growing); only use dated data after close.
- Prices are raw, no adjusted close; delisted/merged names are only partly identified (651 companies vs 570 non-delisted securities, 216 symbols differ).
- **2026-11-05 is final: 349 rows, every `businessDate` = 2026-11-05, 0 null `closePrice`.** The **undated** `get_today_price()` returned **0 rows** on closed Friday 2026-11-06 — it does not fall back to the last session. Always pass an explicit `businessDate` and assert the returned date.
- The dated row schema field is **`totalTradedQuantity`** (not `totalTradeQuantity`; the latter is null). NABIL 2026-11-05: O553/H553/L545/C550, prev 550, vol 54,860 (volume from the public page only).
- Repeat calls for 2026-09-29 were identical across all 363 symbols (0 field diffs). On 2026-09-29 NABIL previous close = 567.0 = 2026-09-28 close: **no bonus adjustment**, contradicting the public "29 Sep bonus, 566 → 539.05" claim.
- Backfill math: ~220 sessions/year; 2 requests/day uncached (1 with a warm `market-open` cache) at 1.2 s → one year ≈ 264 requests ≈ 5.3 min. A resumable backfill needs a per-source `businessDate` watermark, idempotent upsert, one retry on the next trading day after a failure, and must record HTTP 500/0 rows as a gap — never as "market closed".
- Decisions 11 and 12 govern the collector: TLS workaround confined to one client module; `nepse-data-api==1.0.0.4` pinned; fetch stage has no secrets and writes JSON, load stage holds the service key and only reads that JSON.
- Probes used 52 requests total (41 research gate + 11 history depth); every `today-price` call also fetches `market-open`, so budget ~2 requests per day for a collector.

## Next task (from the supervisor)
Read the 2026-11-06 addendum (docs/phase2-research.md §7) and decide the next step. Open small item: re-read 2026-11-05 volumes with 2 requests (`totalTradedQuantity`) if the numbers are needed before any collector work.

## Last task (completed 2026-11-06)
Latest-session check with a hard 6-request cap: market status, undated snapshot, dated 2026-11-05 snapshot, 4-symbol OHLC/prev-close, null-close audit, public-page cross-check. Findings written up; **volume is the one gap (NOT VERIFIED)**.

## Known issues and shortcuts
- Default starting cash hard-coded at 50000 in the create-user route.
- /api/login-status reveals whether a username is disabled (rate-limit or remove before public signup).
- Reset-password and delete-user not built (phase 7).
- Fee and rule values in app_config are UNVERIFIED.
- No unit test suite for the app yet.
- Data permission from NEPSE not obtained: app stays invite-only, no public price endpoints.
- `get_today_price` returns `[]` instead of raising; 2026-10-16 returned 0 rows although it appears to have been a trading day. **Confirmed again 2026-11-06: the undated call returns `[]` after close.** Any collector needs a row-count/business-date assertion and a holiday-calendar check.
- Volume must be read from `totalTradedQuantity`; `totalTradeQuantity` is null in dated rows. The 2026-11-05 volumes were never read (probe bug, request cap) and remain NOT VERIFIED.
- `nepse-data-api` is a 5-commit, single-author, reverse-engineered wrapper: treat endpoint changes as expected failures.

## Do not touch
Phase 1 features unless something is broken and the task says so.
