"""
Load stage: read one ``data/raw/YYYY-MM-DD.json`` and write it to Supabase.

Usage::

    python -m collector.load --file data/raw/YYYY-MM-DD.json [--commit]
    python -m collector.load --dir data/raw [--commit]

Default is a dry run: parse, re-validate and print what would be written,
with **no network at all**. ``--commit`` is the only way to write, and it
reads ``SUPABASE_URL`` and ``SUPABASE_SERVICE_ROLE_KEY`` from the process
environment only — never from a file, and values are never printed.

Safety boundary (decision 12): this is the only collector module that will
ever hold the service-role key, so it must not import ``nepse_data_api``,
``collector.nepse_client`` or ``collector.fetch``. It treats the raw JSON on
disk as untrusted input: the source and date are checked, and the rows are
re-validated with ``collector.validate`` before anything is written.

Status handling:
  ok      — upsert instruments, upsert daily_prices, insert one run row.
  empty   — no price rows; one run row only.
  error   — no price rows; one run row only.
  suspect — no price rows; one run row only.

Exit codes: 0 = loaded (any status) or dry run printed, 1 = rejected/failed.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence
from urllib.parse import urlsplit

import requests

from .validate import STATUS_ERROR, STATUS_OK, validate_day

SOURCE_NAME = "nepse-data-api"
BATCH_SIZE = 1000
MAX_ROWS = 1000
MAX_FILE_BYTES = 5 * 1024 * 1024
FILE_LIMIT_LABEL = "5 MiB"
SUPABASE_URL_VAR = "SUPABASE_URL"
SUPABASE_KEY_VAR = "SUPABASE_SERVICE_ROLE_KEY"
REQUEST_TIMEOUT_SECONDS = 30

INSTRUMENTS_TABLE = "instruments"
PRICES_TABLE = "daily_prices"
RUNS_TABLE = "collector_runs"

INSTRUMENTS_CONFLICT = "symbol"
PRICES_CONFLICT = "symbol,trade_date"


class LoadError(Exception):
    """A file or environment problem that must stop the load."""


@dataclass(frozen=True)
class LoadPlan:
    """Exactly what would be written for one raw file."""

    trade_date: str
    status: str
    http_status: int | None
    row_count: int
    rows_rejected: int
    instruments: tuple[dict[str, Any], ...] = ()
    prices: tuple[dict[str, Any], ...] = ()
    run: dict[str, Any] = field(default_factory=dict)
    rejected_symbols: tuple[str | None, ...] = ()

    @property
    def writes_prices(self) -> bool:
        return self.status == STATUS_OK

    def to_summary(self) -> dict[str, Any]:
        return {
            "file_date": self.trade_date,
            "status": self.status,
            "http_status": self.http_status,
            "row_count": self.row_count,
            "accepted_rows": len(self.prices),
            "rejected_rows": self.rows_rejected,
            # Every tolerated rejection is named so a human can spot an equity.
            "rejected_symbols": list(self.rejected_symbols),
            "writes_price_rows": self.writes_prices,
            "instruments": len(self.instruments),
            "daily_prices": len(self.prices),
            "batches": {
                INSTRUMENTS_TABLE: batch_count(len(self.instruments)),
                PRICES_TABLE: batch_count(len(self.prices)),
                RUNS_TABLE: batch_count(1),
            },
            "collector_run": self.run,
        }


class Writer(Protocol):
    """The injectable HTTP layer. Tests pass a fake; production uses PostgREST."""

    def upsert(self, table: str, rows: Sequence[Mapping[str, Any]], conflict: str) -> None: ...

    def insert(self, table: str, rows: Sequence[Mapping[str, Any]]) -> None: ...


def batch_count(total: int) -> int:
    return (total + BATCH_SIZE - 1) // BATCH_SIZE if total else 0


def chunked(rows: Sequence[Any], size: int = BATCH_SIZE) -> list[Sequence[Any]]:
    """Split rows into batches of at most ``size``, preserving order."""
    if size < 1:
        raise ValueError("batch size must be at least 1")
    return [rows[i : i + size] for i in range(0, len(rows), size)]


def _filename_date(path: Path) -> dt.date:
    stem = path.stem
    try:
        return dt.date.fromisoformat(stem)
    except ValueError as exc:
        raise LoadError(f"filename must be YYYY-MM-DD.json, got {path.name!r}") from exc


def _require_mapping(value: Any, what: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise LoadError(f"{what} must be a JSON object")
    return value


def _raw_number(value: Any) -> Any:
    """Numbers pass through unchanged (no arithmetic); not textually verbatim."""
    return value


def read_raw_file(path: Path) -> tuple[dt.date, Mapping[str, Any], list[Mapping[str, Any]]]:
    """Read and structurally check a raw fetch file."""
    if not path.is_file():
        raise LoadError(f"no such file: {path}")
    if path.suffix != ".json":
        raise LoadError(f"file must have a .json suffix, got {path.name!r}")
    if os.stat(path).st_size > MAX_FILE_BYTES:
        # Name only the limit: no path, no byte count, nothing from the file.
        raise LoadError(f"raw file exceeds the {FILE_LIMIT_LABEL} limit")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise LoadError(f"cannot read {path.name}: {exc}") from exc

    data = _require_mapping(payload, "raw file")
    meta = _require_mapping(data.get("meta"), "meta")
    rows = data.get("rows")
    if not isinstance(rows, list):
        raise LoadError("rows must be a JSON array")
    if len(rows) > MAX_ROWS:
        raise LoadError(f"file has {len(rows)} rows, more than the {MAX_ROWS} row limit")

    file_date = _filename_date(path)

    if meta.get("source") != SOURCE_NAME:
        raise LoadError(f"meta.source must be {SOURCE_NAME!r}, got {meta.get('source')!r}")

    requested = meta.get("requested_date")
    if requested != file_date.isoformat():
        raise LoadError(
            f"meta.requested_date {requested!r} does not match filename date {file_date.isoformat()}"
        )

    http_status = meta.get("http_status")
    if http_status is not None and not isinstance(http_status, int):
        raise LoadError(f"meta.http_status must be an integer or null, got {http_status!r}")

    for row in rows:
        if not isinstance(row, Mapping):
            raise LoadError("every row must be a JSON object")

    return file_date, meta, rows  # type: ignore[return-value]


def _run_error(status: str, http_status: int | None) -> str | None:
    """Run-row error text: status and http_status only.

    ``meta.error`` is deliberately not persisted: it is file-supplied text that
    could carry anything, and the run row only needs to say what the day was.
    """
    if status == STATUS_OK:
        return None
    return f"fetch status={status} http_status={http_status}"


def build_plan(
    file_date: dt.date,
    meta: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
) -> LoadPlan:
    """Turn a raw file into the exact payloads the loader would send."""
    http_status = meta.get("http_status")
    result = validate_day(rows, file_date, http_status)

    declared = meta.get("status")
    if declared != result.status:
        raise LoadError(
            f"meta.status {declared!r} disagrees with re-validation ({result.status}); refusing"
        )

    run = {
        "trade_date": file_date.isoformat(),
        "status": result.status,
        "http_status": http_status,
        "row_count": result.row_count,
        "rows_rejected": len(result.rejected_rows),
        "source": SOURCE_NAME,
        "fetched_at": meta.get("fetched_at"),
        "error": _run_error(result.status, http_status),
    }

    if result.status != STATUS_OK:
        return LoadPlan(
            trade_date=file_date.isoformat(),
            status=result.status,
            http_status=http_status,
            row_count=result.row_count,
            rows_rejected=len(result.rejected_rows),
            run=run,
            rejected_symbols=tuple(r.symbol for r in result.rejected_rows),
        )

    instruments: dict[str, dict[str, Any]] = {}
    prices: list[dict[str, Any]] = []
    # Only rows that passed every rule are written; tolerated high_low_bounds
    # rows are already excluded by the validator.
    for row in result.accepted_rows:
        symbol = row.get("symbol")
        if symbol is None:
            continue
        symbol = str(symbol)
        instruments.setdefault(
            symbol,
            {"symbol": symbol, "name": row.get("securityName"), "sector": None},
        )
        prices.append(
            {
                "symbol": symbol,
                "trade_date": file_date.isoformat(),
                "open": _raw_number(row.get("openPrice")),
                "high": _raw_number(row.get("highPrice")),
                "low": _raw_number(row.get("lowPrice")),
                "close": _raw_number(row.get("closePrice")),
                "volume": _raw_number(row.get("totalTradedQuantity")),
                # Field names as observed in the source payload and recorded in
                # docs/phase2-research.md; absent fields become null, never guessed.
                "prev_close": _raw_number(row.get("previousDayClosePrice")),
                "turnover": _raw_number(row.get("totalTradedValue")),
                "trades": _raw_number(row.get("totalTrades")),
                "source": SOURCE_NAME,
                "fetched_at": meta.get("fetched_at"),
            }
        )

    return LoadPlan(
        trade_date=file_date.isoformat(),
        status=result.status,
        http_status=http_status,
        row_count=result.row_count,
        rows_rejected=len(result.rejected_rows),
        instruments=tuple(instruments.values()),
        prices=tuple(prices),
        run=run,
        rejected_symbols=tuple(r.symbol for r in result.rejected_rows),
    )


def _record_load_failure(writer: Writer, plan: LoadPlan, stage: str) -> None:
    """Best-effort error run row after a write failure; never masks the original error."""
    run = dict(plan.run)
    run["status"] = STATUS_ERROR
    run["error"] = f"load failed at {stage}"
    try:
        writer.insert(RUNS_TABLE, [run])
    except Exception:
        return


def commit_plan(plan: LoadPlan, writer: Writer) -> None:
    """Write a plan in the required order: instruments, prices, then the run row."""
    if plan.writes_prices:
        stages = (
            ("instruments", INSTRUMENTS_TABLE, plan.instruments, INSTRUMENTS_CONFLICT),
            ("prices", PRICES_TABLE, plan.prices, PRICES_CONFLICT),
        )
        for stage, table, rows, conflict in stages:
            try:
                for batch in chunked(rows):
                    writer.upsert(table, batch, conflict)
            except Exception:
                _record_load_failure(writer, plan, stage)
                raise
    try:
        writer.insert(RUNS_TABLE, [plan.run])
    except Exception as exc:
        # The run row is the last write of an attempt: report the stage by name,
        # quote no response text, and do not try a second insert.
        raise LoadError("load failed at run-row") from exc


class PostgrestWriter:
    """Minimal PostgREST writer using the service-role key. Never logs the key."""

    def __init__(
        self,
        base_url: str,
        service_key: str,
        session: requests.Session | None = None,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.session = session or requests.Session()
        self.timeout = timeout
        self.session.headers.update(
            {
                "apikey": service_key,
                "Authorization": f"Bearer {service_key}",
                "Content-Type": "application/json",
                "User-Agent": "nepse-sim-collector/0.1 (load stage)",
            }
        )

    def _post(self, table: str, rows: Sequence[Mapping[str, Any]], prefer: str, params=None) -> None:
        url = f"{self.base_url}/rest/v1/{table}"
        try:
            response = self.session.post(
                url,
                params=params or {},
                json=list(rows),
                headers={"Prefer": prefer},
                timeout=self.timeout,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            # Only the class name: the message may carry a URL or a key.
            raise LoadError(f"{table}: {type(exc).__name__}") from exc
        status = response.status_code
        if not 200 <= status < 300:
            # Never quote the body: it is server text and may hold anything.
            raise LoadError(f"{table}: HTTP {status}")

    def upsert(self, table: str, rows: Sequence[Mapping[str, Any]], conflict: str) -> None:
        if not rows:
            return
        self._post(
            table,
            rows,
            prefer="resolution=merge-duplicates,return=minimal",
            params={"on_conflict": conflict},
        )

    def insert(self, table: str, rows: Sequence[Mapping[str, Any]]) -> None:
        if not rows:
            return
        self._post(table, rows, prefer="return=minimal")


def _is_allowed_url(url: str) -> bool:
    """HTTPS anywhere; plain HTTP only for a loopback host."""
    if url.startswith("https://"):
        return True
    parts = urlsplit(url)
    return parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1")


def writer_from_env(env: Mapping[str, str] | None = None) -> PostgrestWriter:
    """Build the real writer from the process environment, or explain what is missing."""
    environ = os.environ if env is None else env
    missing = [name for name in (SUPABASE_URL_VAR, SUPABASE_KEY_VAR) if not environ.get(name)]
    if missing:
        raise LoadError(
            "--commit needs the environment variable(s): "
            + ", ".join(missing)
            + " (set them in the shell; this module never reads .env files)"
        )
    url = environ[SUPABASE_URL_VAR]
    if not _is_allowed_url(url):
        # The value is never printed: only the variable name and the rule.
        raise LoadError(
            f"{SUPABASE_URL_VAR} must start with https:// "
            "(http://localhost and http://127.0.0.1 are the only exceptions)"
        )
    return PostgrestWriter(url, environ[SUPABASE_KEY_VAR])


def load_file(
    file: str | Path,
    *,
    commit: bool = False,
    writer: Writer | None = None,
    env: Mapping[str, str] | None = None,
) -> LoadPlan:
    """Read, check and (with ``commit``) write one raw file. Returns its plan."""
    path = Path(file)
    file_date, meta, rows = read_raw_file(path)
    plan = build_plan(file_date, meta, rows)

    if commit:
        active_writer = writer if writer is not None else writer_from_env(env)
        commit_plan(plan, active_writer)
    return plan


def run(
    file: str | Path,
    *,
    commit: bool = False,
    writer: Writer | None = None,
    env: Mapping[str, str] | None = None,
) -> int:
    """Load one raw file. Dry run by default; returns the process exit code."""
    plan = load_file(file, commit=commit, writer=writer, env=env)
    summary = {"committed" if commit else "dry_run": True, **plan.to_summary()}
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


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


def run_dir(
    directory: str | Path,
    *,
    commit: bool = False,
    writer: Writer | None = None,
    env: Mapping[str, str] | None = None,
) -> int:
    """Load every dated raw file in ``directory``, oldest first.

    Stops at the first ``LoadError``: the failing file is named and the counts
    say how far it got. Dry run by default (nothing is written at all).
    """
    target = Path(directory)
    if not target.is_dir():
        raise LoadError(f"not a directory: {target}")

    # Resolve credentials once, before any file is written.
    active_writer = writer
    if commit and active_writer is None:
        active_writer = writer_from_env(env)

    loaded = skipped = failed = 0
    failed_file: str | None = None
    error: str | None = None
    last_date: str | None = None
    rejected: dict[str, list[str]] = {}

    for file_date, path in _dated_files(target):
        last_date = file_date.isoformat()
        try:
            plan = load_file(path, commit=commit, writer=active_writer)
        except LoadError as exc:
            failed = 1
            failed_file = path.name
            error = str(exc)
            break
        if plan.rejected_symbols:
            rejected[plan.trade_date] = [s for s in plan.rejected_symbols if s is not None]
        if plan.writes_prices:
            loaded += 1
        else:
            skipped += 1

    summary = {
        "committed" if commit else "dry_run": True,
        "files_loaded": loaded,
        "files_skipped": skipped,
        "files_failed": failed,
        "failed_file": failed_file,
        "error": error,
        "last_date": last_date,
        "rejected_symbols": rejected,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 1 if failed else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m collector.load",
        description="Load raw collector files into Supabase (dry run unless --commit).",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", help="path to data/raw/YYYY-MM-DD.json")
    source.add_argument("--dir", help="directory of YYYY-MM-DD.json files, oldest first")
    parser.add_argument("--commit", action="store_true", help="write to Supabase (needs env vars)")
    args = parser.parse_args(argv)

    try:
        if args.dir is not None:
            return run_dir(args.dir, commit=args.commit)
        return run(args.file, commit=args.commit)
    except LoadError as exc:
        print(f"load failed: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        # Never a traceback and never the exception text: it may carry secrets.
        print(f"load failed: unexpected {type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
