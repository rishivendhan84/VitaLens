"""UTC calendar-day helpers shared by the quota, scan and diary services."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone


def utc_day(moment: datetime) -> date:
    """Return the UTC calendar day of ``moment`` (naive values are UTC)."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).date()


def utc_bounds(first: date, last: date | None = None) -> tuple[datetime, datetime]:
    """Return ``[start, end)`` datetimes covering ``first`` to ``last`` inclusive.

    Comparing ``created_at`` with these bounds lets the database use its index,
    which casting the column to a date does not.
    """
    start = datetime.combine(first, time.min, tzinfo=timezone.utc)
    end = datetime.combine(last or first, time.min, tzinfo=timezone.utc)
    return start, end + timedelta(days=1)
