"""
The one NEPSE HTTP client for the collector.

This is the **only** module in the repo that imports ``nepse_data_api``
(decision 12). The library swallows the real HTTP status and returns ``[]``
for both a server error and a genuinely empty day, so this module instruments
the library's ``requests.Session`` and records the status that actually came
back. Callers get ``(rows, http_status, library_version)`` and must pass the
status to ``collector.validate.validate_day``; an empty list alone never
means "market closed".

TLS: the library ships with verification disabled. Decision 11 confines that
workaround to this one client instance, for the single host we talk to
(``www.nepalstock.com.np``), with no automatic redirects. No other module may
set ``verify=False``.
"""

from __future__ import annotations

import datetime as _dt
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator, Mapping

import requests

import nepse_data_api
from nepse_data_api import Nepse

SOURCE_NAME = "nepse-data-api"
TARGET_HOST = "www.nepalstock.com.np"
USER_AGENT = "nepse-sim-collector/0.1 (educational paper-trading simulator; ~1 request/second)"

# Politeness: at most one request per second, process-wide.
MIN_REQUEST_INTERVAL_SECONDS = 1.0
REQUEST_TIMEOUT_SECONDS = 30.0
# One retry, and only for a 5xx or a transport failure (timeout/connection).
MAX_ATTEMPTS = 2
RETRY_BACKOFF_SECONDS = 1.2
RETRY_STATUS_MIN = 500

_last_request_started = 0.0


def library_version() -> str:
    """Exact installed version of the pinned source library."""
    return str(getattr(nepse_data_api, "__version__", "unknown"))


@dataclass
class _FetchState:
    """What the instrumented session saw during one attempt."""

    http_status: int | None = None
    error: str | None = None
    request_count: int = 0

    def reset(self) -> None:
        self.http_status = None
        self.error = None


def _throttle() -> None:
    global _last_request_started
    wait = MIN_REQUEST_INTERVAL_SECONDS - (time.monotonic() - _last_request_started)
    if wait > 0:
        time.sleep(wait)
    _last_request_started = time.monotonic()


@contextmanager
def _instrumented_requests(state: _FetchState) -> Iterator[_FetchState]:
    """Patch ``requests.Session.request`` while this block runs.

    Patching the class (rather than one instance) is what lets us see the
    authentication request the library makes inside its constructor. The
    original is always restored.
    """
    original = requests.Session.request

    def request(session: requests.Session, method: str, url: str, **kwargs: Any) -> requests.Response:
        _throttle()
        kwargs.setdefault("timeout", REQUEST_TIMEOUT_SECONDS)
        # Decision 11: no automatic redirects to another host.
        kwargs["allow_redirects"] = False
        state.request_count += 1
        try:
            response = original(session, method, url, **kwargs)
        except requests.RequestException as exc:
            state.http_status = None
            state.error = f"{type(exc).__name__}: {exc}"
            raise
        state.http_status = response.status_code
        state.error = None if response.status_code < 400 else f"HTTP {response.status_code}"
        return response

    requests.Session.request = request  # type: ignore[method-assign]
    try:
        yield state
    finally:
        requests.Session.request = original  # type: ignore[method-assign]


def _build_client() -> Nepse:
    """Create the library client and apply this module's session policy."""
    client = Nepse()
    session = client.session
    # Decision 11: certificate verification is off for this one client only,
    # because the library's reverse-engineered endpoint chain cannot be
    # validated here. Host: www.nepalstock.com.np. Redirects are refused
    # above so a response can never move us to a different host.
    session.verify = False
    session.headers["User-Agent"] = USER_AGENT
    session.headers["Referer"] = f"https://{TARGET_HOST}/"
    session.headers["Origin"] = f"https://{TARGET_HOST}"
    return client


def _parse_date(value: _dt.date | str) -> _dt.date:
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    if isinstance(value, str):
        try:
            return _dt.date.fromisoformat(value.strip()[:10])
        except ValueError as exc:
            raise ValueError(f"not an ISO date: {value!r}") from exc
    raise TypeError("date must be a datetime.date or an ISO date string")


def _retryable(http_status: int | None) -> bool:
    """A 5xx or a transport failure (no status) is worth exactly one retry."""
    return http_status is None or http_status >= RETRY_STATUS_MIN


def fetch_day(date: _dt.date | str) -> tuple[list[Mapping[str, Any]], int | None, str]:
    """Fetch one dated today-price snapshot.

    Returns ``(rows, http_status, library_version)``. ``rows`` is what the
    library returned (``[]`` on its internal errors, which is why the status
    matters). ``http_status`` is the status of the last HTTP response seen, or
    ``None`` when the failure was a timeout/connection error.

    One retry is made on a 5xx or transport failure; after that the error is
    returned as-is — this function never fabricates rows.
    """
    requested = _parse_date(date)
    version = library_version()
    iso = requested.isoformat()
    state = _FetchState()

    with _instrumented_requests(state):
        try:
            client = _build_client()
        except Exception as exc:  # auth/transport failure during construction
            if state.error is None:
                state.error = f"{type(exc).__name__}: {exc}"
            return [], state.http_status, version

        for attempt in range(1, MAX_ATTEMPTS + 1):
            state.reset()
            try:
                rows = client.get_today_price(date=iso)
            except Exception as exc:  # the library normally swallows these
                rows = []
                if state.error is None:
                    state.error = f"{type(exc).__name__}: {exc}"

            if _retryable(state.http_status) and attempt < MAX_ATTEMPTS:
                time.sleep(RETRY_BACKOFF_SECONDS)
                continue

            return list(rows or []), state.http_status, version

    return [], None, version
