"""Pydantic schemas for the Daily Diary module.

The diary view READS the per-day :class:`~app.models.daily_log.DailyLog`
aggregates (maintained by scan_service) plus that day's individual scans. When
no ``DailyLog`` row exists yet, totals are computed on the fly from the scans.
"""

from __future__ import annotations

from datetime import date as date_type
from datetime import datetime

from pydantic import BaseModel, Field


class DiaryScanSummary(BaseModel):
    """Lightweight summary of a single scan for the diary day view."""

    id: int
    image_url: str | None = None
    status: str

    total_calories: float
    total_protein: float
    total_carbs: float
    total_fat: float

    created_at: datetime

    model_config = {"from_attributes": True}


class DiaryDayResponse(BaseModel):
    """Totals and scan summaries for a single calendar day."""

    log_date: date_type

    total_calories: float = 0.0
    total_protein: float = 0.0
    total_carbs: float = 0.0
    total_fat: float = 0.0
    scan_count: int = 0

    scans: list[DiaryScanSummary] = Field(default_factory=list)


class DiaryRangeResponse(BaseModel):
    """A contiguous range of diary days for trend preview."""

    start: date_type
    end: date_type
    days: list[DiaryDayResponse] = Field(default_factory=list)
