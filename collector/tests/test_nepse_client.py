"""Offline tests for collector.nepse_client. No network: a fake transport adapter."""

from __future__ import annotations

import json

import pytest
import requests
from requests.adapters import HTTPAdapter
from requests.models import Response

from collector import nepse_client


def _row(symbol: str, business_date: str = "2026-11-06") -> dict:
    return {
        "symbol": symbol,
        "businessDate": business_date,
        "openPrice": 100.0,
        "highPrice": 105.0,
        "lowPrice": 99.0,
        "closePrice": 104.0,
        "totalTradedQuantity": 1200,
        "previousClose": 100.0,
    }


def _response(status: int, payload: dict) -> Response:
    response = Response()
    response.status_code = status
    response._content = json.dumps(payload).encode("utf-8")
    response.headers["Content-Type"] = "application/json"
    response.url = "https://www.nepalstock.com.np/api/nots/nepse-data/today-price"
    return response


class FakeAdapter(HTTPAdapter):
    """Serves canned responses (or raises canned exceptions) and counts sends."""

    def __init__(self, items):
        super().__init__()
        self.items = list(items)
        self.sent: list[str] = []

    def send(self, request, **kwargs):
        self.sent.append(request.url)
        item = self.items.pop(0) if len(self.items) > 1 else self.items[0]
        if isinstance(item, Exception):
            raise item
        return _response(*item)


class FakeNepse:
    """Mimics the library: swallows every error and returns []."""

    def __init__(self, adapter: FakeAdapter, base_url: str = "https://www.nepalstock.com.np"):
        self.base_url = base_url
        self.session = requests.Session()
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self.adapter = adapter

    def get_today_price(self, size=500, date=None, use_cache=True):
        url = f"{self.base_url}/api/nots/nepse-data/today-price?size={size}&businessDate={date}"
        try:
            response = self.session.post(url, json={"id": 1})
            response.raise_for_status()
            data = response.json()
            return data.get("content", []) if isinstance(data, dict) else data
        except Exception:
            return []


@pytest.fixture(autouse=True)
def fast_and_offline(monkeypatch):
    monkeypatch.setattr(nepse_client, "MIN_REQUEST_INTERVAL_SECONDS", 0.0)
    monkeypatch.setattr(nepse_client, "RETRY_BACKOFF_SECONDS", 0.0)


def _install(monkeypatch, items, base_url: str = "https://www.nepalstock.com.np") -> FakeAdapter:
    adapter = FakeAdapter(items)
    monkeypatch.setattr(nepse_client, "_build_client", lambda: FakeNepse(adapter, base_url))
    return adapter


def test_success_returns_rows_and_status(monkeypatch):
    rows = [_row("NABIL"), _row("SBL")]
    adapter = _install(monkeypatch, [(200, {"content": rows})])

    got_rows, status, version = nepse_client.fetch_day("2026-11-06")

    assert got_rows == rows
    assert status == 200
    assert version == "1.0.0.4"
    assert len(adapter.sent) == 1
    # the dated call is what we send
    assert "businessDate=2026-11-06" in adapter.sent[0]


def test_http_500_retries_once_then_fails(monkeypatch):
    adapter = _install(monkeypatch, [(500, {"error": "boom"}), (500, {"error": "boom"})])

    rows, status, version = nepse_client.fetch_day("2026-11-06")

    assert rows == []
    assert status == 500
    assert version == "1.0.0.4"
    assert len(adapter.sent) == 2, "one retry means exactly two requests"


def test_http_500_then_success_uses_the_retry(monkeypatch):
    rows = [_row("NABIL")]
    adapter = _install(monkeypatch, [(500, {}), (200, {"content": rows})])

    got_rows, status, _ = nepse_client.fetch_day("2026-11-06")

    assert got_rows == rows
    assert status == 200
    assert len(adapter.sent) == 2


def test_timeout_retries_once_then_reports_no_status(monkeypatch):
    adapter = _install(monkeypatch, [requests.Timeout("read timed out")])

    rows, status, _ = nepse_client.fetch_day("2026-11-06")

    assert rows == []
    assert status is None
    assert len(adapter.sent) == 2


def test_client_error_is_not_retried(monkeypatch):
    adapter = _install(monkeypatch, [(401, {"error": "unauthorized"})])

    rows, status, _ = nepse_client.fetch_day("2026-11-06")

    assert rows == []
    assert status == 401
    assert len(adapter.sent) == 1


def test_session_request_is_restored_after_fetch(monkeypatch):
    original = requests.Session.request
    _install(monkeypatch, [(200, {"content": [_row("NABIL")]})])

    nepse_client.fetch_day("2026-11-06")

    assert requests.Session.request is original


@pytest.mark.parametrize(
    "base_url",
    ["https://evil.example.com", "http://www.nepalstock.com.np"],
)
def test_other_host_or_plain_http_is_refused_and_never_sent(monkeypatch, base_url):
    adapter = _install(monkeypatch, [(200, {"content": [_row("NABIL")]})], base_url=base_url)

    rows, status, _ = nepse_client.fetch_day("2026-11-06")

    assert rows == []
    assert status == nepse_client.BLOCKED_HTTP_STATUS
    assert adapter.sent == [], "a request to another host must never leave the process"


def test_exception_message_never_reaches_state_or_output(monkeypatch, capsys):
    states: list = []
    base_state = nepse_client._FetchState

    class RecordingState(base_state):  # type: ignore[misc, valid-type]
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            states.append(self)

    monkeypatch.setattr(nepse_client, "_FetchState", RecordingState)
    _install(monkeypatch, [requests.ReadTimeout("SECRET123 read timed out")])

    rows, status, _ = nepse_client.fetch_day("2026-11-06")

    printed = capsys.readouterr()
    assert rows == []
    assert "SECRET123" not in printed.out + printed.err
    assert states, "fetch_day must create a state"
    assert all("SECRET123" not in (state.error or "") for state in states)
    assert states[-1].error == "ReadTimeout"


def test_process_wide_request_counter_counts_only_sent_requests(monkeypatch):
    nepse_client.reset_request_count()
    _install(monkeypatch, [(200, {"content": [_row("NABIL")]})])
    before = nepse_client.total_requests()

    nepse_client.fetch_day("2026-11-06")

    assert nepse_client.total_requests() == before + 1
    nepse_client.reset_request_count()
    assert nepse_client.total_requests() == 0


def test_blocked_request_is_not_counted(monkeypatch):
    nepse_client.reset_request_count()
    adapter = _install(
        monkeypatch,
        [(200, {"content": [_row("NABIL")]})],
        base_url="https://evil.example.com",
    )

    nepse_client.fetch_day("2026-11-06")

    assert adapter.sent == []
    assert nepse_client.total_requests() == 0
