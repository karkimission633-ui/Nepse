"""
History-depth / trading-day / volume probe (read-only, hard request cap).

7 dated get_today_price() calls in the supervisor's order. Each dated call
costs 2 HTTP requests (market-open for the payload id, then today-price),
plus 1 auth on init = 15, under the cap of 16.

No credentials, no database, no retry of empty dates. stdout only.

Run:  cd collector && .venv/Scripts/python.exe history_probe.py
"""
import io
import json
import sys
import time
from collections import Counter

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

MAX_REQUESTS = 16
PAUSE = 1.2
LOG = []
_last = [0.0]

import requests


def _count(label):
    if len(LOG) >= MAX_REQUESTS:
        raise SystemExit(f"HTTP cap of {MAX_REQUESTS} reached -- aborting at {label}")
    wait = PAUSE - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    LOG.append(label)
    _last[0] = time.time()


_real_request = requests.Session.request


def _wrapped(self, method, url, *a, **kw):
    label = f"{method} {url.split('?')[0]}"
    if "businessDate=" in url:
        label += "?" + url.split("?", 1)[1]
    _count(label)
    try:
        resp = _real_request(self, method, url, *a, **kw)
    except Exception as exc:  # record and let the library swallow it
        LOG[-1] += f" -> ERROR {type(exc).__name__}"
        raise
    LOG[-1] += f" -> {resp.status_code}"
    return resp


requests.Session.request = _wrapped

DATES = [
    "2026-11-01",  # Sunday
    "2026-10-30",  # Friday
    "2026-09-28",
    "2026-09-29",
    "2026-09-29",  # again, repeatability
    "2025-11-05",
    "2024-11-04",
]
SYMBOLS = ("NABIL", "NLIC", "SBL")
VOL = "totalTradedQuantity"          # NOT totalTradeQuantity
FIELDS = ("openPrice", "highPrice", "lowPrice", "closePrice",
          VOL, "previousDayClosePrice", "businessDate")


def by_symbol(rows):
    return {r.get("symbol"): r for r in rows if r.get("symbol")}


def describe(tag, rows):
    dates = Counter(r.get("businessDate") for r in rows)
    nulls = sum(1 for r in rows if r.get("closePrice") is None)
    print(f"\n[{tag}] rows={len(rows)}  businessDate={dict(dates)}  "
          f"nullClosePrice={nulls}")
    m = by_symbol(rows)
    for sym in SYMBOLS:
        r = m.get(sym)
        if not r:
            print(f"    {sym}: NOT PRESENT")
            continue
        print(f"    {sym}: O={r.get('openPrice')} H={r.get('highPrice')} "
              f"L={r.get('lowPrice')} C={r.get('closePrice')} "
              f"V={r.get(VOL)} prev={r.get('previousDayClosePrice')}")
    return m


def main():
    from nepse_data_api import Nepse

    print("=" * 74)
    print("HISTORY-DEPTH / TRADING-DAY / VOLUME PROBE  (cap 16)")
    print("=" * 74)

    nepse = Nepse(enable_cache=False)
    print("[init] Nepse() authenticated")

    results = {}
    maps = {}
    for i, d in enumerate(DATES, 1):
        rows = nepse.get_today_price(date=d, use_cache=False)
        results[i] = rows
        maps[i] = describe(f"{i}/{len(DATES)} {d}", rows)

    # ---- 3. repeatability: call 4 vs call 5 (both 2026-09-29) ----------
    a, b = maps[4], maps[5]
    common = set(a) & set(b)
    field_diffs, sym_diffs = [], []
    for sym in sorted(common):
        diffs = [f for f in FIELDS if a[sym].get(f) != b[sym].get(f)]
        if diffs:
            sym_diffs.append(sym)
            for f in diffs:
                field_diffs.append(f"{sym}.{f}: {a[sym].get(f)} != {b[sym].get(f)}")
    print(f"\n[3] repeat 2026-09-29: {len(results[4])} vs {len(results[5])} rows, "
          f"{len(common)} common symbols, "
          f"only-in-first={len(set(a) - set(b))}, only-in-second={len(set(b) - set(a))}")
    print(f"    symbols with any field diff: {len(sym_diffs)}; "
          f"field diffs total: {len(field_diffs)}")
    for line in field_diffs[:10]:
        print(f"      {line}")

    # ---- 5. previous-close chain for fetched adjacent days -------------
    print("\n[5] previousDayClosePrice vs prior fetched close")
    pairs = [(6, 4)]  # 2026-09-29 (call 4) vs 2026-09-28 (call 3) -- adjacent
    pairs = [(4, 3)]
    for later, earlier in pairs:
        for sym in SYMBOLS:
            L = maps[later].get(sym)
            E = maps[earlier].get(sym)
            if not L or not E:
                print(f"    {sym}: missing row")
                continue
            prev = L.get("previousDayClosePrice")
            close = E.get("closePrice")
            print(f"    {sym}: {DATES[later - 1]} prev={prev}  "
                  f"{DATES[earlier - 1]} close={close}  -> "
                  f"{'EQUAL' if prev == close else 'DIFFERENT'}")

    # 2026-11-01's prior fetched day is 2026-10-30, which returned 0 rows.
    print("    2026-11-01 prev is shown above but 2026-10-30 has 0 rows, "
          "so no chain comparison is possible for it.")

    # ---- 4. bonus check ----------------------------------------------
    nab_28 = maps[3].get("NABIL")
    nab_29 = maps[4].get("NABIL")
    if nab_28 and nab_29:
        print("\n[4] NABIL 2026-09-28 close -> 2026-09-29 prev/open/close")
        print(f"    09-28 close = {nab_28.get('closePrice')}")
        print(f"    09-29 prev  = {nab_29.get('previousDayClosePrice')}")
        print(f"    09-29 open  = {nab_29.get('openPrice')}  "
              f"close = {nab_29.get('closePrice')}")
        c28 = nab_28.get("closePrice")
        ratio = (float(nab_29["closePrice"]) / float(c28)) if c28 else None
        print(f"    close ratio 09-29/09-28 = {round(ratio, 4) if ratio else None}")

    # ---- 6. values for the public cross-check -------------------------
    for i, d in [(1, "2026-11-01")]:
        r = maps[i].get("NABIL")
        if r:
            print(f"\n[6] NABIL {d}: close={r.get('closePrice')} "
                  f"volume={r.get(VOL)} prev={r.get('previousDayClosePrice')}")

    print("\n" + "=" * 74)
    print(f"DONE -- {len(LOG)} HTTP requests (cap {MAX_REQUESTS})")
    for i, line in enumerate(LOG, 1):
        print(f"  {i}. {line}")
    print("=" * 74)
    print(json.dumps({d: len(results[i]) for i, d in enumerate(DATES, 1)}))


if __name__ == "__main__":
    main()
