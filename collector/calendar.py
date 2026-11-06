"""
Trading calendar helpers for the NEPSE collector.

NEPSE's trading week is Mon-Fri; Saturday and Sunday are the weekend.
That is all this module claims to know: it has no holiday list, so a
weekday can still be a holiday, and an empty weekday result is never
proof of a closure.
"""

from __future__ import annotations

import datetime as _dt


def is_expected_session(date: _dt.date) -> bool:
    """Return True when `date` falls on Mon-Fri.

    A weekday can still be a holiday, and an empty result on a weekday is
    never proof that the market was closed — it may be a failed or delayed
    fetch. Callers must still check the HTTP status and the returned row
    count/businessDate before treating a day as collected.
    """
    if not isinstance(date, _dt.date):
        raise TypeError("is_expected_session() expects a datetime.date")
    return date.weekday() < 5
