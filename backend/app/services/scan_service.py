"""Scan service: orchestrate the hybrid vision -> nutrition -> macro pipeline.

Pipeline (per the PRP, never trust the LLM for macros):
  0. reserve a place in the daily quota by saving a ``processing`` scan
  1. image_service: downscale/re-encode the photo for latency + token cost
  2. vision_service: image bytes -> [{name, estimated_portion}]
     (premium model for paid users when configured)
  3. nutrition_service: each unique name -> provider id + base macros,
     looked up concurrently
  4. macro_service: effective = base x estimated_portion x portion_multiplier
  5. persist Scan + FoodItems with DB-grounded totals (raw_llm_response only
     when the user opted in to model training)
  6. maintain per-day DailyLog aggregates

Also handles portion corrections, listing, retrieval, and deletion, keeping
both scan totals and DailyLog aggregates consistent.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import asdict
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.exceptions import NotFoundError
from app.models.daily_log import DailyLog
from app.models.food_item import FoodItem
from app.models.scan import Scan, ScanStatus
from app.schemas.scan import FoodItemResponse, ScanResponse
from app.services import macro_service, quota_service
from app.services.day_bounds import utc_day
from app.services.image_service import optimize_for_vision
from app.services.nutrition_service import NutritionMacros, NutritionService
from app.services.vision_service import IdentifiedFood, VisionService

logger = logging.getLogger("vitalens.services.scan")


# --------------------------------------------------------------------------- #
# Pipeline                                                                     #
# --------------------------------------------------------------------------- #
async def create_scan(
    db: Session,
    user_id: int,
    image_bytes: bytes,
    image_url: str | None = None,
    mime_type: str = "image/jpeg",
    vision_service: VisionService | None = None,
    nutrition_service: NutritionService | None = None,
    store_raw_response: bool = False,
) -> Scan:
    """Run the full pipeline and persist a complete Scan with FoodItems.

    Services are injectable for testing; defaults are constructed from settings
    (paid users get the premium vision model when configured). The raw model
    output is kept only when ``store_raw_response`` is set. Raises
    :class:`ForbiddenError` when the daily cap is used up. On any pipeline
    failure the scan is marked ``failed`` and the error re-raised.
    """
    scan, vision = _reserve_scan(db, user_id, image_url, vision_service)
    scan_id = scan.id

    try:
        nutrition = nutrition_service or NutritionService()
        image_bytes, mime_type = optimize_for_vision(image_bytes, mime_type)
        foods: list[IdentifiedFood] = await vision.identify_foods(
            image_bytes, mime_type=mime_type
        )
        if store_raw_response:
            scan.raw_llm_response = {
                "foods": [asdict(f) for f in foods],
                "model": vision.model,
                "provider": vision.provider,
            }

        macros_by_name = await _lookup_macros(nutrition, foods)

        items: list[FoodItem] = []
        for food in foods:
            macros = macros_by_name[food.name.strip().lower()]
            item = FoodItem(
                scan_id=scan.id,
                name=food.name,
                fdc_id=macros.fdc_id,
                base_calories=macros.base_calories,
                base_protein=macros.base_protein,
                base_carbs=macros.base_carbs,
                base_fat=macros.base_fat,
                estimated_portion=food.estimated_portion,
                portion_multiplier=1.0,
                was_corrected=False,
            )
            db.add(item)
            items.append(item)

        _apply_totals(scan, items)
        scan.status = ScanStatus.complete

        db.flush()
        _adjust_daily_log(db, user_id, _scan_day(scan), items, scan_delta=1)
        db.commit()
        db.refresh(scan)
        logger.info(
            "Created scan id=%s for user id=%s with %d items",
            scan.id,
            user_id,
            len(items),
        )
        return scan
    except Exception:
        db.rollback()
        # Keep the attempt for the audit trail; failed scans are not counted.
        db.query(Scan).filter(Scan.id == scan_id).update(
            {Scan.status: ScanStatus.failed}
        )
        db.commit()
        logger.exception("Scan pipeline failed for user id=%s", user_id)
        raise


def _reserve_scan(
    db: Session,
    user_id: int,
    image_url: str | None,
    vision_service: VisionService | None,
) -> tuple[Scan, VisionService]:
    """Check the quota and save a ``processing`` scan in one transaction.

    Committing before the slow vision call makes the scan visible to parallel
    requests, so they cannot all pass the same check.
    """
    try:
        quota = quota_service.enforce_scan_cap(db, user_id)
        vision = vision_service or VisionService.for_tier(quota.unlimited)
        scan = Scan(
            user_id=user_id,
            image_url=image_url,
            vision_model=vision.model,
            status=ScanStatus.processing,
        )
        db.add(scan)
        db.commit()
    except Exception:
        db.rollback()  # release the lock now, not when the request ends.
        raise
    return scan, vision


async def _lookup_macros(
    nutrition: NutritionService, foods: list[IdentifiedFood]
) -> dict[str, NutritionMacros]:
    """Resolve macros for each unique food name concurrently.

    Multi-item meals (the common case) hit the nutrition provider in parallel
    instead of serially, so scan latency is bounded by the slowest single
    lookup rather than their sum. Names are deduplicated first so repeated
    items cost one call.
    """
    unique: dict[str, str] = {}
    for food in foods:
        unique.setdefault(food.name.strip().lower(), food.name)
    results = await asyncio.gather(
        *(nutrition.lookup(name) for name in unique.values())
    )
    return dict(zip(unique.keys(), results))


# --------------------------------------------------------------------------- #
# Reads                                                                        #
# --------------------------------------------------------------------------- #
def get_scan(db: Session, user_id: int, scan_id: int) -> Scan:
    """Return a scan owned by the user or raise :class:`NotFoundError`."""
    scan = (
        db.query(Scan)
        .filter(Scan.id == scan_id, Scan.user_id == user_id)
        .first()
    )
    if scan is None:
        raise NotFoundError("Scan")
    return scan


def list_scans(
    db: Session, user_id: int, skip: int = 0, limit: int = 20
) -> tuple[list[Scan], int]:
    """Return a page of the user's scans (newest first) and the total count."""
    query = db.query(Scan).filter(Scan.user_id == user_id)
    total = query.count()
    scans = (
        query.order_by(Scan.created_at.desc(), Scan.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return scans, total


# --------------------------------------------------------------------------- #
# Mutations                                                                    #
# --------------------------------------------------------------------------- #
def update_portion(
    db: Session,
    user_id: int,
    scan_id: int,
    item_id: int,
    portion_multiplier: float,
) -> Scan:
    """Apply a portion correction, recompute scan totals + DailyLog, persist."""
    scan = get_scan(db, user_id, scan_id)
    item = next((i for i in scan.food_items if i.id == item_id), None)
    if item is None:
        raise NotFoundError("Food item")

    old_totals = macro_service.compute_scan_totals(scan.food_items)

    item.portion_multiplier = portion_multiplier
    item.was_corrected = True

    _apply_totals(scan, scan.food_items)
    new_totals = macro_service.compute_scan_totals(scan.food_items)

    # Apply the delta to the DailyLog rather than recomputing from scratch.
    _apply_daily_log_delta(
        db, user_id, _scan_day(scan), old_totals, new_totals
    )

    db.commit()
    db.refresh(scan)
    logger.info(
        "Updated portion for scan id=%s item id=%s multiplier=%s",
        scan_id,
        item_id,
        portion_multiplier,
    )
    return scan


def delete_scan(db: Session, user_id: int, scan_id: int) -> None:
    """Delete a scan and roll back its contribution to the DailyLog."""
    scan = get_scan(db, user_id, scan_id)
    day = _scan_day(scan)
    counted = scan.status == ScanStatus.complete
    totals = macro_service.compute_scan_totals(scan.food_items)

    db.delete(scan)
    db.flush()

    log = _get_daily_log(db, user_id, day)
    if log is not None:
        log.total_calories = max(log.total_calories - totals.total_calories, 0.0)
        log.total_protein = max(log.total_protein - totals.total_protein, 0.0)
        log.total_carbs = max(log.total_carbs - totals.total_carbs, 0.0)
        log.total_fat = max(log.total_fat - totals.total_fat, 0.0)
        if counted:
            log.scan_count = max(log.scan_count - 1, 0)

    db.commit()
    logger.info("Deleted scan id=%s for user id=%s", scan_id, user_id)


# --------------------------------------------------------------------------- #
# Response serialization                                                       #
# --------------------------------------------------------------------------- #
def to_response(scan: Scan) -> ScanResponse:
    """Serialize a Scan (with items) into a ScanResponse incl. effective macros."""
    items: list[FoodItemResponse] = []
    for item in scan.food_items:
        eff = macro_service.compute_effective_macros(item)
        items.append(
            FoodItemResponse(
                id=item.id,
                name=item.name,
                fdc_id=item.fdc_id,
                base_calories=item.base_calories,
                base_protein=item.base_protein,
                base_carbs=item.base_carbs,
                base_fat=item.base_fat,
                estimated_portion=item.estimated_portion,
                portion_multiplier=item.portion_multiplier,
                was_corrected=item.was_corrected,
                effective_calories=eff.calories,
                effective_protein=eff.protein,
                effective_carbs=eff.carbs,
                effective_fat=eff.fat,
            )
        )
    return ScanResponse(
        id=scan.id,
        user_id=scan.user_id,
        image_url=scan.image_url,
        vision_model=scan.vision_model,
        status=scan.status.value if hasattr(scan.status, "value") else scan.status,
        total_calories=scan.total_calories,
        total_protein=scan.total_protein,
        total_carbs=scan.total_carbs,
        total_fat=scan.total_fat,
        created_at=scan.created_at,
        food_items=items,
    )


# --------------------------------------------------------------------------- #
# Internal helpers                                                             #
# --------------------------------------------------------------------------- #
def _apply_totals(scan: Scan, items: list[FoodItem]) -> None:
    """Recompute and assign a scan's DB-grounded macro totals."""
    totals = macro_service.compute_scan_totals(items)
    scan.total_calories = totals.total_calories
    scan.total_protein = totals.total_protein
    scan.total_carbs = totals.total_carbs
    scan.total_fat = totals.total_fat


def _scan_day(scan: Scan) -> date:
    """Return the UTC calendar day a scan belongs to."""
    return utc_day(scan.created_at or datetime.now(timezone.utc))


def _get_daily_log(db: Session, user_id: int, day: date) -> DailyLog | None:
    return (
        db.query(DailyLog)
        .filter(DailyLog.user_id == user_id, DailyLog.log_date == day)
        .first()
    )


def _get_or_create_daily_log(db: Session, user_id: int, day: date) -> DailyLog:
    log = _get_daily_log(db, user_id, day)
    if log is None:
        log = DailyLog(user_id=user_id, log_date=day)
        db.add(log)
        db.flush()
    return log


def _adjust_daily_log(
    db: Session,
    user_id: int,
    day: date,
    items: list[FoodItem],
    scan_delta: int,
) -> None:
    """Add a newly created scan's macros + scan count to the day's log."""
    totals = macro_service.compute_scan_totals(items)
    log = _get_or_create_daily_log(db, user_id, day)
    log.total_calories += totals.total_calories
    log.total_protein += totals.total_protein
    log.total_carbs += totals.total_carbs
    log.total_fat += totals.total_fat
    log.scan_count += scan_delta


def _apply_daily_log_delta(
    db: Session,
    user_id: int,
    day: date,
    old: macro_service.MacroTotals,
    new: macro_service.MacroTotals,
) -> None:
    """Shift the day's log by (new - old) totals from a portion correction."""
    log = _get_or_create_daily_log(db, user_id, day)
    log.total_calories = max(
        log.total_calories - old.total_calories + new.total_calories, 0.0
    )
    log.total_protein = max(
        log.total_protein - old.total_protein + new.total_protein, 0.0
    )
    log.total_carbs = max(
        log.total_carbs - old.total_carbs + new.total_carbs, 0.0
    )
    log.total_fat = max(
        log.total_fat - old.total_fat + new.total_fat, 0.0
    )
