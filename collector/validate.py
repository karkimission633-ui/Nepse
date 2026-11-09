"""
Validation for one day of NEPSE dated today-price rows.

The library turns HTTP 500 and HTTP 200-with-no-rows into the same `[]`
and never raises, so the caller must pass the HTTP status in and let this
module decide what the day actually was. Rows are never modified or
"fixed": a row either passes every rule or is reported with its reasons.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Any, Iterable, Mapping, Sequence

STATUS_OK = "ok"
STATUS_EMPTY = "empty"
STATUS_ERROR = "error"
STATUS_SUSPECT = "suspect"

# Rule ids used as keys in `ValidationResult.per_rule_counts`.
RULE_BUSINESS_DATE = "business_date"
RULE_OHLC = "ohlc_present_positive"
RULE_HIGH_LOW = "high_low_bounds"
RULE_VOLUME = "volume"
RULE_DUPLICATE = "duplicate_symbol"
RULE_MIN_ROWS = "row_count_min"
RULE_ROW_DROP = "row_count_drop"

DROP_TOLERANCE = 0.85
# A day may still be "ok" when high_low_bounds is the ONLY rule that fired and
# at most this share of the rows failed it. Exactly 3% is allowed.
MAX_REJECTED_FRACTION = 0.03
_TOLERATED_FRACTION = Fraction(str(MAX_REJECTED_FRACTION))


@dataclass(frozen=True)
class RejectedRow:
    """A row that failed at least one rule, with each reason recorded."""

    symbol: str | None
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class ValidationResult:
    """Outcome of validating one dated fetch."""

    status: str
    requested_date: _dt.date
    http_status: int | None
    row_count: int = 0
    rejected_rows: tuple[RejectedRow, ...] = ()
    per_rule_counts: Mapping[str, int] = field(default_factory=dict)
    accepted_rows: tuple[Mapping[str, Any], ...] = ()

    @property
    def ok(self) -> bool:
        return self.status == STATUS_OK

    @property
    def is_error(self) -> bool:
        """True for a transport/server error — retry later, never a closure."""
        return self.status == STATUS_ERROR

    @property
    def is_empty(self) -> bool:
        """True for HTTP 200 with no rows — a gap, NOT a holiday."""
        return self.status == STATUS_EMPTY


def _to_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return result if result.is_finite() else None


def _as_date(value: Any) -> _dt.date | None:
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    if isinstance(value, str):
        try:
            return _dt.date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


def _normalise_requested_date(requested_date: Any) -> _dt.date:
    parsed = _as_date(requested_date)
    if parsed is None:
        raise TypeError("requested_date must be a datetime.date or ISO date string")
    return parsed


def _tolerated_high_low_failure(
    rule_counts: Mapping[str, int], rejected_count: int, row_count: int
) -> bool:
    """True when high_low_bounds is the only failure and its share is tolerable."""
    if rejected_count == 0 or row_count == 0:
        return False
    if rule_counts[RULE_HIGH_LOW] != rejected_count:
        return False
    for rule in (
        RULE_BUSINESS_DATE,
        RULE_OHLC,
        RULE_VOLUME,
        RULE_DUPLICATE,
        RULE_MIN_ROWS,
        RULE_ROW_DROP,
    ):
        if rule_counts[rule]:
            return False
    # Exact comparison: exactly MAX_REJECTED_FRACTION is allowed, above is not.
    return Fraction(rejected_count, row_count) <= _TOLERATED_FRACTION


def validate_day(
    rows: Sequence[Mapping[str, Any]] | Iterable[Mapping[str, Any]],
    requested_date: _dt.date | str,
    http_status: int | None,
    previous_row_count: int | None = None,
    min_rows: int = 200,
) -> ValidationResult:
    """Validate one dated snapshot against `requested_date`.

    Status meanings:
      error    — the HTTP status was anything other than 200 (3xx included) or
                 missing; retry/mark a gap.
      empty    — HTTP 200 and zero rows. This is NOT proof of a holiday.
      suspect  — at least one rule failed, other than a small share of
                 high_low_bounds-only rows; nothing is loadable.
      ok       — every rule passed, or the only failure was high_low_bounds on
                 at most ``MAX_REJECTED_FRACTION`` of the total rows. Those rows
                 are in ``rejected_rows`` and excluded from ``accepted_rows``.

    ``row_count`` is always the TOTAL row count, so the row-count rules and the
    tolerance share are both measured against the whole day.
    """
    requested = _normalise_requested_date(requested_date)
    rows = list(rows)
    rule_counts = {rule: 0 for rule in (
        RULE_BUSINESS_DATE, RULE_OHLC, RULE_HIGH_LOW,
        RULE_VOLUME, RULE_DUPLICATE, RULE_MIN_ROWS, RULE_ROW_DROP,
    )}

    if http_status != 200:
        return ValidationResult(
            status=STATUS_ERROR,
            requested_date=requested,
            http_status=http_status,
            row_count=len(rows),
            per_rule_counts=rule_counts,
        )

    if not rows:
        rule_counts[RULE_MIN_ROWS] = 1
        return ValidationResult(
            status=STATUS_EMPTY,
            requested_date=requested,
            http_status=http_status,
            row_count=0,
            per_rule_counts=rule_counts,
        )

    rejected: list[RejectedRow] = []
    rejected_indexes: set[int] = set()
    seen_symbols: set[str] = set()

    for index, row in enumerate(rows):
        reasons: list[str] = []
        symbol = row.get("symbol")
        symbol_key = str(symbol) if symbol is not None else None

        business_date = _as_date(row.get("businessDate"))
        if business_date != requested:
            reasons.append(
                f"businessDate {row.get('businessDate')!r} != requested {requested.isoformat()}"
            )

        open_ = _to_decimal(row.get("openPrice"))
        high = _to_decimal(row.get("highPrice"))
        low = _to_decimal(row.get("lowPrice"))
        close = _to_decimal(row.get("closePrice"))

        if any(v is None or v <= 0 for v in (open_, high, low, close)):
            reasons.append("openPrice/highPrice/lowPrice/closePrice must all be present and > 0")
        elif high < max(open_, close, low) or low > min(open_, close, high):
            reasons.append(f"high {high} / low {low} inconsistent with open {open_} / close {close}")

        volume = _to_decimal(row.get("totalTradedQuantity"))
        if volume is None or volume < 0:
            reasons.append("totalTradedQuantity must be present and >= 0")

        if symbol_key is not None:
            if symbol_key in seen_symbols:
                reasons.append("duplicate symbol")
            else:
                seen_symbols.add(symbol_key)
        else:
            reasons.append("missing symbol")

        if reasons:
            rejected.append(RejectedRow(symbol=symbol_key, reasons=tuple(reasons)))
            rejected_indexes.add(index)

    # Per-rule counts: how many rows broke each row-level rule.
    for item in rejected:
        if any(r.startswith("businessDate") for r in item.reasons):
            rule_counts[RULE_BUSINESS_DATE] += 1
        if any(r.startswith("openPrice") for r in item.reasons):
            rule_counts[RULE_OHLC] += 1
        if any(r.startswith("high ") for r in item.reasons):
            rule_counts[RULE_HIGH_LOW] += 1
        if any(r.startswith("totalTradedQuantity") for r in item.reasons):
            rule_counts[RULE_VOLUME] += 1
        if "duplicate symbol" in item.reasons or "missing symbol" in item.reasons:
            rule_counts[RULE_DUPLICATE] += 1

    row_count = len(rows)
    if row_count < min_rows:
        rule_counts[RULE_MIN_ROWS] = 1
    if previous_row_count is not None and row_count < DROP_TOLERANCE * previous_row_count:
        rule_counts[RULE_ROW_DROP] = 1

    rejected_count = len(rejected)
    tolerated = _tolerated_high_low_failure(rule_counts, rejected_count, row_count)
    status = STATUS_OK if (not any(rule_counts.values()) or tolerated) else STATUS_SUSPECT
    accepted: tuple[Mapping[str, Any], ...] = ()
    if status == STATUS_OK:
        accepted = tuple(
            row for index, row in enumerate(rows) if index not in rejected_indexes
        )
    return ValidationResult(
        status=status,
        requested_date=requested,
        http_status=http_status,
        row_count=row_count,
        rejected_rows=tuple(rejected),
        per_rule_counts=rule_counts,
        accepted_rows=accepted,
    )
