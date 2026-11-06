"""Offline tests for the trading calendar. No network access."""

from __future__ import annotations

import datetime as dt

import pytest

from collector.calendar import is_expected_session


def test_monday_is_expected():
    assert is_expected_session(dt.date(2026, 11, 2)) is True


def test_friday_is_expected():
    assert is_expected_session(dt.date(2026, 10, 30)) is True


def test_saturday_is_not_expected():
    assert is_expected_session(dt.date(2026, 10, 31)) is False


def test_sunday_is_not_expected():
    assert is_expected_session(dt.date(2026, 11, 1)) is False


def test_weekday_holiday_is_still_expected():
    # The calendar has no holiday list: a closed weekday still returns True.
    assert is_expected_session(dt.date(2026, 10, 16)) is True


def test_rejects_non_date():
    with pytest.raises(TypeError):
        is_expected_session("2026-11-02")
