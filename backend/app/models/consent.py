"""Consent model: explicit opt-in tracking for sensitive health data (GDPR-aware)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    pass


class Consent(Base, TimestampMixin):
    """One row per user recording explicit data-processing consent."""

    __tablename__ = "consents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )

    data_processing_opt_in = Column(Boolean, default=False, nullable=False)
    model_training_opt_in = Column(Boolean, default=False, nullable=False)
    consent_version = Column(String(20), nullable=False, default="1.0")
    granted_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="consent")

    def __repr__(self) -> str:
        return f"<Consent user_id={self.user_id} version={self.consent_version!r}>"
