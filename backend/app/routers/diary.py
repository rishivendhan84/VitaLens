"""Daily Diary endpoints: today's log, a date range, and a specific date.

All endpoints require authentication and READ aggregates maintained elsewhere
(``scan_service``). Routes are ordered so the static ``/range`` path is matched
before the dynamic ``/{log_date}`` path.
"""

from __future__ import annotations

import logging
from datetime import date as date_type
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.diary import DiaryDayResponse, DiaryRangeResponse
from app.services import diary_service

logger = logging.getLogger("vitalens.routers.diary")

router = APIRouter(prefix="/api/diary", tags=["diary"])


@router.get("", response_model=DiaryDayResponse)
async def get_today(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DiaryDayResponse:
    """Return today's diary log (totals + scan summaries) for the current user."""
    today = datetime.now(timezone.utc).date()
    return diary_service.get_day(db, current_user, today)


@router.get("/range", response_model=DiaryRangeResponse)
async def get_range(
    start: date_type = Query(..., description="Inclusive start date (YYYY-MM-DD)."),
    end: date_type = Query(..., description="Inclusive end date (YYYY-MM-DD)."),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DiaryRangeResponse:
    """Return diary days across the inclusive ``[start, end]`` range (trend preview)."""
    return diary_service.get_range(db, current_user, start, end)


@router.get("/{log_date}", response_model=DiaryDayResponse)
async def get_day(
    log_date: date_type,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DiaryDayResponse:
    """Return the diary log for a specific ``log_date`` (YYYY-MM-DD)."""
    return diary_service.get_day(db, current_user, log_date)
