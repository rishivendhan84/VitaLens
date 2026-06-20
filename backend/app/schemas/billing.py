"""Pydantic schemas for the billing / subscription module."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.models.subscription import SubscriptionTier


class CheckoutResponse(BaseModel):
    """Response carrying the Stripe Checkout Session redirect URL."""

    url: str


class PortalResponse(BaseModel):
    """Response carrying the Stripe billing-portal redirect URL."""

    url: str


class SubscriptionResponse(BaseModel):
    """Current subscription state for the authenticated user."""

    tier: SubscriptionTier
    status: str | None = None
    current_period_end: datetime | None = None

    model_config = {"from_attributes": True}
