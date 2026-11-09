"""
Backfill walker (fetch side): walk backward over Mon-Fri dates and save raw JSON.

Usage::

    python -m collector.backfill --days N [--end YYYY-MM-DD] [--dry-run]

Each date goes through the existing fetch path (``collector.fetch.run`` →
``collector.nepse_client.fetch_day``), so the ~1 request/second throttle and
the single-host policy are unchanged. No Supabase variables are read here.

Resumable: a date whose ``data/raw/<date>.json`` already exists with
``meta.status == "ok"`` is skipped.

Stop rules (defaults, overridable constants):
  * 3 CONSECUTIVE hard errors (status "error", i.e. HTTP not 200) — the oldest
    date reached is recorded; the walk stops.
  * 15 consecutive empty weekdays — long holiday blocks exist, so an empty
    weekday never stops the walk straight away. An empty weekday is NEVER
    recorded or reported as "market closed".
  * a "suspect" day never stops the walk; it is listed in the summary.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from . import nepse_client
from .calendar import is_expected_session
from .fetch import DEFAULT_RAW_DIR, run as fetch_run
from .validate import STATUS_EMPTY, STATUS_ERROR, STATUS_OK, STATUS_SUSPECT

MAX_DAYS = 60
MAX_CONSECUTIVE_ERRORS = 3
MAX_CONSECUTIVE_EMPTY_WEEKDAYS = 15
CLOSE_HOUR_NEPAL = 16
# Nepal has used a single fixed offset (UTC+05:45, no DST) since 1986.
NEPAL_TZ = dt.timezone(dt.timedelta(hours=5, minutes=45))

STATUS_BY_EXIT_CODE = {0: STATUS_OK, 1: STATUS_ERROR, 2: STATUS_EMPTY, 3: STATUS_SUSPECT}

FetchOne = Callable[..., int]


@dataclass
class WalkResult:
    """What one walk did. Counts are per attempted date, not per weekday."""

    fetched_ok: list[str] = field(default_factory=list)
    empty: list[str] = field(default_factory=list)
    suspect: list[str] = field(default_factory=list)
    error: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    rejected_symbols: dict[str, list[str]] = field(default_factory=dict)
    stop_reason: str = ""
    stop_date: str | None = None
    requests: int = 0

    @property
    def earliest_ok(self) -> str | None:
        return self.fetched_ok[0] if self.fetched_ok else None

    @property
    def latest_ok(self) -> str | None:
        return self.fetched_ok[-1] if self.fetched_ok else None

    def to_summary(self) -> dict[str, object]:
        return {
            "fetched_ok": len(self.fetched_ok),
            "empty": len(self.empty),
            "suspect": len(self.suspect),
            "error": len(self.error),
            "skipped": len(self.skipped),
            "earliest_ok_date": self.earliest_ok,
            "latest_ok_date": self.latest_ok,
            "suspect_dates": list(self.suspect),
            # Tolerated rejections, per ok day: a human must be able to see
            # whether a normal equity ever appears here.
            "rejected_symbols": self.rejected_symbols,
            "stop_reason": self.stop_reason,
            "stop_date": self.stop_date,
            "http_requests": self.requests,
        }


def latest_completed_weekday(now: dt.datetime | None = None) -> dt.date:
    """Latest Mon-Fri date whose session should be over, in Nepal time.

    Before 16:00 Nepal time today is not finished, so the previous weekday is
    the latest completed one. Weekends are skipped.
    """
    current = now or dt.datetime.now(NEPAL_TZ)
    if current.tzinfo is None:
        current = current.replace(tzinfo=NEPAL_TZ)
    else:
        current = current.astimezone(NEPAL_TZ)
    day = current.date()
    if current.hour < CLOSE_HOUR_NEPAL:
        day -= dt.timedelta(days=1)
    while not is_expected_session(day):
        day -= dt.timedelta(days=1)
    return day


def previous_weekday(day: dt.date) -> dt.date:
    day -= dt.timedelta(days=1)
    while not is_expected_session(day):
        day -= dt.timedelta(days=1)
    return day


def _existing_meta(path: Path) -> dict[str, Any] | None:
    """``meta`` of a raw file, or None when it is missing/unreadable."""
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    meta = payload.get("meta") if isinstance(payload, dict) else None
    return dict(meta) if isinstance(meta, Mapping) else None


def _rejected_symbols(meta: Mapping[str, Any] | None) -> list[str]:
    """Symbols in ``meta.rejected`` (empty when the field is absent)."""
    if not isinstance(meta, Mapping):
        return []
    entries = meta.get("rejected")
    if not isinstance(entries, list):
        return []
    return [
        str(entry["symbol"])
        for entry in entries
        if isinstance(entry, Mapping) and entry.get("symbol") is not None
    ]


def walk(
    days: int,
    *,
    end: dt.date | None = None,
    dry_run: bool = False,
    raw_dir: Path | None = None,
    fetch_one: FetchOne = fetch_run,
    request_counter: Callable[[], int] = nepse_client.total_requests,
    max_consecutive_errors: int = MAX_CONSECUTIVE_ERRORS,
    max_consecutive_empty: int = MAX_CONSECUTIVE_EMPTY_WEEKDAYS,
) -> WalkResult:
    """Walk backward from ``end`` for at most ``days`` weekdays."""
    if days < 1:
        raise ValueError("days must be at least 1")
    if days > MAX_DAYS:
        raise ValueError(f"days must be at most {MAX_DAYS}")

    target_dir = raw_dir if raw_dir is not None else DEFAULT_RAW_DIR
    requests_before = request_counter()
    result = WalkResult()
    consecutive_errors = 0
    consecutive_empty = 0

    day = end or latest_completed_weekday()
    while not is_expected_session(day):
        day -= dt.timedelta(days=1)

    attempted = 0
    while attempted < days:
        iso = day.isoformat()
        attempted += 1

        existing = _existing_meta(target_dir / f"{iso}.json")
        if existing is not None and existing.get("status") == STATUS_OK:
            result.skipped.append(iso)
            result.rejected_symbols[iso] = _rejected_symbols(existing)
            # A resume hit is neither a success nor a failure for the stop rules.
            consecutive_errors = 0
            consecutive_empty = 0
        else:
            captured: dict[str, Any] = {}
            code = fetch_one(
                day,
                dry_run=dry_run,
                raw_dir=target_dir,
                quiet=True,
                on_meta=captured.update,
            )
            status = STATUS_BY_EXIT_CODE.get(code, STATUS_ERROR)
            if status == STATUS_OK:
                result.fetched_ok.append(iso)
                result.rejected_symbols[iso] = _rejected_symbols(captured)
                consecutive_errors = 0
                consecutive_empty = 0
            elif status == STATUS_EMPTY:
                result.empty.append(iso)
                consecutive_errors = 0
                consecutive_empty += 1
            elif status == STATUS_SUSPECT:
                result.suspect.append(iso)
                consecutive_errors = 0
                consecutive_empty = 0
            else:
                result.error.append(iso)
                consecutive_errors += 1
                consecutive_empty = 0

            if consecutive_errors >= max_consecutive_errors:
                result.stop_reason = f"{consecutive_errors} consecutive hard errors"
                result.stop_date = iso
                break
            if consecutive_empty >= max_consecutive_empty:
                result.stop_reason = f"{consecutive_empty} consecutive empty weekdays"
                result.stop_date = iso
                break

        if attempted >= days:
            break
        day = previous_weekday(day)

    # The walk runs backward; sort ascending so "earliest" is the oldest date.
    result.fetched_ok.sort()
    if not result.stop_reason:
        result.stop_reason = "reached --days limit"
        result.stop_date = None
    result.requests = request_counter() - requests_before
    return result


def run(
    days: int,
    *,
    end: dt.date | None = None,
    dry_run: bool = False,
    raw_dir: Path | None = None,
) -> int:
    """Walk and print one summary. Returns 0 on a completed walk, 1 otherwise."""
    if days < 1 or days > MAX_DAYS:
        raise ValueError(f"--days must be between 1 and {MAX_DAYS}")
    result = walk(days, end=end, dry_run=dry_run, raw_dir=raw_dir)
    print(json.dumps({"dry_run": dry_run, **result.to_summary()}, indent=2))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m collector.backfill",
        description=f"Walk backward over Mon-Fri dates and save raw JSON (max {MAX_DAYS} days).",
    )
    parser.add_argument("--days", type=int, required=True, help=f"weekdays to try, 1..{MAX_DAYS}")
    parser.add_argument("--end", help="start date YYYY-MM-DD (default: latest completed weekday)")
    parser.add_argument("--dry-run", action="store_true", help="print only; write no raw files")
    args = parser.parse_args(argv)

    if args.days < 1 or args.days > MAX_DAYS:
        parser.error(f"--days must be between 1 and {MAX_DAYS}")

    end = None
    if args.end:
        try:
            end = dt.date.fromisoformat(args.end)
        except ValueError:
            parser.error(f"--end must be YYYY-MM-DD, got {args.end!r}")

    try:
        return run(args.days, end=end, dry_run=args.dry_run)
    except ValueError as exc:
        print(f"backfill failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
