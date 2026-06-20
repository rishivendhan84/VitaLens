"""Pydantic schemas for the Scan & Macro Breakdown module."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# Allowed portion-stepper values (1/2x, 1x, 1.5x, 2x).
PortionMultiplier = Literal[0.5, 1.0, 1.5, 2.0]


class FoodItemResponse(BaseModel):
    """A single food line item with base + effective macros."""

    id: int
    name: str
    fdc_id: str | None = None

    base_calories: float
    base_protein: float
    base_carbs: float
    base_fat: float

    estimated_portion: float
    portion_multiplier: float
    was_corrected: bool

    # Effective macros = base x estimated_portion x portion_multiplier.
    effective_calories: float
    effective_protein: float
    effective_carbs: float
    effective_fat: float

    model_config = {"from_attributes": True}


class ScanResponse(BaseModel):
    """A scan with its DB-grounded macro totals and food items."""

    id: int
    user_id: int
    image_url: str | None = None
    vision_model: str | None = None
    status: str

    total_calories: float
    total_protein: float
    total_carbs: float
    total_fat: float

    created_at: datetime
    food_items: list[FoodItemResponse] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class ScanListResponse(BaseModel):
    """Paginated list of scans."""

    items: list[ScanResponse]
    total: int
    skip: int
    limit: int


class PortionUpdateRequest(BaseModel):
    """Payload to correct a food item's portion multiplier."""

    portion_multiplier: PortionMultiplier


class QuotaResponse(BaseModel):
    """Remaining scans today vs. the user's tier cap."""

    tier: str
    used_today: int
    daily_cap: int | None = None  # None => unlimited (paid tier).
    remaining: int | None = None  # None => unlimited.
    unlimited: bool = False
