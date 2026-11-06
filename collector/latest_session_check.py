"""
Latest-session check for 2026-11-05 (read-only, hard request cap).
No credentials, no database. Prints findings to stdout only.

Run:  cd collector && .venv/Scripts/python.exe latest_session_check.py
"""
import io
import json
import sys
import time
from collections import Counter

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

MAX_REQUESTS = 6          # 1 auth + 1 explicit status + 2 per today-price call
PAUSE = 1.2
REQUESTS = []
_last = [0.0]

import requests


def _count(method, url):
    if len(REQUESTS) >= MAX_REQUESTS:
        raise SystemExit(f"HTTP cap of {MAX_REQUESTS} reached -- aborting before {url}")
    wait = PAUSE - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    REQUESTS.append(f"{method} {url.split('?')[0]}")
    _last[0] = time.time()


_real_request = requests.Session.request


def _wrapped(self, method, url, *a, **kw):
    _count(method, url)
    return _real_request(self, method, url, *a, **kw)


requests.Session.request = _wrapped


def rows_by_symbol(rows):
    return {r.get("symbol"): r for r in rows if r.get("symbol")}


def main():
    from nepse_data_api import Nepse

    print("=" * 72)
    print("LATEST SESSION CHECK -- 2026-11-06 (market closed, expect 2026-11-05)")
    print("=" * 72)

    nepse = Nepse(enable_cache=False)   # no cache: every call is a real request
    print("[1/1] Nepse() initialised (auth counted in request budget)")

    status = nepse.get_market_status(use_cache=False)
    print(f"\n[1] market-open: {json.dumps(status, default=str)}")
    print(f"    isOpen={status.get('isOpen')}  date={status.get('asOf')}  id={status.get('id')}")

    live = nepse.get_today_price(use_cache=False)
    lmap = rows_by_symbol(live)
    dates = Counter(r.get("businessDate") for r in live)
    null_close = [r for r in live if r.get("closePrice") is None]
    null_close_vol = [r for r in null_close if not r.get("totalTradeQuantity")]
    print(f"\n[2] get_today_price() no date: {len(live)} rows")
    print(f"    businessDate counts: {dict(dates)}")
    print(f"    closePrice null: {len(null_close)} (of which zero volume: {len(null_close_vol)})")
    print(f"    lastUpdatedTime values: {sorted({r.get('lastUpdatedTime') for r in live})[:3]}")
    if live:
        print(f"    row keys: {list(live[0].keys())}")

    dated = nepse.get_today_price(date="2026-11-05", use_cache=False)
    dmap = rows_by_symbol(dated)
    ddates = Counter(r.get("businessDate") for r in dated)
    print(f"\n[3] get_today_price(date=2026-11-05): {len(dated)} rows")
    print(f"    businessDate counts: {dict(ddates)}")

    print("\n[4] OHLCV + previousDayClosePrice on 2026-11-05")
    for sym in ("NABIL", "NLIC", "UPPER", "SBL"):
        r = dmap.get(sym)
        if not r:
            print(f"    {sym}: NOT PRESENT")
            continue
        print(f"    {sym}: O={r.get('openPrice')} H={r.get('highPrice')} "
              f"L={r.get('lowPrice')} C={r.get('closePrice')} "
              f"V={r.get('totalTradeQuantity')} prev={r.get('previousDayClosePrice')} "
              f"prevAlt={r.get('previousClose')}")

    fields = ("openPrice", "highPrice", "lowPrice", "closePrice",
              "totalTradeQuantity", "previousDayClosePrice", "previousClose",
              "businessDate", "lastUpdatedTime")
    only_live = set(lmap) - set(dmap)
    only_dated = set(dmap) - set(lmap)
    diffs = []
    for sym in sorted(set(lmap) & set(dmap)):
        for f in fields:
            if lmap[sym].get(f) != dmap[sym].get(f):
                diffs.append((sym, f, lmap[sym].get(f), dmap[sym].get(f)))
    print(f"\n[4b] live vs dated: live-only symbols={sorted(only_live)} "
          f"dated-only={sorted(only_dated)}")
    print(f"     field diffs: {len(diffs)}")
    for d in diffs[:15]:
        print(f"       {d[0]}.{d[1]}: {d[2]} vs {d[3]}")

    print("\n[5] closePrice coverage on 2026-11-05")
    dnull = [r for r in dated if r.get("closePrice") is None]
    dnull_zero = [r for r in dnull if not r.get("totalTradeQuantity")]
    dnull_novol = [r for r in dnull if r.get("totalTradeQuantity")]
    print(f"    null closePrice rows: {len(dnull)} of {len(dated)}")
    print(f"      zero volume (expected untraded): {len(dnull_zero)}")
    print(f"      with volume (real gaps): {len(dnull_novol)} -> "
          f"{[r.get('symbol') for r in dnull_novol][:20]}")
    print(f"    non-null closePrice rows: {len(dated) - len(dnull)}")

    print("\n" + "=" * 72)
    print(f"DONE -- {len(REQUESTS)} HTTP requests")
    for i, r in enumerate(REQUESTS, 1):
        print(f"  {i}. {r}")
    print("=" * 72)


if __name__ == "__main__":
    main()
