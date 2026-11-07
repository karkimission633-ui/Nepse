# Handoff State (update this at the end of every session)
Last updated by: Buffy (Freebuff) on 2026-11-07 (collector fetch-stage session)
Last commit: (uncommitted working tree; commit before the next session)

## Where we are
- Phase 1 (schema, auth, admin shell): DONE, manually tested, RLS isolation script 22/22 pass, pushed to the private GitHub repo.
- Phase 2 (data collector): **research gate DONE (2026-11-05)**, plus history-depth probes the same day and on 2026-11-06. Findings and verdict in `docs/phase2-research.md`: `nepse-data-api` 1.0.0.4 is **USABLE WITH LIMITS** — forward end-of-day collection; **reachable depth is unknown** (source unstable), so no one-year backfill is committed to. No adapter, backfill, daily job or workflow exists yet — do not start them without the supervisor's go-ahead.
- Migration `003` is local and still NOT applied. Rewritten 2026-11-06 (allowed: never applied): adds `prev_close, turnover, trades, adjustment_note, source, fetched_at` to `daily_prices`, and `collector_runs` with `trade_date, status ('ok','empty','error','suspect'), http_status, row_count, rows_rejected, source, fetched_at, error`, RLS + admin read-only policy + `trade_date` index. Do not apply it without the supervisor's go-ahead.
- `collector/calendar.py` (`is_expected_session`, Mon–Fri) and `collector/validate.py` (`validate_day`) exist with offline pytest tests in `collector/tests/` (34 passing, all offline).
- **Fetch stage exists (decision 12):** `collector/nepse_client.py` is the only module importing `nepse_data_api`; `fetch_day(date)` returns `(rows, http_status, library_version)`, instruments the library's session to capture the real status, throttles to ~1 request/second, sends a clear User-Agent, refuses redirects, and makes one retry on HTTP 5xx/timeout. `collector/fetch.py` (`python -m collector.fetch --date YYYY-MM-DD [--dry-run] [--previous-count N]`) validates and writes `data/raw/YYYY-MM-DD.json` with `meta` + `rows`; exit codes 0 ok / 2 empty / 3 suspect / 1 error. It has no Supabase variables and never reads `.env`. `data/` is git-ignored. Dependencies pinned in `collector/requirements.txt` (`nepse-data-api==1.0.0.4`, `pytest==9.2.0`).
- **Live fetch smoke test 2026-11-07 (6 HTTP requests total, both runs `--dry-run`):** `2026-11-06` (Friday) → HTTP 200, **336 rows**, status `ok`, 0 rejected; `2026-11-01` (Sunday) → HTTP 200, 0 rows, status `empty`. 3 requests per run (authenticate + market-open + today-price); a run that hits a 5xx/timeout costs 4 because of the retry. Nothing was written to disk or to a database.
- `collector/smoke_test.py` was actually run (11 dated snapshots). `collector/research_probe.py` was rewritten as a request-capped read-only probe; both print to stdout only.
- **Latest-session check 2026-11-06 (6/6 requests, cap 6)**: market closed (`isOpen: "Pre Open CLOSE"`, `asOf 2026-11-06T10:45`), 2026-11-05 is a final session with 349 rows, 0 null closes, and NABIL/SBL matched ShareSansar exactly. Addendum in `docs/phase2-research.md` §7 and probe in `collector/latest_session_check.py`. Volume was NOT read (wrong field name, cap spent). Nothing was applied, backfilled or written to a database.

## Key research facts (details in docs/phase2-research.md)
- Works today: 570 non-delisted securities / 651 companies; latest completed session **2026-11-05** with 349 complete OHLCV rows. 4 Nov and 3 Nov values matched public pages 6/6; 5 Nov NABIL/SBL/NLIC matched ShareSansar 3/3.
- **Trading-day rule: Mon–Fri, weekend is Sat + Sun.** Observed 2026-11-06: Sunday 2026-11-01 → **0 rows**, Friday 2026-10-30 → **348 rows**. The earlier "Sun–Thu" premise (and the 2026-11-06 addendum's "non-trading Friday") is **wrong and corrected in phase2-research.md §8**. Individual Fridays can still be closed (2026-10-16 = 0 rows, 2026-11-06 no undated data), so a weekday is never proof of a session.
- Library sends data only to `www.nepalstock.com.np`, needs no credentials, and silently disables TLS verification (decision 11 scopes any workaround to a single client module).
- **Symbol-level history endpoint is dead**: `/api/nots/market/graphdata/{id}` returns HTTP 500 for every symbol tried.
- **Reachable depth is unknown and the source is unstable.** 2026-09-28 → 357 rows, 2026-09-29 → 363, 2026-10-30 → 348 were the only deep dates that answered; **2025-11-05 returned 312 rows on 11-05 then HTTP 500 on 11-06**, and 2024-11-04 also 500. A rolling ~365-day retention window fits both observations (hypothesis, NOT VERIFIED). Do not plan a one-year backfill until the boundary is re-probed.
- Dated snapshots return `[]` on both holidays and failures (no exception). Treat an empty/short result as an error and compare `businessDate`.
- Live endpoint is intraday (`closePrice = null`, row count still growing); only use dated data after close.
- Prices are raw, no adjusted close; delisted/merged names are only partly identified (651 companies vs 570 non-delisted securities, 216 symbols differ).
- **2026-11-05 is final: 349 rows, every `businessDate` = 2026-11-05, 0 null `closePrice`.** The 2026-11-06 check ran at **10:45 Nepal time, before the open** (`Pre Open CLOSE`), where the undated `get_today_price()` returned 0 rows — so that check does **not** show undated calls failing after close. **Dated calls with an explicit `businessDate` remain the design rule**; always pass it and assert the returned date.
- Dated calls distinguish failure only by HTTP status: 2025-11-05 and 2024-11-04 came back **HTTP 500** while 2026-11-01 came back **HTTP 200 with `content: []`**. The library turns both into `[]`, so the fetch stage must record the status itself.
- The dated row schema field is **`totalTradedQuantity`** (not `totalTradeQuantity`; the latter is null). Volume is now read from the API: NABIL 2026-10-30 V=111,104, 2026-09-28 V=71,637, 2026-09-29 V=124,425; non-null on every non-empty date.
- **Repeat calls are exact:** two 2026-09-29 calls → 363 vs 363 rows, 0 symbol diffs, 0 field diffs across OHLC + `totalTradedQuantity` + prev + businessDate.
- **NABIL previous close is raw, not bonus-adjusted — proven only for the 2026-09-28 → 2026-09-29 pair:** 09-28 close 567.0 = 09-29 prev 567.0 = open 567.0. The **ex-date is unverified** and the public "566 → 539.05" bonus claim is not visible in this pair; do not code a bonus event without a verified ex-date. Repeat calls on 2026-09-29 were identical across all 363 symbols (0 field diffs).
- Backfill math: ~252 weekdays − ~40 holidays ≈ 212 sessions/year. Two years ≈ 424 sessions = **848 requests ≈ 17 min** uncached (each dated call = `market-open` + `today-price` 2 requests at 1.2 s); ~433 requests ≈ 8.7 min with the 60 s `market-open` cache. **The window for it does not exist today** (2024-11-04 → HTTP 500). A resumable backfill needs a per-source `businessDate` watermark, idempotent upsert, one retry on a later run after a failure, a gap record (`date, http_status, row_count, fetched_at`), and must never record 0 rows as "market closed".
- Decisions 11 and 12 govern the collector: TLS workaround confined to one client module; `nepse-data-api==1.0.0.4` pinned; fetch stage has no secrets and writes JSON, load stage holds the service key and only reads that JSON.
- Probes used **73 requests total** (41 research gate + 11 history depth + 6 latest-session + 15 history/volume); every `today-price` call also fetches `market-open`, so budget ~2 requests per day for a collector.

## Next task (from the supervisor)
1. **Load stage** (holds secrets): parse `data/raw/YYYY-MM-DD.json`, write `daily_prices` and `collector_runs` in Supabase (needs migration 003 applied first — supervisor's call).
2. **Backfill walker** that discovers the reachable window by walking backward day by day and stopping after several consecutive hard errors (never records 0 rows as "market closed").
3. **GitHub Actions workflow** running the fetch and load stages with cron `45 9 * * 1-5`.

## Last task (completed 2026-11-07)
Part 2 of the collector: `collector/nepse_client.py`, `collector/fetch.py`, `collector/requirements.txt`, `data/` in `.gitignore`, and 12 new offline pytest tests (34 total). Live smoke test used exactly **6 requests** (`2026-11-06` → 200/336 rows/ok, `2026-11-01` → 200/0 rows/empty), both `--dry-run`; no database, no `.env` read. Previous task (2026-11-06): migration 003 rewrite, `calendar.py`, `validate.py`, 22 tests.

## Known issues and shortcuts
- Default starting cash hard-coded at 50000 in the create-user route.
- /api/login-status reveals whether a username is disabled (rate-limit or remove before public signup).
- Reset-password and delete-user not built (phase 7).
- Fee and rule values in app_config are UNVERIFIED.
- No unit test suite for the app yet.
- Data permission from NEPSE not obtained: app stays invite-only, no public price endpoints.
- `get_today_price` returns `[]` instead of raising, and swallows the HTTP status: **500** (2025-11-05, 2024-11-04) and **200-empty** (2026-11-01) both arrive as `[]`. 2026-10-16 returned 0 rows although it appears to have been a trading Friday. The 2026-11-06 undated call returned `[]` **at 10:45, before the open**, so it does not demonstrate post-close behaviour — use dated calls. Any collector needs its own HTTP-status capture plus row-count/businessDate assertions and a holiday-calendar check (now `collector/validate.py`, `collector/calendar.py`).
- Volume must be read from `totalTradedQuantity`; `totalTradeQuantity` is null in dated rows. Volumes are now verified from the API for 3 symbols on the 5 non-empty probe dates; other dates are unread.
- Trading-day rule is **Mon–Fri** (Sat + Sun weekend), corrected 2026-11-06 from an incorrect Sun–Thu assumption. Some weekdays are still closed (2026-10-16, 2026-11-06).
- `nepse-data-api` is a 5-commit, single-author, reverse-engineered wrapper: treat endpoint changes as expected failures.
- A fetch run costs 3 HTTP requests (authenticate, market-open, today-price) and 4 if the retry fires; the retry only exists for 5xx/timeout, so a failing run is not free.
- 2026-11-06 was a real session but returned **336 rows**, fewer than 2026-11-05's 349; row counts drift between sessions, so the 85% drop check (not an equal-count check) is the right guard.
- TLS verification is off for the collector client by decision 11 (host `www.nepalstock.com.np`, no redirects allowed); redirects are now refused, so any future 3xx shows up as an error rather than a silent follow.

## Do not touch
Phase 1 features unless something is broken and the task says so.
