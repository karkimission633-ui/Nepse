"""Offline tests for collector.load. No network, no database: the writer is faked."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

from collector import load

FORBIDDEN_MODULES = ("nepse_data_api", "collector.nepse_client", "collector.fetch")
FETCHED_AT = "2026-11-07T07:49:46.645338+00:00"


class FakeWriter:
    def __init__(self):
        self.calls: list[tuple] = []

    def upsert(self, table, rows, conflict):
        self.calls.append(("upsert", table, conflict, [dict(r) for r in rows]))

    def insert(self, table, rows):
        self.calls.append(("insert", table, None, [dict(r) for r in rows]))

    def tables(self, kind):
        return [c[1] for c in self.calls if c[0] == kind]

    def payloads(self, kind, table):
        return [row for c in self.calls if c[0] == kind and c[1] == table for row in c[3]]


def make_rows(count: int = 210, business_date: str = "2026-11-06") -> list[dict]:
    return [
        {
            "symbol": f"SYM{i:03d}",
            "businessDate": business_date,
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


def write_raw(tmp_path: Path, date: str, *, rows=None, status="ok", http_status=200, source=load.SOURCE_NAME, **meta_extra) -> Path:
    payload = {
        "meta": {
            "source": source,
            "library_version": "1.0.0.4",
            "requested_date": date,
            "fetched_at": FETCHED_AT,
            "http_status": http_status,
            "row_count": len(rows or []),
            "status": status,
            "per_rule_counts": {},
            "rejected_count": 0,
            **meta_extra,
        },
        "rows": rows if rows is not None else make_rows(),
    }
    path = tmp_path / f"{date}.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_ok_file_builds_expected_instrument_and_price_payloads(tmp_path):
    path = write_raw(tmp_path, "2026-11-06")

    file_date, meta, rows = load.read_raw_file(path)
    plan = load.build_plan(file_date, meta, rows)

    assert plan.writes_prices is True
    assert plan.status == "ok"
    assert len(plan.instruments) == 210
    assert plan.instruments[0] == {
        "symbol": "SYM000",
        "name": "Symbol 0 Limited",
        "sector": None,
    }
    assert plan.prices[0] == {
        "symbol": "SYM000",
        "trade_date": "2026-11-06",
        "open": 100.0,
        "high": 106.0,
        "low": 99.0,
        "close": 104.0,
        "volume": 1000,
        "prev_close": 99.5,
        "turnover": 104000.5,
        "trades": 7,
        "source": "nepse-data-api",
        "fetched_at": FETCHED_AT,
    }
    assert plan.run["trade_date"] == "2026-11-06"
    assert plan.run["status"] == "ok"
    assert plan.run["http_status"] == 200
    assert plan.run["row_count"] == 210
    assert plan.run["rows_rejected"] == 0
    assert plan.run["source"] == "nepse-data-api"
    assert plan.run["fetched_at"] == FETCHED_AT
    assert plan.run["error"] is None


def test_missing_turnover_and_trades_fields_become_null_not_guessed(tmp_path):
    rows = make_rows()
    for row in rows:
        row.pop("totalTradedValue")
        row.pop("totalTrades")
    path = write_raw(tmp_path, "2026-11-06", rows=rows)

    file_date, meta, read_rows = load.read_raw_file(path)
    plan = load.build_plan(file_date, meta, read_rows)

    assert plan.prices[0]["turnover"] is None
    assert plan.prices[0]["trades"] is None
    assert plan.prices[0]["volume"] == 1000


@pytest.mark.parametrize(
    "status,http_status,expected_error",
    [
        ("suspect", 200, "validation failed: unspecified"),
        ("empty", 200, "0 rows"),
        ("error", 500, "HTTP 500"),
    ],
)
def test_non_ok_files_write_only_one_run_row(tmp_path, status, http_status, expected_error):
    rows = [] if status in ("empty", "error") else make_rows()
    path = write_raw(tmp_path, "2026-11-06", rows=rows, status=status, http_status=http_status)

    # Non-ok files are gated by meta.status, so this needs no re-validation match
    # for suspect here: build a suspect file whose rows really fail a rule.
    if status == "suspect":
        bad = make_rows()
        bad[0]["closePrice"] = None
        path = write_raw(tmp_path, "2026-11-06", rows=bad, status="suspect")

    writer = FakeWriter()
    code = load.run(path, commit=True, writer=writer)

    assert code == 0
    assert writer.tables("upsert") == []
    assert writer.tables("insert") == [load.RUNS_TABLE]
    run_row = writer.payloads("insert", load.RUNS_TABLE)[0]
    assert run_row["trade_date"] == "2026-11-06"
    assert run_row["status"] == status
    assert run_row["http_status"] == http_status
    assert run_row["row_count"] == len(json.loads(path.read_text(encoding="utf-8"))["rows"])
    assert run_row["rows_rejected"] == (1 if status == "suspect" else 0)
    assert run_row["source"] == "nepse-data-api"
    assert expected_error in run_row["error"]


def test_ok_commit_writes_in_order(tmp_path):
    path = write_raw(tmp_path, "2026-11-06")
    writer = FakeWriter()

    assert load.run(path, commit=True, writer=writer) == 0

    order = [(c[0], c[1]) for c in writer.calls]
    assert order == [
        ("upsert", load.INSTRUMENTS_TABLE),
        ("upsert", load.PRICES_TABLE),
        ("insert", load.RUNS_TABLE),
    ]
    assert writer.calls[0][2] == "symbol"
    assert writer.calls[1][2] == "symbol,trade_date"


def test_batching_splits_1200_rows(tmp_path):
    path = write_raw(tmp_path, "2026-11-06", rows=make_rows(1200))
    writer = FakeWriter()

    assert load.run(path, commit=True, writer=writer) == 0

    price_batches = [len(c[3]) for c in writer.calls if c[0] == "upsert" and c[1] == load.PRICES_TABLE]
    instrument_batches = [len(c[3]) for c in writer.calls if c[0] == "upsert" and c[1] == load.INSTRUMENTS_TABLE]
    assert price_batches == [500, 500, 200]
    assert instrument_batches == [500, 500, 200]
    assert max(max(price_batches), max(instrument_batches)) <= load.BATCH_SIZE


def test_idempotent_re_run_builds_identical_payloads(tmp_path):
    path = write_raw(tmp_path, "2026-11-06")

    first, second = FakeWriter(), FakeWriter()
    assert load.run(path, commit=True, writer=first) == 0
    assert load.run(path, commit=True, writer=second) == 0

    assert first.calls == second.calls


def test_wrong_source_is_rejected(tmp_path):
    path = write_raw(tmp_path, "2026-11-06", source="some-other-source")

    with pytest.raises(load.LoadError, match="meta.source"):
        load.run(path, commit=True, writer=FakeWriter())


def test_filename_and_requested_date_mismatch_is_rejected(tmp_path):
    path = write_raw(tmp_path, "2026-11-06", rows=make_rows(business_date="2026-11-06"))
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["meta"]["requested_date"] = "2026-11-05"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(load.LoadError, match="does not match filename date"):
        load.run(path, commit=True, writer=FakeWriter())


def test_tampered_status_is_rejected(tmp_path):
    rows = make_rows()
    path = write_raw(tmp_path, "2026-11-06", rows=rows)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["meta"]["status"] = "suspect"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(load.LoadError, match="disagrees with re-validation"):
        load.run(path, commit=True, writer=FakeWriter())


def test_missing_env_vars_fail_without_printing_values(tmp_path, capsys):
    path = write_raw(tmp_path, "2026-11-06")

    assert load.main(["--file", str(path), "--commit"]) == 1

    captured = capsys.readouterr()
    message = captured.err
    assert "SUPABASE_URL" in message
    assert "SUPABASE_SERVICE_ROLE_KEY" in message
    assert "secret" not in message.lower()


def test_env_present_builds_writer(tmp_path, monkeypatch):
    writer = load.writer_from_env({"SUPABASE_URL": "https://example.supabase.co", "SUPABASE_SERVICE_ROLE_KEY": "k"})
    assert isinstance(writer, load.PostgrestWriter)
    assert writer.base_url == "https://example.supabase.co"

    # a missing key is named, and nothing is printed
    with pytest.raises(load.LoadError) as excinfo:
        load.writer_from_env({"SUPABASE_URL": "https://example.supabase.co"})
    assert "SUPABASE_SERVICE_ROLE_KEY" in str(excinfo.value)


def test_dry_run_needs_no_env_and_writes_nothing(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    path = write_raw(tmp_path, "2026-11-06")

    assert load.main(["--file", str(path)]) == 0

    out = json.loads(capsys.readouterr().out)
    assert out["dry_run"] is True
    assert out["daily_prices"] == 210
    assert out["writes_price_rows"] is True


def test_load_has_no_fetch_side_imports_by_source():
    source = Path(load.__file__).read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            imported.add(module)
            imported.update(f"{module}.{alias.name}" for alias in node.names)

    for forbidden in FORBIDDEN_MODULES:
        assert not any(
            name == forbidden or name.startswith(forbidden + ".") for name in imported
        ), f"{forbidden} imported by collector/load.py"
    assert not any(alias.startswith("nepse_data_api") for alias in imported)


def test_load_does_not_pull_fetch_modules_into_sys_modules():
    script = (
        "import sys, collector.load; "
        "print(','.join(sorted(m for m in sys.modules if m.split('.')[0] in "
        "('nepse_data_api',) or m in ('collector.nepse_client', 'collector.fetch'))))"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == ""
