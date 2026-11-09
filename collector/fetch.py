"""
Fetch one NEPSE trading day and write it to ``data/raw/YYYY-MM-DD.json``.

Usage::

    python -m collector.fetch --date YYYY-MM-DD [--dry-run] [--previous-count N]

Exit codes: 0 = ok, 2 = empty (HTTP 200, no rows), 3 = suspect, 1 = error.

This is the fetch stage of decision 12: it has no Supabase variables and
never reads ``.env`` files. It only calls the source and writes JSON; the
separate load stage holds the service key and parses that JSON.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any, Callable, Sequence

from .nepse_client import SOURCE_NAME, fetch_day, library_version
from .validate import STATUS_EMPTY, STATUS_ERROR, STATUS_OK, STATUS_SUSPECT, validate_day

EXIT_BY_STATUS = {
    STATUS_OK: 0,
    STATUS_ERROR: 1,
    STATUS_EMPTY: 2,
    STATUS_SUSPECT: 3,
}

DEFAULT_RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"


def build_meta(
    *,
    requested_date: dt.date,
    fetched_at: str,
    version: str,
    http_status: int | None,
    result: Any,
) -> dict[str, Any]:
    """The meta block written next to the rows."""
    return {
        "source": SOURCE_NAME,
        "library_version": version,
        "requested_date": requested_date.isoformat(),
        "fetched_at": fetched_at,
        "http_status": http_status,
        "row_count": result.row_count,
        "status": result.status,
        "per_rule_counts": dict(result.per_rule_counts),
        "rejected_count": len(result.rejected_rows),
        # symbol and reasons only: enough for a human to spot a normal equity.
        "rejected": [
            {"symbol": row.symbol, "reasons": list(row.reasons)}
            for row in result.rejected_rows
        ],
    }


def run(
    date: dt.date | str,
    *,
    dry_run: bool = False,
    previous_count: int | None = None,
    raw_dir: Path | None = None,
    quiet: bool = False,
    on_meta: Callable[[dict[str, Any]], None] | None = None,
) -> int:
    """Fetch, validate and (unless ``dry_run``) write one day. Returns the exit code.

    ``quiet`` suppresses the per-day stdout output; the backfill walker sets it
    and prints one summary instead. ``on_meta`` receives the built meta block
    even in a dry run, so the walker can report tolerated rejected symbols.
    """
    requested = date if isinstance(date, dt.date) else dt.date.fromisoformat(str(date))
    rows, http_status, version = fetch_day(requested)
    result = validate_day(
        rows,
        requested,
        http_status,
        previous_row_count=previous_count,
    )

    meta = build_meta(
        requested_date=requested,
        fetched_at=dt.datetime.now(dt.timezone.utc).isoformat(),
        version=version or library_version(),
        http_status=http_status,
        result=result,
    )
    payload: dict[str, Any] = {"meta": meta, "rows": list(rows)}

    if on_meta is not None:
        on_meta(meta)

    if not dry_run:
        target_dir = raw_dir if raw_dir is not None else DEFAULT_RAW_DIR
        target_dir.mkdir(parents=True, exist_ok=True)
        path = target_dir / f"{requested.isoformat()}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        if not quiet:
            print(f"wrote {path}")

    if not quiet:
        print(json.dumps(meta, indent=2, sort_keys=False))
    return EXIT_BY_STATUS[result.status]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m collector.fetch",
        description="Fetch and validate one NEPSE dated snapshot (fetch stage, no secrets).",
    )
    parser.add_argument("--date", required=True, help="business date, YYYY-MM-DD")
    parser.add_argument("--dry-run", action="store_true", help="print meta and write nothing")
    parser.add_argument(
        "--previous-count",
        type=int,
        default=None,
        help="row count of the previous collected session, for the drop check",
    )
    args = parser.parse_args(argv)

    try:
        requested = dt.date.fromisoformat(args.date)
    except ValueError:
        parser.error(f"--date must be YYYY-MM-DD, got {args.date!r}")

    return run(requested, dry_run=args.dry_run, previous_count=args.previous_count)


if __name__ == "__main__":
    sys.exit(main())
