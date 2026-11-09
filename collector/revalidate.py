"""
Re-validate stored raw files against the current rules (offline, no network).

Usage::

    python -m collector.revalidate --dir data/raw [--write]

Dry run by default: per file it prints the old status -> the new status, the
rejected count and the rejected symbols. ``--write`` rewrites ONLY
``meta.status``, ``meta.per_rule_counts``, ``meta.rejected_count`` and
``meta.rejected``; ``rows`` and every other meta field are left untouched, and a
file whose result is unchanged is not rewritten.

This module never touches the network and never reads a credential: it imports
neither ``collector.nepse_client``, ``collector.fetch`` nor ``requests``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from .validate import ValidationResult, validate_day

# The only meta fields this module may rewrite.
META_FIELDS = ("status", "per_rule_counts", "rejected_count", "rejected")


def _dated_files(directory: Path) -> list[tuple[dt.date, Path]]:
    """Every ``YYYY-MM-DD.json`` in ``directory``, oldest first."""
    dated: list[tuple[dt.date, Path]] = []
    for path in directory.iterdir():
        if not path.is_file() or path.suffix != ".json":
            continue
        try:
            dated.append((dt.date.fromisoformat(path.stem), path))
        except ValueError:
            continue
    return sorted(dated, key=lambda item: item[0])


def _new_meta_values(result: ValidationResult) -> dict[str, Any]:
    """The four meta fields the current rules produce."""
    return {
        "status": result.status,
        "per_rule_counts": dict(result.per_rule_counts),
        "rejected_count": len(result.rejected_rows),
        "rejected": [
            {"symbol": row.symbol, "reasons": list(row.reasons)}
            for row in result.rejected_rows
        ],
    }


def revalidate_file(path: Path, *, write: bool = False) -> dict[str, Any]:
    """Re-validate one stored raw file; rewrite the four meta fields with ``write``."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    meta = payload.get("meta") if isinstance(payload, dict) else None
    rows = payload.get("rows") if isinstance(payload, dict) else None
    if not isinstance(meta, dict) or not isinstance(rows, list):
        raise ValueError("not a raw fetch file (meta/rows missing)")

    file_date = dt.date.fromisoformat(path.stem)
    result = validate_day(rows, file_date, meta.get("http_status"))
    new_values = _new_meta_values(result)
    changed = any(meta.get(key) != new_values[key] for key in META_FIELDS)

    old_status = meta.get("status")
    written = False
    if write and changed:
        meta.update(new_values)
        payload["meta"] = meta
        # Same formatting as the fetch stage, so ``rows`` keeps its exact text.
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        written = True

    return {
        "file": path.name,
        "old_status": old_status,
        "new_status": result.status,
        "rejected_count": len(result.rejected_rows),
        "rejected_symbols": [
            row.symbol for row in result.rejected_rows if row.symbol is not None
        ],
        "changed": changed,
        "written": written,
    }


def _format_line(report: dict[str, Any]) -> str:
    if "error" in report:
        return f"{report['file']}: skipped ({report['error']})"
    symbols = ", ".join(report["rejected_symbols"]) or "-"
    if report["written"]:
        flag = "written"
    elif report["changed"]:
        flag = "would write"
    else:
        flag = "unchanged"
    return (
        f"{report['file']}: {report['old_status']} -> {report['new_status']}"
        f"  rejected={report['rejected_count']}  symbols: {symbols}  [{flag}]"
    )


def run(directory: str | Path, *, write: bool = False) -> int:
    """Re-validate every dated raw file in ``directory``. Returns the exit code."""
    target = Path(directory)
    if not target.is_dir():
        print(f"revalidate failed: not a directory: {target}", file=sys.stderr)
        return 1

    files = changed = written = 0
    for _, path in _dated_files(target):
        files += 1
        try:
            report = revalidate_file(path, write=write)
        except (OSError, ValueError) as exc:
            report = {"file": path.name, "error": type(exc).__name__}
        changed += int(bool(report.get("changed")))
        written += int(bool(report.get("written")))
        print(_format_line(report))

    print(f"{files} files, {changed} changed, {written} written")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m collector.revalidate",
        description="Re-validate stored raw files (offline; dry run unless --write).",
    )
    parser.add_argument("--dir", required=True, help="directory of YYYY-MM-DD.json files")
    parser.add_argument(
        "--write",
        action="store_true",
        help="rewrite meta.status/per_rule_counts/rejected_count/rejected only",
    )
    args = parser.parse_args(argv)
    return run(args.dir, write=args.write)


if __name__ == "__main__":
    sys.exit(main())
