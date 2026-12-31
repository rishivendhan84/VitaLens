"""Scan endpoints: the hybrid vision -> nutrition -> macro pipeline.

All routes require an authenticated user. Route order places the literal
``/quota`` path before the ``/{scan_id}`` parameter route so it is not shadowed.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.exceptions import ValidationError
from app.models.user import User
from app.schemas.scan import (
    PortionUpdateRequest,
    QuotaResponse,
    ScanListResponse,
    ScanResponse,
)
from app.services import consent_service, quota_service, scan_service

logger = logging.getLogger("vitalens.routers.scans")

router = APIRouter(prefix="/api/scans", tags=["scans"])

_ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic"}
_MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB.


@router.post("", response_model=ScanResponse, status_code=status.HTTP_201_CREATED)
async def create_scan(
    image: UploadFile,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScanResponse:
    """Check consent and quota, run the pipeline, return the scan."""
    # The photo goes to a third-party vision provider, so nothing is read or
    # sent until the user has opted in to data processing.
    consent = consent_service.require_data_processing(db, current_user.id)

    # Enforce the free-tier daily cap before any (paid) vision call. The
    # returned status also tells us the tier, which picks the vision model.
    quota = quota_service.enforce_scan_cap(db, current_user.id)

    content_type = image.content_type or "application/octet-stream"
    if content_type not in _ALLOWED_IMAGE_TYPES:
        raise ValidationError(f"Unsupported image type: {content_type}")

    image_bytes = await image.read()
    if not image_bytes:
        raise ValidationError("Uploaded image is empty")
    if len(image_bytes) > _MAX_IMAGE_BYTES:
        raise ValidationError("Image exceeds the 10MB size limit")

    scan = await scan_service.create_scan(
        db,
        user_id=current_user.id,
        image_bytes=image_bytes,
        mime_type=content_type,
        premium=quota.unlimited,
        store_raw_response=consent.model_training_opt_in,
    )
    return scan_service.to_response(scan)


@router.get("", response_model=ScanListResponse)
async def list_scans(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScanListResponse:
    """Return a paginated list of the user's scans (newest first)."""
    scans, total = scan_service.list_scans(db, current_user.id, skip=skip, limit=limit)
    return ScanListResponse(
        items=[scan_service.to_response(s) for s in scans],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/quota", response_model=QuotaResponse)
async def get_quota(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuotaResponse:
    """Return remaining scans today vs. the user's tier cap."""
    quota = quota_service.get_quota_status(db, current_user.id)
    return QuotaResponse(
        tier=quota.tier,
        used_today=quota.used_today,
        daily_cap=quota.daily_cap,
        remaining=quota.remaining,
        unlimited=quota.unlimited,
    )


@router.get("/{scan_id}", response_model=ScanResponse)
async def get_scan(
    scan_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScanResponse:
    """Return a single scan (with food items) owned by the user."""
    scan = scan_service.get_scan(db, current_user.id, scan_id)
    return scan_service.to_response(scan)


@router.patch("/{scan_id}/items/{item_id}", response_model=ScanResponse)
async def update_portion(
    scan_id: int,
    item_id: int,
    payload: PortionUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScanResponse:
    """Correct a food item's portion multiplier and recompute macros."""
    scan = scan_service.update_portion(
        db,
        user_id=current_user.id,
        scan_id=scan_id,
        item_id=item_id,
        portion_multiplier=payload.portion_multiplier,
    )
    return scan_service.to_response(scan)


@router.delete(
    "/{scan_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_scan(
    scan_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a scan and roll back its DailyLog contribution."""
    scan_service.delete_scan(db, current_user.id, scan_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
