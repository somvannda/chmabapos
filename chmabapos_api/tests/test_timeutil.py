"""Warranty dates use calendar months, not 30-day months."""
from __future__ import annotations

from datetime import datetime, timezone

from app.timeutil import add_months


def test_twelve_months_keeps_the_same_day() -> None:
    sold = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)
    assert add_months(sold, 12) == datetime(2027, 12, 7, 10, 0, tzinfo=timezone.utc)


def test_month_end_is_clamped() -> None:
    assert add_months(datetime(2026, 1, 31, tzinfo=timezone.utc), 1).day == 28
    assert add_months(datetime(2028, 1, 31, tzinfo=timezone.utc), 1).day == 29
