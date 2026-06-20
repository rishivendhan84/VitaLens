"""FoodItem model: one identified food within a scan, grounded against USDA data.

Effective macros = base macros x estimated_portion x portion_multiplier.
Every user correction (``was_corrected``) is clean training/moat data.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    pass


class FoodItem(Base, TimestampMixin):
    """A single food line item within a scan."""

    __tablename__ = "food_items"

    id = Column(Integer, primary_key=True, index=True)
    scan_id = Column(
        Integer,
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    name = Column(String(255), nullable=False)
    # USDA FoodData Central ID; NULL if no DB match was found.
    fdc_id = Column(String(50), nullable=True, index=True)

    # Base macros per base serving, fetched from the nutrition DB.
    base_calories = Column(Float, default=0.0, nullable=False)
    base_protein = Column(Float, default=0.0, nullable=False)
    base_carbs = Column(Float, default=0.0, nullable=False)
    base_fat = Column(Float, default=0.0, nullable=False)

    # LLM portion estimate (e.g. number of base servings).
    estimated_portion = Column(Float, default=1.0, nullable=False)
    # User correction stepper: 0.5 / 1 / 1.5 / 2.
    portion_multiplier = Column(Float, default=1.0, nullable=False)
    was_corrected = Column(Boolean, default=False, nullable=False)

    scan = relationship("Scan", back_populates="food_items")

    def __repr__(self) -> str:
        return f"<FoodItem id={self.id} scan_id={self.scan_id} name={self.name!r}>"
