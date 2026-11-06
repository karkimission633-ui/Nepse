"""
Phase 2 research gate -- read-only probe of nepse-data-api.
Read-only. No credentials. No database. No bulk download.
~30 HTTP requests total, ~1.2s apart, every request logged.

Run:  cd collector && .venv/Scripts/python.exe research_probe.py
"""
import io
import json
import sys
import time
from datetime import date, datetime, timedelta

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

MAX_REQUESTS = 16
REQUEST_LOG = []


def _count(label):
    REQUEST_LOG.append(label)
    if len(REQUEST_LOG) > MAX_REQUESTS:
        raise SystemExit(f"Request budget of {MAX_REQUESTS} exceeded -- aborting.")


def instrument(session):
    """Count every real HTTP request made through the library session."""
    real = session.request

    def wrapped(method, url, *a, **kw):
        _count(f"{method} {url.split('?')[0]}")
        return real(method, url, *a, **kw)

    session.request = wrapped


def _date_of(ts_ms):
    """NEPSE chart timestamps are ms epoch at Nepal local midnight (UTC+5:45)."""
    if ts_ms is None:
        return None
    return datetime.utcfromtimestamp(ts_ms / 1000 + 5 * 3600 + 45 * 60).date()


def main():
    from nepse_data_api import Nepse

    print("=" * 70)
    print("NEPSE DATA-API PHASE 2 RESEARCH PROBE")
    print("=" * 70)
    _count("GET /api/authenticate/prove")
    nepse = Nepse(enable_cache=True)  # cache only to avoid duplicate auth/status calls
    instrument(nepse.session)
    print("[OK] Nepse() initialised; token descrambled via bundled css.wasm")

    # Keep the cache short so the duplicate check is a real second call.
    nepse.cache.default_ttl = 5

    # -- symbols ---------------------------------------------------------
    secs = nepse.get_security_list(use_cache=False)
    print(f"\n[A] get_security_list(): {len(secs)} securities")
    print("    sample:", [s.get('symbol') for s in secs[:5]])
    symbols = {s.get('symbol'): s.get('id') for s in secs if s.get('symbol') and s.get('id')}

    time.sleep(1.2)
    companies = nepse.get_company_list(use_cache=False)
    print(f"[F] get_company_list(): {len(companies)} companies")
    comp_symbols = {c.get('symbol') for c in companies if c.get('symbol')}
    print(f"[F] symbols in company_list but not in non-delisted security_list: "
          f"{len(comp_symbols - set(symbols))}")

    # -- latest trading day OHLCV ---------------------------------------
    time.sleep(1.2)
    live = nepse.get_today_price(use_cache=False)
    print(f"\n[A] get_today_price() latest: {len(live)} rows")
    by_symbol = {r.get('symbol'): r for r in live}
    for sym in ("NABIL", "NLIC", "UPPER", "SBL", "NHPC"):
        r = by_symbol.get(sym)
        if not r:
            print(f"    {sym}: not present")
            continue
        print(f"    {sym}: O={r.get('openPrice')} H={r.get('highPrice')} "
              f"L={r.get('lowPrice')} C={r.get('closePrice')} "
              f"V={r.get('totalTradeQuantity')} prev={r.get('previousClose')}")
    if live:
        print("    row keys:", list(live[0].keys()))

    # -- one recent dated call (smoke_test showed 10-16..10-23 empty) ----
    time.sleep(1.2)
    recent = nepse.get_today_price(date="2026-11-04", use_cache=False)
    print(f"\n[A] get_today_price(date=2026-11-04): {len(recent)} rows")

    # -- history for 5 symbols (chart endpoint) -------------------------
    print("\n[B/C/E] chart history per symbol (full series returned by NEPSE)")
    history = {}
    for sym in ("NABIL", "NLIC", "UPPER", "SBL", "NHPC"):
        sid = symbols.get(sym)
        if not sid:
            print(f"    {sym}: no security id")
            continue
        time.sleep(1.2)
        data = nepse.get_historical_chart(sid, use_cache=False)
        rows = []
        for d in data or []:
            dt = _date_of(d.get('t') or d.get('date'))
            if dt:
                rows.append((dt, d))
        rows.sort(key=lambda x: x[0])
        history[sym] = rows
        if rows:
            print(f"    {sym}: {len(rows)} rows, {rows[0][0]} .. {rows[-1][0]}")
            print(f"        first={rows[0][1]}")
        else:
            print(f"    {sym}: 0 rows")

    # -- holidays -------------------------------------------------------
    time.sleep(1.2)
    holidays = nepse.get_holiday_list(2026, use_cache=False)
    hdates = set()
    for h in holidays or []:
        raw = h.get('holidayDate') or h.get('date') or ''
        try:
            hdates.add(datetime.strptime(str(raw)[:10], "%Y-%m-%d").date())
        except ValueError:
            pass
    print(f"\n[C] holiday list 2026: {len(holidays or [])} entries, "
          f"{len(hdates)} parsed dates")
    print("    sample:", list(hdates)[:5])

    # -- missing dates for NABIL over last ~60 days ---------------------
    if history.get('NABIL'):
        rows = history['NABIL']
        end = rows[-1][0]
        start = end - timedelta(days=60)
        have = {d for d, _ in rows if start <= d <= end}
        print(f"\n[C] NABIL {start} .. {end}: {len(have)} dates with data")
        cursor = start
        weekdays_absent, holiday_absent = [], []
        while cursor <= end:
            if cursor not in have:
                if cursor.weekday() in (4, 5):  # Fri, Sat
                    pass
                elif cursor in hdates:
                    holiday_absent.append(cursor)
                else:
                    weekdays_absent.append(cursor)
            cursor += timedelta(days=1)
        print(f"    absent holiday dates (in holiday list): {holiday_absent}")
        print(f"    absent non-holiday weekdays: {weekdays_absent}")

        # -- raw vs adjusted: biggest single-day drop in the series -----
        print("\n[E] largest one-day close moves (raw vs adjusted check)")
        drops = []
        for i in range(1, len(rows)):
            prev = float(rows[i - 1][1].get('c') or 0)
            cur = float(rows[i][1].get('c') or 0)
            if prev:
                drops.append((round((cur - prev) / prev * 100, 2), rows[i - 1][0],
                              rows[i][0], prev, cur))
        drops.sort()
        for d in drops[:3]:
            print(f"    {d[1]} -> {d[2]}: {d[3]} -> {d[4]} ({d[0]}%)")

    # -- duplicates / consistency on the live dataset -------------------
    time.sleep(1.2)
    live2 = nepse.get_today_price(use_cache=False)
    if live and live2:
        m1 = {r.get('symbol'): r for r in live}
        m2 = {r.get('symbol'): r for r in live2}
        dups = len(live) - len(m1), len(live2) - len(m2)
        diffs = []
        for sym in ("NABIL", "NLIC", "UPPER", "SBL", "NHPC"):
            a, b = m1.get(sym), m2.get(sym)
            if not a or not b:
                continue
            for f in ("openPrice", "highPrice", "lowPrice", "closePrice",
                      "totalTradeQuantity", "previousClose"):
                if a.get(f) != b.get(f):
                    diffs.append(f"{sym}.{f}: {a.get(f)} vs {b.get(f)}")
        print(f"\n[D] live rows {len(live)} vs {len(live2)}; duplicate symbols "
              f"{dups[0]} / {dups[1]}; field diffs: {diffs or 'none'}")

    # -- dividends (corporate actions metadata) -------------------------
    time.sleep(1.2)
    divs = nepse.get_dividends("NABIL")
    print(f"\n[E] get_dividends('NABIL'): {len(divs) if isinstance(divs, list) else 1} records")
    if isinstance(divs, list):
        for d in divs[:3]:
            print("    ", json.dumps(d, default=str)[:220])

    print("\n" + "=" * 70)
    print(f"PROBE COMPLETE -- {len(REQUEST_LOG)} HTTP requests")
    print("=" * 70)


if __name__ == "__main__":
    main()
