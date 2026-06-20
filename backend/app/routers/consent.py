"""Consent endpoints: read and record/update opt-in consent."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.auth import ConsentRequest, ConsentResponse
from app.services import consent_service

logger = logging.getLogger("vitalens.routers.consent")

router = APIRouter(prefix="/consent", tags=["consent"])


@router.get("/", response_model=ConsentResponse)
async def get_consent(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentResponse:
    """Return the current user's consent state (defaults if none recorded)."""
    consent = consent_service.get_consent(db, current_user.id)
    if consent is None:
        return ConsentResponse(
            data_processing_opt_in=False,
            model_training_opt_in=False,
            consent_version="1.0",
        )
    return ConsentResponse.model_validate(consent)


@router.post("/", response_model=ConsentResponse)
async def record_consent(
    payload: ConsentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentResponse:
    """Record or update the current user's opt-in consent."""
    consent = consent_service.upsert_consent(db, current_user.id, payload)
    return ConsentResponse.model_validate(consent)
