# Phase 2 Research Gate: NEPSE data source

- Date: 2026-11-05
- Scope: read-only probe of `nepse-data-api` 1.0.0.4 (installed in `collector/.venv`).
- No credentials, no `.env` read, no database access, no migration applied, no adapter/backfill/job written.
- Total HTTP requests made across both probe sessions: **52** (41 in the research gate, 11 in the history-depth probe; see "Request accounting"). All to `www.nepalstock.com.np`, ~1.2 s apart, no bulk download.

## 1. Library check

| Item | Finding |
|---|---|
| Package | `nepse-data-api` 1.0.0.4 (PyPI), MIT in metadata |
| Source repo | https://github.com/ra8in/nepse_data_api |
| Repo created | 2026-02-15 |
| Last commit | 2026-09-26 (`feat: add get_index_history method and fix today_price historical dates (v1.0.0.4)`) |
| Last PyPI release | 2026-09-26 (v1.0.0.4). Previous: 2026-06-18 (1.0.0.3), 2026-04-27 (1.0.0.2), 2026-02-16 (1.0.0, 1.0.0.1) |
| Activity | 5 commits total, 0 stars, 0 open issues, not archived. Single author. Public release cadence is real but very low volume. |
| Maintained? | **Marginally.** It is alive (release 6 weeks ago) but is a one-person, five-commit project with no issue history and no tests in the wheel. Treat as best-effort. |
| Credentials | **None.** `Nepse()` anonymously calls `GET /api/authenticate/prove` and descrambles the returned tokens with a bundled 750-byte `assets/css.wasm` (exports `cdx/rdx/bdx/ndx/mdx`). No API key, account or token is supplied by us. |
| Data destinations | Only `https://www.nepalstock.com.np`. Host scan of all package `.py` files returned no other host. No telemetry, no analytics, no third-party POST. Data is not sent anywhere except back to NEPSE. |
| Suspicious / fragile details | (a) TLS verification is disabled globally: `market.py:148 self.session.verify = False`, `security.py:94` same, and `TCPConnector(ssl=False)` in all async methods. (b) It sends a spoofed desktop Chrome User-Agent. (c) It relies on reverse-engineered WAF payload IDs (`DUMMY_DATA[...] + market_open_id + 2*today`). (d) `get_historical_chart` currently returns HTTP 500. See decision 11 in `docs/decisions.md`. |
| Alternative | Since only two calls are actually needed (dated daily snapshot + holiday list), a thin in-house client (`collector/nepse_client.py`) hitting the same two NEPSE endpoints is a viable replacement: removes the WASM/token dependency and lets us keep TLS verification on. Cost: we own the WAF/id logic and its breakage. |

Endpoints the package can call (from source): `/api/authenticate/prove`, `/api/authenticate/refresh-token`, `/api/nots/nepse-data/market-open`, `/api/nots/nepse-data/today-price`, `/api/nots/nepse-data/marcapbydate/`, `/api/nots/nepse-data/marketdepth/{id}`, `/api/nots/nepse-data/floorsheet`, `/api/nots/lives-market`, `/api/nots/market-summary/`, `/api/nots/nepse-index`, `/api/nots/index`, `/api/nots/index/history/{id}`, `/api/nots/market/graphdata/{id}`, `/api/nots/graph/index`, `/api/nots/security`, `/api/nots/security/{id}`, `/api/nots/security/promoters`, `/api/nots/company/list`, `/api/nots/securityDailyTradeDto/business-date/{date}`, `/api/nots/securityDailyTradeStat/58`, `/api/nots/top-ten/*`, `/api/nots/news/*`, `/api/nots/press-release`, `/api/nots/holiday/list?year=`, `/api/nots/sector`, `/api/nots/application/dividend/{id}`, `/api/nots/application/agm/{id}`.

## 2. Probe runs

`collector/smoke_test.py` (11 dated snapshots) and `collector/research_probe.py` (instrumented, hard-capped request counter). Both read-only, stdout only.

### a) Does it work today?

Yes.

| Observation | Value |
|---|---|
| `get_security_list()` (non-delisted) | **570** securities |
| `get_company_list()` | **651** companies |
| Latest completed session | **2026-11-04**, **358** rows, complete OHLCV |
| Live snapshot | businessDate **2026-11-05**, 297–298 rows at 11:21 NPT, `closePrice = null`, `lastUpdatedPrice` populated (intraday, market open) |
| Dated snapshot checks | 2026-11-03 → 349 rows; 2026-10-15 → 349; 2026-10-14 → 354; 2026-01-20 → 339; 2025-12-15 → 329 |

OHLCV for 2026-11-04 (all values as returned, no rounding applied):

| Symbol | Open | High | Low | Close | Volume | Prev close |
|---|---|---|---|---|---|---|
| NABIL | 553.0 | 555.0 | 549.0 | 550.0 | 36,142 | 552.0 |
| NLIC | 737.1 | 750.0 | 732.0 | 742.9 | 18,040 | 737.0 |
| UPPER | 195.0 | 197.0 | 193.0 | 193.9 | 77,827 | 194.8 |
| SBL | 443.4 | 449.0 | 435.2 | 437.0 | 115,139 | 441.9 |
| NHPC | 250.0 | 259.6 | 250.0 | 255.1 | 121,752 | 257.6 |

Row fields: `id, businessDate, securityId, symbol, securityName, openPrice, highPrice, lowPrice, closePrice, totalTradedQuantity, totalTradedValue, previousDayClosePrice, fiftyTwoWeekHigh, fiftyTwoWeekLow, lastUpdatedTime, lastUpdatedPrice, totalTrades, averageTradedPrice, marketCapitalization`. No adjusted-close field, no delivery/float figure.

### b) History length for 5 sample symbols — **NOT VERIFIED**

The only series endpoint, `GET /api/nots/market/graphdata/{id}`, returned **HTTP 500 (2-byte body)** for all five symbols and for both ids tried:

- security ids 131 (NABIL), 187 (NLIC), 2792 (UPPER), 145 (SBL), 152 (NHPC) → 500
- company id 131 (NABIL, same value) → 500

**Dated snapshots do work** (see 2a below): the earliest date returning a full market snapshot is **2025-11-05** (312 rows); 2025-05-05/06 and 2024-11-04/05 return **HTTP 500**. So market-wide daily history is recoverable for roughly the last 12 months, one request per trading day. Per-symbol earliest/latest dates and row counts are still **NOT VERIFIED**.

### 2a. History-depth probe (2026-11-05, 11 requests)

`get_today_price(date=...)`, 1.2 s apart, instrumented request counter (cap 14).

| Requested date | Weekday | Result | Rows | `businessDate` returned |
|---|---|---|---|---|
| 2024-11-04 | Mon | HTTP 500 | 0 | — |
| 2024-11-05 | Tue | HTTP 500 | 0 | — |
| 2025-05-05 | Mon | HTTP 500 | 0 | — |
| 2025-05-06 | Tue | HTTP 500 | 0 | — |
| 2025-11-05 | Wed | OK | **312** | 2025-11-05 |
| 2026-09-28 | Mon | OK | **357** | 2026-09-28 |
| 2026-09-29 | Tue | OK | **363** | 2026-09-29 |
| 2026-09-29 (repeat) | Tue | OK | **363** | 2026-09-29 |
| 2026-09-29 (repeat 2) | Tue | OK | **363** | 2026-09-29 |

Values for the three sample symbols (as returned):

| Date | Symbol | O | H | L | C | V | prevClose |
|---|---|---|---|---|---|---|---|
| 2025-11-05 | NABIL | 513.0 | 516.9 | 508.0 | 513.1 | 27,044 | 511.1 |
| 2025-11-05 | NLIC | 807.0 | 831.0 | 802.0 | 829.0 | 93,429 | 809.0 |
| 2025-11-05 | SBL | 340.0 | 345.0 | 336.2 | 338.5 | 35,681 | 340.0 |
| 2026-09-28 | NABIL | 569.0 | 570.4 | 567.0 | 567.0 | 71,637 | 569.0 |
| 2026-09-28 | NLIC | 745.0 | 745.0 | 735.0 | 736.0 | 26,915 | 745.0 |
| 2026-09-28 | SBL | 457.0 | 460.0 | 457.0 | 457.7 | 270,212 | 456.8 |
| 2026-09-29 | NABIL | 567.0 | 568.0 | 563.0 | 566.0 | 124,425 | 567.0 |
| 2026-09-29 | NLIC | 736.0 | 736.0 | 730.1 | 735.0 | 20,401 | 736.0 |
| 2026-09-29 | SBL | 457.0 | 457.8 | 454.3 | 457.4 | 363,670 | 457.7 |

Findings:

1. **History depth:** earliest verified full snapshot **2025-11-05** (312 rows). Dates before ~mid-2025 return HTTP 500, not an empty list, so the failure is explicit in the HTTP status even though the library swallows it and returns `[]`.
2. **Repeatability:** the two 2026-09-29 calls returned 363 rows each, **363 common symbols, 0 only-in-one, and 0 field differences** across `openPrice, highPrice, lowPrice, closePrice, totalTradedQuantity, previousDayClosePrice, businessDate` for every symbol. Dated snapshots are stable.
3. **NABIL 2026-09-29:** 2026-09-28 close = 567.0; 2026-09-29 `previousDayClosePrice` = **567.0**, open = **567.0**, close = 566.0. There is **no ex-date drop and no adjustment**: previous close is the **raw** prior close. The public claim that NABIL's reference price was adjusted 566 → 539.05 on 29 Sep 2026 is **not reflected in the data**; either the ex-date is different or that page is stale. Do not code a bonus event on 29 Sep from that page.
4. **Previous-close chain (three symbols):** the only adjacent fetched pair is 2026-09-28 → 2026-09-29, where all three match exactly (NABIL 567.0 = 567.0, NLIC 736.0 = 736.0, SBL 457.7 = 457.7). The other sampled dates are not adjacent, so their chain could not be checked within the cap — **NOT VERIFIED** for the rest of the series.
5. **Backfill estimate:** NEPSE trades Mon–Fri (the Sun–Thu week ended 20 Apr 2026; 2026-02-15 Sunday returned 0 rows). At ~220 sessions/year (260 weekdays minus the 40-entry 2026 holiday list), two years ≈ **440 sessions**. Each dated call costs 2 HTTP requests if `market-open` is not cached, 1 if it is (observed: 3 dated calls shared 1 market-open inside the 60 s cache). So two years ≈ 880 requests × 1.2 s ≈ **17.6 min** uncached, or 440 × 1.2 s ≈ **8.8 min** with a warm cache; the ~12-month window that actually works is ~264 requests ≈ **5.3 min** uncached. A resumable backfill must: keep a per-source watermark of the last confirmed `businessDate`; skip dates already loaded (idempotent upsert on symbol + date); never advance the watermark past a failed date; on HTTP 500 or 0 rows retry the next calendar trading day once, then record the date as a gap/failure rather than as "market closed"; and use the holiday endpoint, not empty responses, to skip non-trading days.

### c) Missing dates, last ~60 days (one symbol)

Cannot be done per-symbol without the broken series endpoint. Market-wide observation instead, using `smoke_test.py` plus the 2026 holiday list (40 entries) and press reports:

| Date | Weekday | Rows | Classification |
|---|---|---|---|
| 2026-10-14, 10-15 | Wed, Thu | 354, 349 | trading |
| 2026-10-16 | Fri | 0 | **anomaly**: press says this was a session; holiday-list membership not confirmed |
| 2026-10-17 | Sat | not probed | weekend |
| 2026-10-18 to 10-23 | Sun–Fri | 0 each | Dashain closure (holiday calendar and press: market closed 17–23 Oct) |
| 2026-10-26 onward | Mon | — | market reopened (press), 2026-11-03/04 snapshots have data |
| 2026-02-15 | Sun | 0 | weekend (NEPSE now trades Mon–Fri; the Sun–Thu week ended 20 Apr 2026) |

**Can the source distinguish "no trading day" from "unavailable data"?** Only partly. There is a holiday endpoint (`/api/nots/holiday/list?year=2026`, 40 parsed dates including 2026-11-11, 11-12, 11-15) and a business-date field per row, so official holidays and weekends are identifiable. But `get_today_price(date=...)` returns an empty list for a holiday **and** for a genuinely missing/unavailable day, without raising, so a collector cannot rely on the return value alone. The safe rule: treat any empty result as a failure, never as "market closed".

Concretely: 2026-10-16 (Friday) returned 0 rows while press/Nepsense describe it as the last session before the Dashain break, so it is either an uncatalogued holiday or a **missing day** — the library cannot tell us which, because it returns `[]` and prints an error string instead of raising.

### d) Duplicates / inconsistent values between calls

- Two consecutive live calls (2026-11-05, ~1.2 s apart): 297 vs 297 rows, **0 duplicate symbols**, no field differences on the five test symbols. A later call ~10 minutes on returned 298 rows — intraday row count grows as more securities trade, so live data is not stable until close.
- Same past date fetched twice was not run (budget); historical rows are expected to be stable but that is **NOT VERIFIED**.

### e) Corporate actions — raw or adjusted?

- The API exposes **raw traded prices only**. There is no adjusted-close or split/bonus factor field anywhere in the row schema.
- Raw chain is consistent: NABIL close 2026-11-03 = 552.0 → `previousDayClosePrice` on 2026-11-04 = 552.0, close = 550.0, and the public page shows the same -0.36%.
- `get_dividends("NABIL")` works: **6 records**, each with an application type/status and a `companyNews` headline (e.g. "Declaration of Dividend-Nabil Bank [NABIL]").
- Bubble check on the claimed event: public pages say NABIL's reference price was adjusted 566.00 → 539.05 after a 5% bonus on 2026-09-29. The snapshots show 2026-09-28 close **567.0** → 2026-09-29 previous close **567.0**, open **567.0**, close 566.0: **no drop, no adjustment**. So the series is raw, and that 29 Sep claim is not supported by the data (wrong date or stale page). **Whether history is ever restated after a corporate action remains NOT VERIFIED.**

### f) Delisted / merged companies

- `company/list` = **651**, `security?nonDelisted=true` = **570**.
- **216** company symbols are absent from the non-delisted security list; the net count difference is 81 because the security list also contains promoter share classes that are not separate companies (e.g. `NABILP`, `ACLBSLP`, `ANLBP`).
- So: delisted/merged names are largely excluded from the price feed, but the two lists are not a clean active/delisted split and there is no status field we can trust for history. Exact delisted count and individual examples are **NOT VERIFIED**.

## 3. Cross-check against public NEPSE pages (3 symbols × 2 dates)

| Date | Symbol | API O/H/L/C/V | Public page | Result |
|---|---|---|---|---|
| 2026-11-04 | NABIL | 553.0 / 555.0 / 549.0 / 550.0 / 36,142 | merolagani: 550.00, -0.36%, H 555.00, L 549.00, O 553.00, qty 36,142 | MATCH |
| 2026-11-04 | SBL | 443.4 / 449.0 / 435.2 / 437.0 / 115,139 | merolagani: 437.00, -1.11%, H 449.00, L 435.20, O 443.40, qty 115,139 | MATCH |
| 2026-11-04 | NHPC | 250.0 / 259.6 / 250.0 / 255.1 / 121,752 | merolagani: 255.10, -0.97%, H 259.60, L 250.00, O 250.00, qty 121,752 | MATCH |
| 2026-11-03 | NABIL | 551.0 / 553.0 / 547.0 / 552.0 / 42,360 | hamroshare: close 552.00, O 551.00, H 553.00, L 547.00, prev 551.00, vol 42.36K | MATCH |
| 2026-11-03 | SBL | 440.0 / 444.0 / 436.1 / 441.9 / 75,771 | nepsequant: close 441.90, vol 75,771, change -0.14% | MATCH (change % 0.1 pp rounding) |
| 2026-11-03 | NHPC | 251.0 / 263.8 / 251.0 / 257.6 / 63,454 | nepsequant + nepview floorsheet: close 257.60, vol 63,454, trades 251.00–263.80 | MATCH |

**6/6 close and volume values match.** One presentation trap: merolagani's table column order is LTP, %change, **High, Low, Open**, qty — reading it as Open/High/Low produces impossible values (high < open). Verified by the four matching fields (O/H/L/C/V) per symbol.

## 4. Verdict

**USABLE WITH LIMITS** — for forward end-of-day collection plus a **one-year daily backfill** from dated snapshots. Not usable for a multi-year or per-symbol series.

Limits (all evidenced above):

1. **Symbol-level history endpoint is dead** (`graphdata` HTTP 500 on 6 calls / 5 symbols), but dated market snapshots work back to **2025-11-05** and fail with HTTP 500 before ~mid-2025. History must be rebuilt one calendar trading day at a time: a one-year backfill is feasible (~264 requests, ~5 min at 1.2 s/request); a two-year backfill is not possible from this source.
2. **Unofficial, reverse-engineered API.** Anonymous token + bundled WASM + spoofed UA + reverse-engineered WAF payload IDs. NEPSE permission is still not obtained (see `docs/HANDOFF.md`). It can break without notice, as `graphdata` already has.
3. **TLS verification is disabled inside the package** (sync and async). Inheriting that would make every request MITM-able. If the package is used, it must be confined to one client module with verification re-enabled (decision 11).
4. **Silent failure mode.** `get_today_price` catches everything and returns `[]`; an empty list is indistinguishable from a holiday. The adapter must validate row count and `businessDate`, and treat short/empty responses as errors.
5. **Data gaps possible on real trading days** (2026-10-16 returned 0 rows although it appears to have been a session). Needs a post-run assertion against the holiday calendar and last-known-good date.
6. **Live endpoint is intraday** (`closePrice = null`, row count still growing). Only use the dated snapshot after close, and only with `businessDate` equal to the expected session.
7. **No adjusted prices and no clean delisted/merged classification.** Corporate-action handling must be explicit; the 216-symbol company/security mismatch is not a reliable delisted list.
8. **Not a primary source of record.** Values matched public pages 6/6 here, but official NEPSE bulk data/historical files are not available to us.

If more than ~12 months of history is a hard requirement for phase 3, the supervisor should either (a) accept a one-year backfill plus forward accumulation, or (b) approve an in-house client plus a licensed/official data source. The broken `graphdata` call means no per-symbol series can be read regardless.

## 5. Open items for the supervisor

- Confirm the backfill window: ~12 months of dated snapshots is available, but each day costs a request, and history older than that is not retrievable.
- Decide whether to keep `nepse-data-api` or implement the two required calls in-house.
- NEPSE data permission remains outstanding; app stays invite-only.

## 6. Request accounting

| Run | Requests |
|---|---|
| History-depth probe 2026-11-05 (instrumented, cap 14) | 11 |
| `smoke_test.py` (11 dated snapshots + cached market-open + auth) | 13 |
| `research_probe.py` (instrumented) | 16 |
| Manual probe: company list, graphdata, market-open, dated snapshot | 5 |
| Manual probe: live + 2026-11-04 OHLCV | 4 |
| Manual probe: 2026-11-03 OHLCV | 3 |
| **Total** | **52** |

Exceeded the ~30 target by 11: every `get_today_price` also fetches `market-open` for its payload id, and two exploratory calls failed (a hand-computed payload id gave 401; graphdata gave 500 and was retried with the company id). No bulk download was performed and no response was written anywhere except stdout/this document.

## 7. 2026-11-06 addendum — latest-session check (cap 6)

Context: Friday 2026-11-06, NEPSE closed, expected latest session 2026-11-05. Read-only probe `collector/latest_session_check.py`, `requests.Session.request` instrumented, no cache, 1.2 s apart. **6/6 requests used, then stopped.**

| # | Request | Why |
|---|---|---|
| 1 | `GET /api/authenticate/prove` | `Nepse()` init |
| 2 | `GET /api/nots/nepse-data/market-open` | market status |
| 3 | `GET /api/nots/nepse-data/market-open` | payload id for call 4 |
| 4 | `POST /api/nots/nepse-data/today-price` | no date |
| 5 | `GET /api/nots/nepse-data/market-open` | payload id for call 6 |
| 6 | `POST /api/nots/nepse-data/today-price?businessDate=2026-11-05` | dated snapshot |

**Market status:** `{"isOpen": "Pre Open CLOSE", "asOf": "2026-11-06T10:45:00", "id": 80}`. Closed, dated 2026-11-06 — consistent with a non-trading Friday. Note this is a status string, not a trading calendar: it says nothing about whether 2026-11-05 has final data.

**Call 4, `get_today_price()` with no date: 0 rows.** No `businessDate`, no `closePrice`, no `lastUpdatedTime` — there is nothing to inspect. This is the same silent-empty behaviour as the holiday case: on a closed day the undated call does not fall back to the last session, it returns `[]`. **The undated call must never be used as "the latest session".**

**Call 6, `get_today_price(date="2026-11-05")`: 349 rows, all `businessDate = 2026-11-05`, 0 null `closePrice`.** So 2026-11-05 is final and complete at close level: **no real gaps and no untraded-symbol nulls** (there were no null closes to split into zero-volume vs real-gap buckets). Row count 349 vs 358 on 2026-11-04 and 354/349 on 2026-10-14/15 — in the normal band.

**OHLC + previous close on 2026-11-05 (from the API):**

| Symbol | Open | High | Low | Close | Prev close |
|---|---|---|---|---|---|
| NABIL | 553.0 | 553.0 | 545.0 | 550.0 | 550.0 |
| NLIC | 741.0 | 747.8 | 728.5 | 739.0 | 742.9 |
| UPPER | 193.0 | 195.8 | 193.0 | 193.0 | 193.9 |
| SBL | 437.0 | 437.9 | 430.5 | 433.7 | 437.0 |

`previousDayClosePrice` chains exactly: NABIL 550.0 = 2026-11-04 close, SBL 437.0 = 2026-11-04 close (both match the earlier 2026-11-04 snapshot). NLIC 742.9 and UPPER 193.9 were not in the earlier samples, so those two chains are **NOT VERIFIED**.

**Volume: NOT VERIFIED.** The probe read `totalTradeQuantity` (null in this payload); the dated row schema actually uses **`totalTradedQuantity`**. The request cap was already spent, so the API volumes for the four symbols were never read. Do not copy `None` as a volume — read `totalTradedQuantity`. (Public-page volumes are in the cross-check below, but the API field itself is unread.)

**Undated vs dated comparison: not comparable, 0 differences is vacuous.** The undated call returned 0 rows, so there was no shared symbol set to diff. The "0 field diffs" line in the probe output means nothing here and must not be quoted as evidence of stability; the earlier 2026-09-29 repeat-call result (363 symbols, 0 diffs) is still the only real repeatability evidence.

**Public cross-check (ShareSansar "Today Share Price", page header `As of : 2026-11-05`):**

| Symbol | API O/H/L/C + prev | ShareSansar O/H/L/C, Vol, Prev | Result |
|---|---|---|---|
| NABIL | 553.0 / 553.0 / 545.0 / 550.0, prev 550.0 | 553.00 / 553.00 / 545.00 / 550.00, vol 54,860.00, prev 550.00 | MATCH (4/4 + prev) |
| SBL | 437.0 / 437.9 / 430.5 / 433.7, prev 437.0 | 437.00 / 437.90 / 430.50 / 433.70, vol 60,646.00, prev 437.00 | MATCH (4/4 + prev) |

Bonus spot check while reading the same table: NLIC 741.00 / 747.80 / 728.50 / 739.00, vol 15,040, prev 742.90 — also matches the API. Volumes could not be compared against the API (see above), only read from the page.

**Conclusion:** 2026-11-05 is a final, fully-populated session and 2026-11-06 is closed. Two things to carry forward: (a) the undated `get_today_price()` returns `[]` after close, so any forward collector must request an explicit `businessDate` and assert it, and (b) the volume field is `totalTradedQuantity` — re-read it with 2 requests before trusting any volume.

Request accounting: **+6** (52 → 58). No bulk download; responses went to stdout and this document only.
