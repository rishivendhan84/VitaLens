"""Daily Diary business logic.

This module is READ-ONLY with respect to diary state: it reads the per-day
:class:`~app.models.daily_log.DailyLog` aggregates (maintained by ``scan_service``
on scan create/update) together with the individual :class:`~app.models.scan.Scan`
rows for a day. It never writes those aggregates.

A day's scans are those created within that UTC day. When
a ``DailyLog`` row is missing for a day, totals are computed on the fly from the
scans so the diary view is always consistent.
"""

from __future__ import annotations

import logging
from datetime import date as date_type

from sqlalchemy.orm import Session

from app.exceptions import ValidationError
from app.models.daily_log import DailyLog
from app.models.scan import Scan, ScanStatus
from app.models.user import User
from app.schemas.diary import (
    DiaryDayResponse,
    DiaryRangeResponse,
    DiaryScanSummary,
)
from app.services.day_bounds import utc_bounds, utc_day

logger = logging.getLogger("vitalens.services.diary")

# Guard rail to keep range queries bounded.
MAX_RANGE_DAYS = 366


def _scans_between(
    db: Session, user_id: int, first: date_type, last: date_type
) -> list[Scan]:
    """Return the user's scans from ``first`` to ``last`` inclusive (ascending).

    Scans still processing have no totals yet, so they are left out.
    """
    start, end = utc_bounds(first, last)
    return (
        db.query(Scan)
        .filter(
            Scan.user_id == user_id,
            Scan.created_at >= start,
            Scan.created_at < end,
            Scan.status != ScanStatus.processing,
        )
        .order_by(Scan.created_at.asc())
        .all()
    )


def _build_day_response(
    day: date_type,
    daily_log: DailyLog | None,
    scans: list[Scan],
) -> DiaryDayResponse:
    """Assemble a :class:`DiaryDayResponse` from a (possibly missing) log + scans.

    Prefers the stored ``DailyLog`` aggregates when present; otherwise computes
    totals on the fly from the day's scans.
    """
    summaries = [DiaryScanSummary.model_validate(scan) for scan in scans]

    if daily_log is not None:
        return DiaryDayResponse(
            log_date=day,
            total_calories=daily_log.total_calories,
            total_protein=daily_log.total_protein,
            total_carbs=daily_log.total_carbs,
            total_fat=daily_log.total_fat,
            scan_count=daily_log.scan_count,
            scans=summaries,
        )

    return DiaryDayResponse(
        log_date=day,
        total_calories=sum(scan.total_calories for scan in scans),
        total_protein=sum(scan.total_protein for scan in scans),
        total_carbs=sum(scan.total_carbs for scan in scans),
        total_fat=sum(scan.total_fat for scan in scans),
        scan_count=len(scans),
        scans=summaries,
    )


def get_day(db: Session, user: User, day: date_type) -> DiaryDayResponse:
    """Return the diary totals and scan summaries for ``user`` on ``day``.

    Reads the stored ``DailyLog`` aggregate when available, otherwise computes
    totals on the fly from the day's scans. Always returns a response (an empty
    day yields zeroed totals and no scans).
    """
    daily_log = (
        db.query(DailyLog)
        .filter(DailyLog.user_id == user.id, DailyLog.log_date == day)
        .first()
    )
    scans = _scans_between(db, user.id, day, day)
    logger.info(
        "Diary day for user id=%s date=%s: %d scan(s), log=%s",
        user.id,
        day,
        len(scans),
        "stored" if daily_log is not None else "computed",
    )
    return _build_day_response(day, daily_log, scans)


def get_range(
    db: Session,
    user: User,
    start: date_type,
    end: date_type,
) -> DiaryRangeResponse:
    """Return diary days for ``user`` across the inclusive ``[start, end]`` range.

    Only days that have at least one scan (or a stored ``DailyLog``) are included,
    ordered ascending by date. Raises :class:`ValidationError` for an inverted or
    excessively large range.
    """
    if start > end:
        raise ValidationError("start date must be on or before end date")

    span_days = (end - start).days + 1
    if span_days > MAX_RANGE_DAYS:
        raise ValidationError(f"range may not exceed {MAX_RANGE_DAYS} days")

    daily_logs = (
        db.query(DailyLog)
        .filter(
            DailyLog.user_id == user.id,
            DailyLog.log_date >= start,
            DailyLog.log_date <= end,
        )
        .all()
    )
    logs_by_date: dict[date_type, DailyLog] = {
        log.log_date: log for log in daily_logs
    }

    scans = _scans_between(db, user.id, start, end)
    scans_by_date: dict[date_type, list[Scan]] = {}
    for scan in scans:
        day = utc_day(scan.created_at)
        scans_by_date.setdefault(day, []).append(scan)

    relevant_days = sorted(set(logs_by_date) | set(scans_by_date))
    days = [
        _build_day_response(day, logs_by_date.get(day), scans_by_date.get(day, []))
        for day in relevant_days
    ]

    logger.info(
        "Diary range for user id=%s %s..%s: %d day(s) with data",
        user.id,
        start,
        end,
        len(days),
    )
    return DiaryRangeResponse(start=start, end=end, days=days)
