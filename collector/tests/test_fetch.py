"""Offline tests for collector.fetch. The network is mocked; nothing is live."""

from __future__ import annotations

import json

from collector import fetch


def _valid_rows(count: int = 210, business_date: str = "2026-11-06"):
    return [
        {
            "symbol": f"SYM{i:03d}",
            "businessDate": business_date,
            "openPrice": 100.0 + i,
            "highPrice": 106.0 + i,
            "lowPrice": 99.0 + i,
            "closePrice": 104.0 + i,
            "totalTradedQuantity": 1000 + i,
            "previousClose": 100.0 + i,
        }
        for i in range(count)
    ]


def _patch_fetch_day(monkeypatch, rows, status):
    monkeypatch.setattr(fetch, "fetch_day", lambda date: (rows, status, "1.0.0.4"))


def test_ok_writes_json_and_exits_zero(monkeypatch, tmp_path):
    rows = _valid_rows()
    _patch_fetch_day(monkeypatch, rows, 200)

    code = fetch.run("2026-11-06", raw_dir=tmp_path)

    assert code == 0
    written = json.loads((tmp_path / "2026-11-06.json").read_text(encoding="utf-8"))
    meta = written["meta"]
    assert written["rows"] == rows
    assert meta["source"] == "nepse-data-api"
    assert meta["library_version"] == "1.0.0.4"
    assert meta["requested_date"] == "2026-11-06"
    assert meta["http_status"] == 200
    assert meta["row_count"] == len(rows)
    assert meta["status"] == "ok"
    assert meta["rejected_count"] == 0
    assert meta["fetched_at"].endswith("+00:00")
    assert set(meta["per_rule_counts"]) == {
        "business_date",
        "ohlc_present_positive",
        "high_low_bounds",
        "volume",
        "duplicate_symbol",
        "row_count_min",
        "row_count_drop",
    }


def test_dry_run_writes_nothing(monkeypatch, tmp_path):
    _patch_fetch_day(monkeypatch, _valid_rows(), 200)

    code = fetch.run("2026-11-06", dry_run=True, raw_dir=tmp_path)

    assert code == 0
    assert list(tmp_path.iterdir()) == []


def test_empty_day_exits_two_and_still_writes_meta(monkeypatch, tmp_path):
    _patch_fetch_day(monkeypatch, [], 200)

    code = fetch.run("2026-11-01", raw_dir=tmp_path)

    assert code == 2
    written = json.loads((tmp_path / "2026-11-01.json").read_text(encoding="utf-8"))
    assert written["rows"] == []
    assert written["meta"]["status"] == "empty"
    assert written["meta"]["row_count"] == 0
    assert written["meta"]["http_status"] == 200


def test_error_day_exits_one_and_records_status(monkeypatch, tmp_path):
    _patch_fetch_day(monkeypatch, [], 500)

    code = fetch.run("2025-11-05", raw_dir=tmp_path)

    assert code == 1
    written = json.loads((tmp_path / "2025-11-05.json").read_text(encoding="utf-8"))
    assert written["meta"]["status"] == "error"
    assert written["meta"]["http_status"] == 500


def test_previous_count_triggers_drop_rule(monkeypatch, tmp_path):
    _patch_fetch_day(monkeypatch, _valid_rows(200), 200)

    code = fetch.run("2026-11-06", previous_count=400, raw_dir=tmp_path)

    assert code == 3
    written = json.loads((tmp_path / "2026-11-06.json").read_text(encoding="utf-8"))
    assert written["meta"]["status"] == "suspect"
    assert written["meta"]["per_rule_counts"]["row_count_drop"] == 1


def test_main_parses_arguments_and_uses_exit_code(monkeypatch, tmp_path):
    _patch_fetch_day(monkeypatch, _valid_rows(), 200)
    monkeypatch.setattr(fetch, "DEFAULT_RAW_DIR", tmp_path)

    assert fetch.main(["--date", "2026-11-06"]) == 0
    assert (tmp_path / "2026-11-06.json").exists()


def test_quiet_suppresses_per_day_output(monkeypatch, tmp_path, capsys):
    _patch_fetch_day(monkeypatch, _valid_rows(), 200)

    code = fetch.run("2026-11-06", raw_dir=tmp_path, quiet=True)

    assert code == 0
    assert capsys.readouterr().out == ""
    assert (tmp_path / "2026-11-06.json").exists()


def test_tolerated_high_low_row_keeps_all_rows_and_lists_it(monkeypatch, tmp_path, capsys):
    rows = _valid_rows(350)
    rows[7].update(
        {
            "openPrice": 500.0,
            "highPrice": 500.0,
            "lowPrice": 500.0,
            "closePrice": 495.0,
            "totalTradedQuantity": 5,
        }
    )
    _patch_fetch_day(monkeypatch, rows, 200)

    code = fetch.run("2026-11-06", raw_dir=tmp_path)

    assert code == 0
    written = json.loads((tmp_path / "2026-11-06.json").read_text(encoding="utf-8"))
    meta = written["meta"]
    assert written["rows"] == rows, "the JSON keeps every row"
    assert meta["status"] == "ok"
    assert meta["rejected_count"] == 1
    assert len(meta["rejected"]) == 1
    assert set(meta["rejected"][0]) == {"symbol", "reasons"}
    assert meta["rejected"][0]["symbol"] == "SYM007"
    assert any(reason.startswith("high ") for reason in meta["rejected"][0]["reasons"])
    assert "SYM007" in capsys.readouterr().out
