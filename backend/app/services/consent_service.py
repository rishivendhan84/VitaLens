"""Consent business logic: read and upsert a user's opt-in state."""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session
from sqlalchemy.sql import func

from app.exceptions import ConsentRequiredError
from app.models.consent import Consent
from app.schemas.auth import ConsentRequest

logger = logging.getLogger("vitalens.services.consent")


def get_consent(db: Session, user_id: int) -> Consent | None:
    """Return the consent row for ``user_id`` or ``None`` if not yet recorded."""
    return db.query(Consent).filter(Consent.user_id == user_id).first()


def require_data_processing(db: Session, user_id: int) -> Consent:
    """Return the user's consent, or raise if data processing is not opted in."""
    consent = get_consent(db, user_id)
    if consent is None or not consent.data_processing_opt_in:
        raise ConsentRequiredError()
    return consent


def upsert_consent(db: Session, user_id: int, payload: ConsentRequest) -> Consent:
    """Create or update the consent row for ``user_id``.

    Sets ``granted_at`` whenever any opt-in is active, and ``revoked_at`` when
    all opt-ins are withdrawn.
    """
    consent = get_consent(db, user_id)
    if consent is None:
        consent = Consent(user_id=user_id)
        db.add(consent)

    consent.data_processing_opt_in = payload.data_processing_opt_in
    consent.model_training_opt_in = payload.model_training_opt_in
    consent.consent_version = payload.consent_version

    any_opt_in = payload.data_processing_opt_in or payload.model_training_opt_in
    if any_opt_in:
        consent.granted_at = func.now()
        consent.revoked_at = None
    else:
        consent.revoked_at = func.now()

    db.commit()
    db.refresh(consent)
    logger.info("Upserted consent for user id=%s", user_id)
    return consent
