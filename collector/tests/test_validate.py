"""Offline tests for the day validator. No network access."""

from __future__ import annotations

import datetime as dt

import pytest

from collector.validate import (
    RULE_BUSINESS_DATE,
    RULE_DUPLICATE,
    RULE_HIGH_LOW,
    RULE_MIN_ROWS,
    RULE_OHLC,
    RULE_ROW_DROP,
    RULE_VOLUME,
    STATUS_EMPTY,
    STATUS_ERROR,
    STATUS_OK,
    STATUS_SUSPECT,
    validate_day,
)

TRADE_DATE = dt.date(2026, 11, 5)


def make_row(symbol: str, close: float = 500.0, **overrides):
    row = {
        "symbol": symbol,
        "businessDate": TRADE_DATE.isoformat(),
        "openPrice": 495.0,
        "highPrice": 505.0,
        "lowPrice": 490.0,
        "closePrice": close,
        "previousDayClosePrice": 494.0,
        "totalTradedQuantity": 1000,
    }
    row.update(overrides)
    return row


def good_day(count: int = 250):
    return [make_row(f"SYM{i:03d}") for i in range(count)]


def test_good_day_is_ok():
    result = validate_day(good_day(), TRADE_DATE, 200)
    assert result.status == STATUS_OK
    assert result.row_count == 250
    assert result.rejected_rows == ()
    assert not any(result.per_rule_counts.values())


def test_http_500_is_error_not_empty():
    result = validate_day([], TRADE_DATE, 500)
    assert result.status == STATUS_ERROR
    assert result.is_error
    assert result.rejected_rows == ()


def test_missing_http_status_is_error():
    result = validate_day(good_day(), TRADE_DATE, None)
    assert result.status == STATUS_ERROR


@pytest.mark.parametrize("http_status", [201, 204, 302, 304])
def test_any_status_other_than_200_is_error(http_status):
    result = validate_day(good_day(), TRADE_DATE, http_status)
    assert result.status == STATUS_ERROR
    assert result.is_error
    assert result.row_count == 250


def test_http_200_with_no_rows_is_empty_not_a_holiday():
    result = validate_day([], TRADE_DATE, 200)
    assert result.status == STATUS_EMPTY
    assert result.is_empty
    assert result.row_count == 0


def test_wrong_business_date_is_suspect():
    rows = good_day()
    rows[7] = make_row("SYM007", businessDate="2026-11-04")
    result = validate_day(rows, TRADE_DATE, 200)
    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_BUSINESS_DATE] == 1
    assert [r.symbol for r in result.rejected_rows] == ["SYM007"]


def test_null_close_is_suspect():
    rows = good_day()
    rows[3] = make_row("SYM003", closePrice=None)
    result = validate_day(rows, TRADE_DATE, 200)
    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_OHLC] == 1
    assert "closePrice" in " ".join(result.rejected_rows[0].reasons)


def test_zero_price_is_suspect():
    rows = good_day()
    rows[0] = make_row("SYM000", openPrice=0)
    result = validate_day(rows, TRADE_DATE, 200)
    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_OHLC] == 1


def test_high_below_low_is_suspect():
    rows = good_day()
    rows[5] = make_row("SYM005", highPrice=480.0, lowPrice=495.0)
    result = validate_day(rows, TRADE_DATE, 200)
    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_HIGH_LOW] == 1


def test_high_below_close_is_suspect():
    rows = good_day()
    rows[5] = make_row("SYM005", highPrice=499.0, closePrice=504.0)
    result = validate_day(rows, TRADE_DATE, 200)
    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_HIGH_LOW] == 1


def test_negative_volume_is_suspect():
    rows = good_day()
    rows[9] = make_row("SYM009", totalTradedQuantity=-1)
    result = validate_day(rows, TRADE_DATE, 200)
    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_VOLUME] == 1


def test_null_volume_is_suspect():
    rows = good_day()
    rows[9] = make_row("SYM009", totalTradedQuantity=None)
    result = validate_day(rows, TRADE_DATE, 200)
    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_VOLUME] == 1


def test_duplicate_symbols_are_suspect():
    rows = good_day()
    rows[10] = make_row("SYM001")
    result = validate_day(rows, TRADE_DATE, 200)
    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_DUPLICATE] == 1
    assert result.rejected_rows[0].symbol == "SYM001"


def test_low_row_count_is_suspect():
    result = validate_day(good_day(120), TRADE_DATE, 200)
    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_MIN_ROWS] == 1


def test_min_rows_is_configurable():
    result = validate_day(good_day(120), TRADE_DATE, 200, min_rows=100)
    assert result.status == STATUS_OK


def test_row_count_drop_over_15_percent_is_suspect():
    result = validate_day(good_day(250), TRADE_DATE, 200, previous_row_count=300)
    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_ROW_DROP] == 1

    # 260 >= 85% of 300, so a small drop is fine.
    result = validate_day(good_day(260), TRADE_DATE, 200, previous_row_count=300)
    assert result.status == STATUS_OK
    assert result.per_rule_counts[RULE_ROW_DROP] == 0


def test_validation_does_not_mutate_rows():
    rows = good_day()
    rows[0] = make_row("SYM000", closePrice=None)
    snapshot = [dict(row) for row in rows]
    validate_day(rows, TRADE_DATE, 200)
    assert rows == snapshot
