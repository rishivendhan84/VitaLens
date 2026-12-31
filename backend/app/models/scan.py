"""Scan model: a single meal-photo scan and its DB-grounded macro totals."""

from __future__ import annotations

import enum
from typing import TYPE_CHECKING

from sqlalchemy import Column, Enum, Float, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.database import Base
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    pass


class ScanStatus(str, enum.Enum):
    """Lifecycle state of the hybrid vision -> nutrition pipeline."""

    processing = "processing"
    complete = "complete"
    failed = "failed"


class Scan(Base, TimestampMixin):
    """A meal photo scanned into a structured macro breakdown."""

    __tablename__ = "scans"
    __table_args__ = (
        Index("ix_scans_user_id_created_at", "user_id", "created_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    image_url = Column(String(1024), nullable=True)
    vision_model = Column(String(100), nullable=True)
    # Original LLM JSON preserved for moat/audit; computed totals are DB-grounded.
    raw_llm_response = Column(JSONB, nullable=True)
    status = Column(
        Enum(ScanStatus, name="scan_status"),
        default=ScanStatus.processing,
        nullable=False,
        index=True,
    )

    total_calories = Column(Float, default=0.0, nullable=False)
    total_protein = Column(Float, default=0.0, nullable=False)
    total_carbs = Column(Float, default=0.0, nullable=False)
    total_fat = Column(Float, default=0.0, nullable=False)

    user = relationship("User", back_populates="scans")
    food_items = relationship(
        "FoodItem",
        back_populates="scan",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Scan id={self.id} user_id={self.user_id} status={self.status}>"
