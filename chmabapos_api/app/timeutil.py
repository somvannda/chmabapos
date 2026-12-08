"""Calendar arithmetic used by warranty and billing dates."""
from __future__ import annotations

import calendar
from datetime import datetime


def add_months(value: datetime, months: int) -> datetime:
    """Add calendar months, clamping the day to the target month's length.

    A 12-month warranty on 2026-12-07 runs to 2027-12-07, not 2027-12-02. Using
    ``30 * months`` days made every warranty expire five or six days early.
    """
    index = value.month - 1 + int(months)
    year = value.year + index // 12
    month = index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)
