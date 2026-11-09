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
    assert len(result.accepted_rows) == 250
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


def test_high_below_low_is_suspect_when_it_exceeds_the_tolerance():
    rows = good_day()
    for index in range(5, 15):  # 10 of 250 = 4%, above the 3% tolerance
        rows[index] = make_row(f"SYM{index:03d}", highPrice=480.0, lowPrice=495.0)
    result = validate_day(rows, TRADE_DATE, 200)
    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_HIGH_LOW] == 10
    assert result.accepted_rows == ()


def test_high_below_close_is_suspect_when_it_exceeds_the_tolerance():
    rows = good_day()
    for index in range(5, 15):  # 10 of 250 = 4%
        rows[index] = make_row(f"SYM{index:03d}", highPrice=499.0, closePrice=504.0)
    result = validate_day(rows, TRADE_DATE, 200)
    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_HIGH_LOW] == 10
    assert result.accepted_rows == ()


def _debenture_row(symbol: str) -> dict:
    """open = high = low = previous close, a different close, tiny volume."""
    return make_row(
        symbol,
        openPrice=500.0,
        highPrice=500.0,
        lowPrice=500.0,
        closePrice=495.0,
        previousDayClosePrice=500.0,
        totalTradedQuantity=5,
    )


def test_one_high_low_row_of_350_is_tolerated_and_excluded():
    rows = good_day(350)
    rows[42] = _debenture_row("DEB042")

    result = validate_day(rows, TRADE_DATE, 200)

    assert result.status == STATUS_OK
    assert [r.symbol for r in result.rejected_rows] == ["DEB042"]
    assert result.row_count == 350
    assert len(result.accepted_rows) == 349
    assert "DEB042" not in [row["symbol"] for row in result.accepted_rows]
    assert result.per_rule_counts[RULE_HIGH_LOW] == 1


def test_exactly_three_percent_is_tolerated():
    rows = good_day(300)
    for index in range(9):  # 9 / 300 = exactly 3%
        rows[index] = _debenture_row(f"DEB{index}")

    result = validate_day(rows, TRADE_DATE, 200)

    assert result.status == STATUS_OK
    assert len(result.rejected_rows) == 9
    assert len(result.accepted_rows) == 291


def test_just_above_three_percent_is_suspect():
    rows = good_day(300)
    for index in range(10):  # 10 / 300 = 3.33%
        rows[index] = _debenture_row(f"DEB{index}")

    result = validate_day(rows, TRADE_DATE, 200)

    assert result.status == STATUS_SUSPECT
    assert len(result.rejected_rows) == 10
    assert result.accepted_rows == ()


def test_high_low_plus_another_rule_is_suspect_and_nothing_loadable():
    rows = good_day(350)
    rows[1] = _debenture_row("DEB001")
    rows[2] = make_row("SYM002", closePrice=None)  # ohlc_present_positive

    result = validate_day(rows, TRADE_DATE, 200)

    assert result.status == STATUS_SUSPECT
    assert result.accepted_rows == ()
    assert result.per_rule_counts[RULE_HIGH_LOW] == 1
    assert result.per_rule_counts[RULE_OHLC] == 1


def test_row_count_rules_use_the_total_row_count():
    rows = good_day(150)  # below min_rows=200, so the day is suspect anyway
    for index in range(3):  # 2% of the total, inside the row tolerance
        rows[index] = _debenture_row(f"DEB{index}")

    result = validate_day(rows, TRADE_DATE, 200)

    assert result.status == STATUS_SUSPECT
    assert result.per_rule_counts[RULE_MIN_ROWS] == 1
    assert result.accepted_rows == ()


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
