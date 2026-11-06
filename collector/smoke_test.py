"""Check near-recent dates to confirm weekday mapping and find latest trading day."""
from nepse_data_api import Nepse
import time

nepse = Nepse()

# Nepal trades Sun-Thu, off Fri-Sat. Oct 19 was Monday (should trade). 
# Let's test last few days to find what's working
dates = [
    "2026-10-23",  # Fri (holiday)
    "2026-10-22",  # Thu 
    "2026-10-21",  # Wed
    "2026-10-20",  # Tue
    "2026-10-19",  # Mon
    "2026-10-18",  # Sun
    "2026-10-15",  # Thu (worked before)
    "2026-10-14",  # Wed
    "2026-02-15",  # older
    "2026-01-20",  # older
    "2025-12-15",  # older
]

for d in dates:
    try:
        tp = nepse.get_today_price(date=d, use_cache=False)
        count = len(tp)
        print(f"{d}: {count} stocks")
    except Exception as e:
        print(f"{d}: ERROR")
    time.sleep(1.2)
