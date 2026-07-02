"""Quota service: enforce the free-tier daily scan cap.

Scans are counted per UTC calendar day from ``Scan.created_at`` (no separate
quota table). Free-tier users are capped at
``settings.FREE_TIER_DAILY_SCAN_CAP``; paid users are unlimited.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, time, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.exceptions import ForbiddenError
from app.models.scan import Scan
from app.models.subscription import Subscription, SubscriptionTier

logger = logging.getLogger("vitalens.services.quota")


@dataclass(frozen=True)
class QuotaStatus:
    """A user's scan quota state for the current UTC day."""

    tier: str
    used_today: int
    daily_cap: int | None  # None => unlimited.
    remaining: int | None  # None => unlimited.
    unlimited: bool


def _utc_day_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    """Return [start, end) UTC datetimes bounding the current calendar day."""
    current = now or datetime.now(timezone.utc)
    start = datetime.combine(current.date(), time.min, tzinfo=timezone.utc)
    end = datetime.combine(current.date(), time.max, tzinfo=timezone.utc)
    return start, end


def _is_paid(db: Session, user_id: int) -> bool:
    """Return True if the user has a paid subscription tier."""
    sub = (
        db.query(Subscription)
        .filter(Subscription.user_id == user_id)
        .first()
    )
    return sub is not None and sub.tier == SubscriptionTier.paid


def count_scans_today(db: Session, user_id: int) -> int:
    """Count the user's scans created during the current UTC day."""
    start, end = _utc_day_bounds()
    return (
        db.query(Scan)
        .filter(
            Scan.user_id == user_id,
            Scan.created_at >= start,
            Scan.created_at <= end,
        )
        .count()
    )


def get_quota_status(db: Session, user_id: int) -> QuotaStatus:
    """Return the user's current scan quota status."""
    used = count_scans_today(db, user_id)
    if _is_paid(db, user_id):
        return QuotaStatus(
            tier=SubscriptionTier.paid.value,
            used_today=used,
            daily_cap=None,
            remaining=None,
            unlimited=True,
        )
    cap = settings.FREE_TIER_DAILY_SCAN_CAP
    return QuotaStatus(
        tier=SubscriptionTier.free.value,
        used_today=used,
        daily_cap=cap,
        remaining=max(cap - used, 0),
        unlimited=False,
    )


def remaining_scans(db: Session, user_id: int) -> int | None:
    """Return remaining scans today, or ``None`` for unlimited (paid) users."""
    return get_quota_status(db, user_id).remaining


def enforce_scan_cap(db: Session, user_id: int) -> QuotaStatus:
    """Raise :class:`ForbiddenError` if the user has hit their daily cap.

    Called by the scan router before invoking the (paid) vision pipeline.
    No-op for paid/unlimited users. Returns the computed status so callers
    can reuse it (e.g. to pick the vision model tier) without re-querying.
    """
    status = get_quota_status(db, user_id)
    if status.unlimited:
        return status
    if status.remaining is not None and status.remaining <= 0:
        logger.info(
            "Scan cap reached for user id=%s (used=%s cap=%s)",
            user_id,
            status.used_today,
            status.daily_cap,
        )
        raise ForbiddenError(
            "Daily scan limit reached. Upgrade for unlimited scans."
        )
    return status
