"""Offline tests for collector.revalidate. No network, no database."""

from __future__ import annotations

import ast
import json
from pathlib import Path

from collector import revalidate

FETCHED_AT = "2026-11-07T07:49:46.645338+00:00"
RULE_KEYS = (
    "business_date",
    "ohlc_present_positive",
    "high_low_bounds",
    "volume",
    "duplicate_symbol",
    "row_count_min",
    "row_count_drop",
)


def make_rows(count: int = 350, date: str = "2026-11-06") -> list[dict]:
    return [
        {
            "symbol": f"SYM{i:03d}",
            "businessDate": date,
            "securityName": f"Symbol {i} Limited",
            "openPrice": 100.0 + i,
            "highPrice": 106.0 + i,
            "lowPrice": 99.0 + i,
            "closePrice": 104.0 + i,
            "totalTradedQuantity": 1000 + i,
            "totalTradedValue": 104000.5 + i,
            "previousDayClosePrice": 99.5 + i,
            "totalTrades": 7 + i,
        }
        for i in range(count)
    ]


def debenture_row(row: dict) -> dict:
    """Make one row fail high_low_bounds only."""
    row.update(
        {
            "openPrice": 500.0,
            "highPrice": 500.0,
            "lowPrice": 500.0,
            "closePrice": 495.0,
            "previousDayClosePrice": 500.0,
            "totalTradedQuantity": 5,
        }
    )
    return row


def write_raw(
    raw_dir: Path,
    *,
    date: str = "2026-11-06",
    rows: list[dict],
    status: str = "suspect",
    per_rule_counts: dict | None = None,
    rejected: list[dict] | None = None,
) -> Path:
    payload = {
        "meta": {
            "source": "nepse-data-api",
            "library_version": "1.0.0.4",
            "requested_date": date,
            "fetched_at": FETCHED_AT,
            "http_status": 200,
            "row_count": len(rows),
            "status": status,
            "per_rule_counts": per_rule_counts if per_rule_counts is not None else {k: 0 for k in RULE_KEYS},
            "rejected_count": len(rejected or []),
            "rejected": rejected or [],
        },
        "rows": rows,
    }
    path = raw_dir / f"{date}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def test_dry_run_reports_status_and_symbols_but_changes_nothing(tmp_path, capsys):
    rows = make_rows()
    rows[7] = debenture_row(rows[7])
    path = write_raw(tmp_path, rows=rows, status="suspect")
    before = path.read_bytes()

    assert revalidate.run(tmp_path) == 0

    assert path.read_bytes() == before
    printed = capsys.readouterr().out
    assert "suspect -> ok" in printed
    assert "rejected=1" in printed
    assert "SYM007" in printed


def test_write_updates_only_the_four_meta_fields_and_keeps_rows_identical(tmp_path):
    rows = make_rows()
    rows[7] = debenture_row(rows[7])
    path = write_raw(tmp_path, rows=rows, status="suspect")
    old_text = path.read_text(encoding="utf-8")
    old_payload = json.loads(old_text)

    assert revalidate.run(tmp_path, write=True) == 0

    new_text = path.read_text(encoding="utf-8")
    new_payload = json.loads(new_text)
    meta = new_payload["meta"]
    assert meta["status"] == "ok"
    assert meta["rejected_count"] == 1
    assert meta["rejected"][0]["symbol"] == "SYM007"
    assert set(meta["rejected"][0]) == {"symbol", "reasons"}
    assert meta["per_rule_counts"]["high_low_bounds"] == 1

    changed_keys = {"status", "per_rule_counts", "rejected_count", "rejected"}
    for key, value in old_payload["meta"].items():
        if key in changed_keys:
            continue
        assert meta[key] == value, f"{key} must not change"

    assert new_payload["rows"] == old_payload["rows"]
    assert new_text.split('"rows":', 1)[1] == old_text.split('"rows":', 1)[1]


def test_unchanged_file_is_not_rewritten(tmp_path, capsys):
    rows = make_rows()
    path = write_raw(tmp_path, rows=rows, status="ok")
    before_bytes = path.read_bytes()
    before_mtime = path.stat().st_mtime_ns

    assert revalidate.run(tmp_path, write=True) == 0

    assert path.read_bytes() == before_bytes
    assert path.stat().st_mtime_ns == before_mtime
    assert "ok -> ok" in capsys.readouterr().out


def test_revalidate_has_no_network_imports():
    source = Path(revalidate.__file__).read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            imported.add(module)
            imported.update(f"{module}.{alias.name}" for alias in node.names)

    forbidden = (
        "requests",
        "urllib.request",
        "nepse_data_api",
        "collector.nepse_client",
        "collector.fetch",
        "collector.load",
    )
    for name in forbidden:
        assert not any(
            item == name or item.startswith(name + ".") for item in imported
        ), f"{name} imported by collector/revalidate.py"
