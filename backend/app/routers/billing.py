"""Billing endpoints: Stripe checkout, customer portal, webhook, and status."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.billing import (
    CheckoutResponse,
    PortalResponse,
    SubscriptionResponse,
)
from app.services import billing_service

logger = logging.getLogger("vitalens.routers.billing")

router = APIRouter(prefix="/api/billing", tags=["billing"])


@router.post("/checkout", response_model=CheckoutResponse)
async def create_checkout(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CheckoutResponse:
    """Create a Stripe Checkout Session to upgrade the user to the paid tier."""
    url = billing_service.create_checkout_session(db, current_user)
    return CheckoutResponse(url=url)


@router.post("/portal", response_model=PortalResponse)
async def create_portal(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PortalResponse:
    """Create a Stripe billing-portal session for the authenticated user."""
    url = billing_service.create_portal_session(db, current_user)
    return PortalResponse(url=url)


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Receive Stripe webhooks and sync subscription state.

    No auth: authenticity is established by verifying the ``Stripe-Signature``
    header against ``STRIPE_WEBHOOK_SECRET`` inside the service. The raw request
    body is required for signature verification, so it is read directly here.
    """
    payload = await request.body()
    return billing_service.handle_webhook(db, payload, stripe_signature)


@router.get("/subscription", response_model=SubscriptionResponse)
async def get_subscription(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SubscriptionResponse:
    """Return the current user's subscription tier and status."""
    subscription = billing_service.get_subscription(db, current_user)
    return SubscriptionResponse.model_validate(subscription)
