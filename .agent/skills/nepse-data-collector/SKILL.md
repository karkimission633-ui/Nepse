---
name: nepse-data-collector
description: Build and maintain the Python collector that fetches NEPSE end-of-day prices into Supabase. Use whenever the task involves getting NEPSE data, backfilling history, scheduling daily updates, switching data sources, validating prices, or debugging missing or wrong price data.
---

# NEPSE Data Collector

## Goal
Own a clean `daily_prices` table so the app never talks to NEPSE directly. One request-set per day, after market close.

## Source strategy (phased)
- **Phase 1 (now):** unofficial open-source NEPSE client library. Pick ONE that is actively maintained (check last commit date and open issues). Candidates: `NepseClient` (Python, `nepse_client`), and JS ports like `nepse-api-unofficial`. Prefer Python.
- **Phase 2 (before any public launch):** official NEPSE data API under its data-use directory (paid, fee depends on category). The human will contact NEPSE. Your code must make switching painless.
- Aggregator-site scraping (e.g. ShareSansar) is NOT allowed as a primary source. Use it only as a manual cross-check.

## Required architecture: adapter pattern
```python
class PriceSource(Protocol):
    def list_symbols(self) -> list[Instrument]: ...
    def fetch_eod(self, trade_date: date) -> list[DailyPrice]: ...
    def fetch_history(self, symbol: str, start: date, end: date) -> list[DailyPrice]: ...
```
Implement `UnofficialNepseSource` now. Leave `OfficialNepseApiSource` as a stub with a docstring. Everything else depends only on the protocol.

## DailyPrice fields
symbol, trade_date, open, high, low, close, prev_close, volume, turnover, trades. Map and validate; reject rows where `high < max(open, close, low)` or any price <= 0, log them, never silently fix.

## Behaviour rules
- **Polite:** clear User-Agent, max ~1 request/second, exponential backoff on errors, stop after repeated failures. Never run parallel bursts.
- **Idempotent:** upsert on `(symbol, trade_date)`. Re-running a day must be safe.
- **Resumable backfill:** `python -m collector.backfill --years 2` stores progress so a crash does not restart from zero.
- **Holidays/closed days:** if the source returns no trading data for a date, skip and log "market closed". Do not insert empty rows.
- **SSL:** NEPSE's API server has had certificate problems. If verification must be relaxed, scope it to that one HTTP client only, never globally, and document it in `/docs/decisions.md`.
- **Corporate actions:** bonus and right shares change prices. Add an `adjustment_note` column when detected or suspected; do not silently adjust history. Flag for human review.

## Schedule
GitHub Actions cron. Market closes 15:00 Nepal time (UTC+5:45) = 09:15 UTC. Run at 09:45 UTC, Sunday to Thursday (cron `45 9 * * 0-4`). Add manual `workflow_dispatch`. Secrets: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`.

## After each daily run
1. Log counts: symbols fetched, rows inserted, rows rejected.
2. Call the engine hook `process_orders(trade_date)` (see nepse-trading-engine) via Supabase RPC.
3. Write a row to `collector_runs` (date, status, counts, error).
4. Fail the workflow loudly if fewer than ~90% of the previous day's symbol count came back.

## Verification checklist (before marking done)
- [ ] 5 random symbols x 3 random dates: open/high/low/close/volume match nepalstock.com
- [ ] Backfill covers at least 1 year with no weekend rows
- [ ] Running the same day twice creates no duplicates
- [ ] Killing the backfill midway and restarting resumes correctly
