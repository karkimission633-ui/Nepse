"""Offline tests for collector.load. No network, no database: the writer is faked."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest
import requests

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


class FailingWriter(FakeWriter):
    """Fails the upsert for one table only."""

    def __init__(self, fail_table):
        super().__init__()
        self.fail_table = fail_table

    def upsert(self, table, rows, conflict):
        if table == self.fail_table:
            raise RuntimeError(f"{table} boom")
        super().upsert(table, rows, conflict)


class FailingRunInsertWriter(FailingWriter):
    """Fails the price upsert, and also fails the best-effort error run row."""

    def __init__(self):
        super().__init__(load.PRICES_TABLE)

    def insert(self, table, rows):
        self.calls.append(("insert", table, None, [dict(r) for r in rows]))
        raise RuntimeError("run insert boom")


class RunInsertFailingWriter(FakeWriter):
    """Writes the price rows, then fails the final collector_runs insert."""

    def insert(self, table, rows):
        self.calls.append(("insert", table, None, [dict(r) for r in rows]))
        raise RuntimeError("body SECRET123 from the server")


class FakeResponse:
    def __init__(self, status_code: int, body: str = "") -> None:
        self.status_code = status_code
        self.text = body


class FakeSession:
    """Stands in for requests.Session: answers from a scripted list of results."""

    def __init__(self, results):
        self.results = list(results)
        self.headers: dict[str, str] = {}
        self.calls: list[tuple[str, dict]] = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def make_writer(session):
    return load.PostgrestWriter("https://example.supabase.co", "service-key", session=session)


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


def debenture_row(row: dict) -> dict:
    """Make one row fail high_low_bounds only (open = high = low, other close)."""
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


def test_load_builds_payloads_from_accepted_rows_only(tmp_path):
    rows = make_rows(350)
    rows[7] = debenture_row(rows[7])  # SYM007
    path = write_raw(tmp_path, "2026-11-06", rows=rows)
    writer = FakeWriter()

    assert load.run(path, commit=True, writer=writer) == 0

    prices = writer.payloads("upsert", load.PRICES_TABLE)
    instruments = writer.payloads("upsert", load.INSTRUMENTS_TABLE)
    assert len(prices) == 349
    assert "SYM007" not in [row["symbol"] for row in prices]
    assert "SYM007" not in [row["symbol"] for row in instruments]

    run_row = writer.payloads("insert", load.RUNS_TABLE)[0]
    assert run_row["status"] == "ok"
    assert run_row["row_count"] == 350  # total rows, not accepted rows
    assert run_row["rows_rejected"] == 1


def test_dry_run_summary_shows_accepted_and_rejected(tmp_path, capsys):
    rows = make_rows(350)
    rows[7] = debenture_row(rows[7])
    path = write_raw(tmp_path, "2026-11-06", rows=rows)

    assert load.main(["--file", str(path)]) == 0

    out = json.loads(capsys.readouterr().out)
    assert out["row_count"] == 350
    assert out["accepted_rows"] == 349
    assert out["rejected_rows"] == 1
    assert out["rejected_symbols"] == ["SYM007"]


def test_stale_suspect_status_is_still_refused(tmp_path):
    # A file written before the tolerance rule says "suspect" although the
    # current rules accept the day; the loader must not load it silently.
    rows = make_rows(350)
    rows[7] = debenture_row(rows[7])
    path = write_raw(tmp_path, "2026-11-06", rows=rows, status="suspect")

    with pytest.raises(load.LoadError, match="disagrees with re-validation"):
        load.run(path, commit=True, writer=FakeWriter())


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
        ("suspect", 200, "fetch status=suspect http_status=200"),
        ("empty", 200, "fetch status=empty http_status=200"),
        ("error", 500, "fetch status=error http_status=500"),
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


def test_http_302_file_loads_no_prices(tmp_path):
    path = write_raw(tmp_path, "2026-11-06", status="error", http_status=302)
    writer = FakeWriter()

    assert load.run(path, commit=True, writer=writer) == 0

    assert writer.tables("upsert") == []
    run_row = writer.payloads("insert", load.RUNS_TABLE)[0]
    assert run_row["status"] == "error"
    assert run_row["http_status"] == 302
    assert run_row["error"] == "fetch status=error http_status=302"


def test_meta_error_text_is_never_persisted(tmp_path):
    path = write_raw(
        tmp_path,
        "2026-11-06",
        rows=[],
        status="error",
        http_status=500,
        error="SECRET123 upstream said apikey=SECRETKEY",
    )
    writer = FakeWriter()

    assert load.run(path, commit=True, writer=writer) == 0

    run_row = writer.payloads("insert", load.RUNS_TABLE)[0]
    assert run_row["error"] == "fetch status=error http_status=500"
    assert "SECRET123" not in json.dumps(writer.calls)
    assert "SECRETKEY" not in json.dumps(writer.calls)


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


def test_file_just_over_the_size_limit_is_refused_without_parsing(tmp_path):
    path = tmp_path / "2026-11-06.json"
    path.write_bytes(b"x" * (load.MAX_FILE_BYTES + 1))

    with pytest.raises(load.LoadError) as excinfo:
        load.run(path, commit=False)

    message = str(excinfo.value)
    assert "5 MiB" in message
    assert "cannot read" not in message, "the file must be refused before the JSON is parsed"


def test_file_just_under_the_size_limit_is_accepted(tmp_path):
    path = write_raw(tmp_path, "2026-11-06")
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["padding"] = ""
    size_without_padding = len(json.dumps(payload).encode("utf-8"))
    payload["padding"] = "x" * (load.MAX_FILE_BYTES - 1 - size_without_padding)
    path.write_text(json.dumps(payload), encoding="utf-8")

    assert path.stat().st_size == load.MAX_FILE_BYTES - 1
    assert load.run(path, commit=False) == 0


def test_failed_run_row_insert_raises_load_error_without_body_text(tmp_path):
    path = write_raw(tmp_path, "2026-11-06")
    writer = RunInsertFailingWriter()

    with pytest.raises(load.LoadError) as excinfo:
        load.run(path, commit=True, writer=writer)

    message = str(excinfo.value)
    assert message == "load failed at run-row"
    assert "SECRET123" not in message
    assert writer.tables("upsert") == [load.INSTRUMENTS_TABLE, load.PRICES_TABLE]
    assert writer.tables("insert") == [load.RUNS_TABLE], "no second insert attempt"


def test_chunking_at_zero_one_and_a_thousand_rows():
    assert load.chunked([], 1000) == []
    assert [len(batch) for batch in load.chunked(make_rows(1), 1000)] == [1]
    assert [len(batch) for batch in load.chunked(make_rows(1000), 1000)] == [1000]
    assert [len(batch) for batch in load.chunked(make_rows(1001), 1000)] == [1000, 1]
    assert load.BATCH_SIZE == 1000


def test_more_than_1000_rows_is_refused_with_nothing_written(tmp_path):
    path = write_raw(tmp_path, "2026-11-06", rows=make_rows(1001))
    writer = FakeWriter()

    with pytest.raises(load.LoadError, match="1000"):
        load.run(path, commit=True, writer=writer)

    assert writer.calls == []


def test_failure_at_prices_records_error_run_row(tmp_path):
    path = write_raw(tmp_path, "2026-11-06")
    writer = FailingWriter(load.PRICES_TABLE)

    with pytest.raises(RuntimeError, match="daily_prices boom"):
        load.run(path, commit=True, writer=writer)

    assert writer.tables("upsert") == [load.INSTRUMENTS_TABLE]
    run_rows = writer.payloads("insert", load.RUNS_TABLE)
    assert len(run_rows) == 1
    assert run_rows[0]["status"] == "error"
    assert run_rows[0]["error"] == "load failed at prices"
    assert run_rows[0]["trade_date"] == "2026-11-06"


def test_failed_error_run_insert_still_raises_the_original_error(tmp_path):
    path = write_raw(tmp_path, "2026-11-06")
    writer = FailingRunInsertWriter()

    with pytest.raises(RuntimeError, match="daily_prices boom"):
        load.run(path, commit=True, writer=writer)

    assert writer.tables("insert") == [load.RUNS_TABLE]


def test_payload_is_deterministic_across_runs(tmp_path):
    """Database-level idempotency is verified manually in the first real run."""
    path = write_raw(tmp_path, "2026-11-06")

    first, second = FakeWriter(), FakeWriter()
    assert load.run(path, commit=True, writer=first) == 0
    assert load.run(path, commit=True, writer=second) == 0

    assert first.calls == second.calls


def test_wrong_source_is_rejected(tmp_path):
    path = write_raw(tmp_path, "2026-11-06", source="some-other-source")

    with pytest.raises(load.LoadError, match="meta.source"):
        load.run(path, commit=True, writer=FakeWriter())


def test_non_json_suffix_is_rejected(tmp_path):
    path = write_raw(tmp_path, "2026-11-06")
    txt_path = path.with_suffix(".txt")
    path.rename(txt_path)

    with pytest.raises(load.LoadError, match=r"\.json"):
        load.run(txt_path, commit=True, writer=FakeWriter())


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


@pytest.mark.parametrize("url", ["http://localhost:54321", "http://127.0.0.1:54321"])
def test_local_http_url_is_allowed(url):
    writer = load.writer_from_env({"SUPABASE_URL": url, "SUPABASE_SERVICE_ROLE_KEY": "k"})
    assert isinstance(writer, load.PostgrestWriter)


@pytest.mark.parametrize(
    "url",
    [
        "http://db.example.com",
        "http://localhost.evil.example",
        "ftp://db.example.com",
        "db.example.com",
    ],
)
def test_non_https_non_local_url_is_rejected_without_leaking_it(url):
    with pytest.raises(load.LoadError) as excinfo:
        load.writer_from_env({"SUPABASE_URL": url, "SUPABASE_SERVICE_ROLE_KEY": "k"})

    message = str(excinfo.value)
    assert load.SUPABASE_URL_VAR in message
    assert url not in message
    assert "db.example.com" not in message
    assert "localhost.evil" not in message


def test_error_message_has_only_table_and_status(tmp_path):
    session = FakeSession([FakeResponse(400, '{"message":"SECRET123"}')])
    writer = make_writer(session)

    with pytest.raises(load.LoadError) as excinfo:
        writer.upsert(load.PRICES_TABLE, [{"symbol": "SYM000"}], "symbol,trade_date")

    message = str(excinfo.value)
    assert message == "daily_prices: HTTP 400"
    assert "SECRET123" not in message


def test_request_exception_is_wrapped_with_class_name_only():
    session = FakeSession([requests.ConnectionError("apikey=SECRETKEY123 boom")])
    writer = make_writer(session)

    with pytest.raises(load.LoadError) as excinfo:
        writer.insert(load.RUNS_TABLE, [{"status": "ok"}])

    message = str(excinfo.value)
    assert message == "collector_runs: ConnectionError"
    assert "SECRETKEY123" not in message


def test_redirect_response_raises_and_no_further_request_is_made():
    session = FakeSession([FakeResponse(302)])
    writer = make_writer(session)

    with pytest.raises(load.LoadError, match="HTTP 302"):
        writer.upsert(load.INSTRUMENTS_TABLE, [{"symbol": "SYM000"}], "symbol")

    assert len(session.calls) == 1
    _, kwargs = session.calls[0]
    assert kwargs["allow_redirects"] is False


def test_every_request_disables_redirects(tmp_path):
    path = write_raw(tmp_path, "2026-11-06")
    session = FakeSession([FakeResponse(201), FakeResponse(201), FakeResponse(201)])

    assert load.run(path, commit=True, writer=make_writer(session)) == 0

    assert len(session.calls) == 3
    assert all(kwargs["allow_redirects"] is False for _, kwargs in session.calls)


def test_main_catches_unexpected_errors_without_a_traceback(tmp_path, monkeypatch, capsys):
    path = write_raw(tmp_path, "2026-11-06")

    def boom(*args, **kwargs):
        raise RuntimeError("SECRET123 apikey=SECRETKEY")

    monkeypatch.setattr(load, "run", boom)

    assert load.main(["--file", str(path), "--commit"]) == 1

    captured = capsys.readouterr()
    printed = captured.out + captured.err
    assert "SECRET123" not in printed
    assert "SECRETKEY" not in printed
    assert "Traceback" not in printed
    assert "RuntimeError" in printed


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


def write_ok(tmp_path, date: str) -> Path:
    """A valid ok file whose rows carry their own businessDate."""
    return write_raw(tmp_path, date, rows=make_rows(business_date=date))


def test_dir_processes_files_in_date_order(tmp_path):
    # written out of order on purpose
    write_ok(tmp_path, "2026-11-06")
    write_ok(tmp_path, "2026-11-02")
    write_ok(tmp_path, "2026-11-04")
    writer = FakeWriter()

    code = load.run_dir(tmp_path, commit=True, writer=writer)

    assert code == 0
    trade_dates = [
        row["trade_date"]
        for call in writer.calls
        if call[0] == "upsert" and call[1] == load.PRICES_TABLE
        for row in call[3]
    ]
    first_seen = list(dict.fromkeys(trade_dates))
    assert first_seen == ["2026-11-02", "2026-11-04", "2026-11-06"]


def test_dir_stops_at_the_first_failure_and_reports_it(tmp_path, capsys):
    write_ok(tmp_path, "2026-11-03")
    write_raw(tmp_path, "2026-11-04", source="not-our-source")
    write_ok(tmp_path, "2026-11-06")
    writer = FakeWriter()

    code = load.run_dir(tmp_path, commit=True, writer=writer)

    assert code == 1
    summary = json.loads(capsys.readouterr().out)
    assert summary["files_loaded"] == 1
    assert summary["files_failed"] == 1
    assert summary["failed_file"] == "2026-11-04.json"
    assert summary["last_date"] == "2026-11-04"
    assert "2026-11-06" not in [
        row["trade_date"]
        for c in writer.calls
        if c[0] == "upsert" and c[1] == load.PRICES_TABLE
        for row in c[3]
    ]


def test_dir_dry_run_writes_nothing_and_counts_non_ok_files_as_skipped(tmp_path, capsys):
    write_ok(tmp_path, "2026-11-05")
    write_raw(tmp_path, "2026-11-06", rows=[], status="empty")
    writer = FakeWriter()

    code = load.run_dir(tmp_path, commit=False, writer=writer)

    assert code == 0
    assert writer.calls == []
    summary = json.loads(capsys.readouterr().out)
    assert summary["dry_run"] is True
    assert summary["files_loaded"] == 1
    assert summary["files_skipped"] == 1
    assert summary["files_failed"] == 0


def test_dir_dry_run_lists_tolerated_rejected_symbols(tmp_path, capsys):
    rows = make_rows(350)
    rows[7] = debenture_row(rows[7])
    write_raw(tmp_path, "2026-11-06", rows=rows)

    assert load.run_dir(tmp_path, commit=False, writer=FakeWriter()) == 0

    summary = json.loads(capsys.readouterr().out)
    assert summary["rejected_symbols"] == {"2026-11-06": ["SYM007"]}


def test_dir_ignores_non_dated_json_files(tmp_path, capsys):
    write_ok(tmp_path, "2026-11-06")
    (tmp_path / "notes.json").write_text("{}", encoding="utf-8")

    assert load.run_dir(tmp_path, commit=False, writer=FakeWriter()) == 0
    assert json.loads(capsys.readouterr().out)["files_loaded"] == 1


def test_dir_commit_without_env_fails_before_any_write(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    write_ok(tmp_path, "2026-11-06")

    assert load.main(["--dir", str(tmp_path), "--commit"]) == 1
    assert "SUPABASE_URL" in capsys.readouterr().err


def test_cli_requires_exactly_one_source():
    with pytest.raises(SystemExit):
        load.main([])
    with pytest.raises(SystemExit):
        load.main(["--file", "a.json", "--dir", "data"])
