"""Offline tests for collector.backfill. Every fetch is a fake; nothing is live."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from collector import backfill


class FakeFetch:
    """Stands in for ``collector.fetch.run`` and counts its own requests."""

    def __init__(
        self,
        codes: dict[str, int] | None = None,
        default: int = 0,
        per_call: int = 3,
        rejected: dict[str, list[dict]] | None = None,
    ):
        self.codes = codes or {}
        self.default = default
        self.per_call = per_call
        self.rejected = rejected or {}
        self.requests = 0
        self.calls: list[tuple[dt.date, bool]] = []

    def __call__(self, date, *, dry_run=False, raw_dir=None, quiet=False, on_meta=None):
        self.calls.append((date, dry_run))
        self.requests += self.per_call
        if on_meta is not None:
            on_meta({"rejected": self.rejected.get(date.isoformat(), [])})
        return self.codes.get(date.isoformat(), self.default)

    @property
    def dates(self) -> list[str]:
        return [d.isoformat() for d, _ in self.calls]

    @property
    def counter(self):
        return lambda: self.requests


def write_ok_file(raw_dir, date: str) -> None:
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{date}.json").write_text(
        json.dumps({"meta": {"status": "ok", "requested_date": date}, "rows": []}),
        encoding="utf-8",
    )


def test_existing_ok_files_are_skipped(tmp_path):
    write_ok_file(tmp_path, "2026-11-05")
    fake = FakeFetch()

    result = backfill.walk(
        3,
        end=dt.date(2026, 11, 6),
        raw_dir=tmp_path,
        fetch_one=fake,
        request_counter=fake.counter,
    )

    assert fake.dates == ["2026-11-06", "2026-11-04"]
    assert result.skipped == ["2026-11-05"]
    assert result.fetched_ok == ["2026-11-04", "2026-11-06"]
    assert result.earliest_ok == "2026-11-04"
    assert result.latest_ok == "2026-11-06"
    assert result.requests == 6


def test_stops_after_three_consecutive_hard_errors_and_records_the_date(tmp_path):
    fake = FakeFetch(default=1)

    result = backfill.walk(
        10, end=dt.date(2026, 11, 6), raw_dir=tmp_path, fetch_one=fake,
        request_counter=fake.counter,
    )

    assert fake.dates == ["2026-11-06", "2026-11-05", "2026-11-04"]
    assert result.error == ["2026-11-06", "2026-11-05", "2026-11-04"]
    assert result.stop_reason == "3 consecutive hard errors"
    assert result.stop_date == "2026-11-04"
    assert result.earliest_ok is None


def test_continues_over_empty_weekdays_but_stops_after_fifteen(tmp_path):
    fake = FakeFetch(default=2)

    result = backfill.walk(
        40, end=dt.date(2026, 11, 6), raw_dir=tmp_path, fetch_one=fake,
        request_counter=fake.counter,
    )

    assert len(fake.calls) == 15
    assert result.stop_reason == "15 consecutive empty weekdays"
    assert len(result.empty) == 15
    assert result.error == []
    assert "market closed" not in json.dumps(result.to_summary()).lower()


def test_never_fetches_saturdays_or_sundays(tmp_path):
    fake = FakeFetch()

    backfill.walk(
        3, end=dt.date(2026, 11, 8), raw_dir=tmp_path, fetch_one=fake,
        request_counter=fake.counter,
    )

    assert fake.dates == ["2026-11-06", "2026-11-05", "2026-11-04"]
    assert all(day.weekday() < 5 for day, _ in fake.calls)


def test_summary_counts_are_correct(tmp_path, capsys):
    fake = FakeFetch(
        {
            "2026-11-06": 0,
            "2026-11-05": 2,
            "2026-11-04": 3,
            "2026-11-03": 1,
            "2026-11-02": 1,
            "2026-10-30": 1,
        }
    )
    result = backfill.walk(
        10, end=dt.date(2026, 11, 6), raw_dir=tmp_path, fetch_one=fake,
        request_counter=fake.counter,
    )

    summary = result.to_summary()
    assert fake.dates == [
        "2026-11-06", "2026-11-05", "2026-11-04", "2026-11-03", "2026-11-02", "2026-10-30",
    ]
    assert summary["fetched_ok"] == 1
    assert summary["empty"] == 1
    assert summary["suspect"] == 1
    assert summary["error"] == 3
    assert summary["skipped"] == 0
    assert summary["suspect_dates"] == ["2026-11-04"]
    assert summary["earliest_ok_date"] == "2026-11-06"
    assert summary["latest_ok_date"] == "2026-11-06"
    assert summary["stop_reason"] == "3 consecutive hard errors"
    assert summary["stop_date"] == "2026-10-30"
    assert summary["http_requests"] == 18


def test_dry_run_writes_nothing(tmp_path):
    fake = FakeFetch()

    backfill.walk(
        2, end=dt.date(2026, 11, 6), dry_run=True, raw_dir=tmp_path,
        fetch_one=fake, request_counter=fake.counter,
    )

    assert all(dry_run is True for _, dry_run in fake.calls)
    assert list(tmp_path.iterdir()) == []


def test_ok_day_lists_its_tolerated_rejected_symbols(tmp_path):
    fake = FakeFetch(
        codes={"2026-11-06": 0},
        default=2,
        rejected={"2026-11-06": [{"symbol": "DEB001", "reasons": ["high 500 / low 500"]}]},
    )

    result = backfill.walk(
        1, end=dt.date(2026, 11, 6), dry_run=True, raw_dir=tmp_path,
        fetch_one=fake, request_counter=fake.counter,
    )

    assert result.rejected_symbols == {"2026-11-06": ["DEB001"]}
    assert result.to_summary()["rejected_symbols"] == {"2026-11-06": ["DEB001"]}


def test_summary_prints_rejected_symbols(monkeypatch, capsys):
    captured = backfill.WalkResult(fetched_ok=["2026-11-06"])
    captured.rejected_symbols = {"2026-11-06": ["DEB001"]}
    monkeypatch.setattr(backfill, "walk", lambda *args, **kwargs: captured)

    assert backfill.run(1) == 0
    assert "DEB001" in capsys.readouterr().out


def test_skipped_ok_file_reports_its_rejected_symbols(tmp_path):
    raw_dir = tmp_path
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / "2026-11-05.json").write_text(
        json.dumps(
            {
                "meta": {
                    "status": "ok",
                    "requested_date": "2026-11-05",
                    "rejected": [{"symbol": "DEB002", "reasons": ["high 500 / low 500"]}],
                },
                "rows": [],
            }
        ),
        encoding="utf-8",
    )
    fake = FakeFetch()

    result = backfill.walk(
        1, end=dt.date(2026, 11, 5), raw_dir=raw_dir, fetch_one=fake,
        request_counter=fake.counter,
    )

    assert result.skipped == ["2026-11-05"]
    assert result.rejected_symbols == {"2026-11-05": ["DEB002"]}


def test_refuses_more_than_sixty_days():
    with pytest.raises(SystemExit):
        backfill.main(["--days", "61"])

    with pytest.raises(ValueError):
        backfill.run(61)


def test_sixty_days_is_accepted(monkeypatch, capsys):
    seen = {}

    def fake_run(days, *, end=None, dry_run=False, raw_dir=None):
        seen["days"] = days
        return 0

    monkeypatch.setattr(backfill, "run", fake_run)
    assert backfill.main(["--days", "60"]) == 0
    assert seen["days"] == 60


@pytest.mark.parametrize(
    "now, expected",
    [
        (dt.datetime(2026, 11, 6, 15, 59), dt.date(2026, 11, 5)),  # Friday before 16:00
        (dt.datetime(2026, 11, 6, 16, 0), dt.date(2026, 11, 6)),  # Friday at 16:00
        (dt.datetime(2026, 11, 7, 12, 0), dt.date(2026, 11, 6)),  # Saturday
        (dt.datetime(2026, 11, 9, 9, 0), dt.date(2026, 11, 6)),  # Monday morning
    ],
)
def test_latest_completed_weekday_in_nepal_time(now, expected):
    assert backfill.latest_completed_weekday(now.replace(tzinfo=backfill.NEPAL_TZ)) == expected
