"""Billing business logic backed by the Stripe SDK.

Handles Stripe Checkout (upgrade to paid), the customer billing portal, and
webhook-driven synchronisation of the local :class:`Subscription` row.

All direct Stripe SDK access is funnelled through small wrapper functions
(``_stripe``, ``_create_customer``, ``_create_checkout_session``,
``_create_portal_session``, ``_construct_event``) so tests can monkeypatch them
without hitting the network.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

import stripe

from app.config import settings
from app.exceptions import AppException, ValidationError
from app.models.subscription import Subscription, SubscriptionTier
from app.models.user import User

logger = logging.getLogger("vitalens.services.billing")

# Checkout payment states that grant access. Stripe reports "unpaid" when a
# delayed payment method (e.g. a bank debit) has not settled yet.
_SETTLED_PAYMENT_STATUSES = {"paid", "no_payment_required"}


# --------------------------------------------------------------------------- #
# Stripe SDK wrappers (mockable seams for tests)
# --------------------------------------------------------------------------- #
def _stripe() -> Any:
    """Return the configured Stripe SDK module.

    Reads the secret key from settings on every call so configuration changes
    (and test patching) are respected.
    """
    stripe.api_key = settings.STRIPE_SECRET_KEY
    return stripe


def _create_customer(email: str | None, user_id: int) -> str:
    """Create a Stripe customer and return its id."""
    customer = _stripe().Customer.create(
        email=email,
        metadata={"user_id": str(user_id)},
    )
    return customer["id"]


def _create_checkout_session(customer_id: str, success_url: str, cancel_url: str) -> Any:
    """Create a subscription-mode Checkout Session for the paid price."""
    return _stripe().checkout.Session.create(
        mode="subscription",
        customer=customer_id,
        line_items=[{"price": settings.STRIPE_PRICE_ID_PAID, "quantity": 1}],
        success_url=success_url,
        cancel_url=cancel_url,
    )


def _create_portal_session(customer_id: str, return_url: str) -> Any:
    """Create a Stripe billing-portal session."""
    return _stripe().billing_portal.Session.create(
        customer=customer_id,
        return_url=return_url,
    )


def _construct_event(payload: bytes, sig_header: str) -> Any:
    """Verify the webhook signature and return the parsed event.

    Raises :class:`ValidationError` if the signature is missing/invalid so the
    router never trusts an unsigned payload.
    """
    try:
        return _stripe().Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
    except ValueError as exc:  # malformed payload
        logger.warning("Stripe webhook payload could not be parsed: %s", exc)
        raise ValidationError("Invalid webhook payload") from exc
    except stripe.error.SignatureVerificationError as exc:  # bad/forged signature
        logger.warning("Stripe webhook signature verification failed: %s", exc)
        raise ValidationError("Invalid webhook signature") from exc


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _frontend_base_url() -> str:
    """Return the frontend base URL used for redirect/return URLs."""
    origins = settings.ALLOWED_ORIGINS
    return origins[0] if origins else "http://localhost:3000"


def _get_or_create_subscription(db: Any, user: User) -> Subscription:
    """Return the user's subscription row, creating a free-tier one if absent."""
    subscription = (
        db.query(Subscription).filter(Subscription.user_id == user.id).first()
    )
    if subscription is None:
        subscription = Subscription(user_id=user.id, tier=SubscriptionTier.free)
        db.add(subscription)
        db.commit()
        db.refresh(subscription)
    return subscription


def _ensure_stripe_customer(db: Any, user: User) -> Subscription:
    """Ensure the user has a Stripe customer id, creating one if needed."""
    subscription = _get_or_create_subscription(db, user)
    if not subscription.stripe_customer_id:
        subscription.stripe_customer_id = _create_customer(user.email, user.id)
        db.commit()
        db.refresh(subscription)
        logger.info(
            "Created Stripe customer for user id=%s customer=%s",
            user.id,
            subscription.stripe_customer_id,
        )
    return subscription


def _to_datetime(epoch: int | None) -> dt.datetime | None:
    """Convert a Stripe unix timestamp into a timezone-aware datetime."""
    if epoch is None:
        return None
    return dt.datetime.fromtimestamp(int(epoch), tz=dt.timezone.utc)


# --------------------------------------------------------------------------- #
# Public service API
# --------------------------------------------------------------------------- #
def create_checkout_session(db: Any, user: User) -> str:
    """Create a Stripe Checkout Session for the paid plan and return its URL."""
    if not settings.STRIPE_PRICE_ID_PAID:
        raise AppException("Billing is not configured", "BILLING_NOT_CONFIGURED", 503)

    subscription = _ensure_stripe_customer(db, user)
    base = _frontend_base_url()
    session = _create_checkout_session(
        customer_id=subscription.stripe_customer_id,
        success_url=f"{base}/settings/billing?checkout=success",
        cancel_url=f"{base}/pricing?checkout=cancelled",
    )
    logger.info("Created checkout session for user id=%s", user.id)
    return session["url"]


def create_portal_session(db: Any, user: User) -> str:
    """Create a Stripe billing-portal session and return its URL."""
    subscription = _ensure_stripe_customer(db, user)
    base = _frontend_base_url()
    session = _create_portal_session(
        customer_id=subscription.stripe_customer_id,
        return_url=f"{base}/settings/billing",
    )
    logger.info("Created billing-portal session for user id=%s", user.id)
    return session["url"]


def get_subscription(db: Any, user: User) -> Subscription:
    """Return the user's subscription, defaulting to a free-tier row."""
    return _get_or_create_subscription(db, user)


# --------------------------------------------------------------------------- #
# Webhook handling
# --------------------------------------------------------------------------- #
def _subscription_by_customer(db: Any, customer_id: str | None) -> Subscription | None:
    """Look up a local subscription row by Stripe customer id."""
    if not customer_id:
        return None
    return (
        db.query(Subscription)
        .filter(Subscription.stripe_customer_id == customer_id)
        .first()
    )


def _apply_subscription_object(
    db: Any, sub_obj: dict[str, Any], *, active: bool
) -> None:
    """Sync a local Subscription row from a Stripe subscription object."""
    customer_id = sub_obj.get("customer")
    subscription = _subscription_by_customer(db, customer_id)
    if subscription is None:
        logger.warning(
            "Webhook for unknown Stripe customer=%s; ignoring", customer_id
        )
        return

    subscription.stripe_subscription_id = sub_obj.get("id")
    subscription.status = sub_obj.get("status")
    subscription.current_period_end = _to_datetime(sub_obj.get("current_period_end"))
    subscription.tier = SubscriptionTier.paid if active else SubscriptionTier.free

    db.commit()
    logger.info(
        "Synced subscription user_id=%s tier=%s status=%s",
        subscription.user_id,
        subscription.tier,
        subscription.status,
    )


def _handle_checkout_completed(db: Any, data_object: dict[str, Any]) -> None:
    """Upgrade the customer once their checkout payment has settled.

    Used for ``checkout.session.completed`` and for
    ``checkout.session.async_payment_succeeded``, which Stripe sends when a
    delayed payment clears.
    """
    payment_status = data_object.get("payment_status")
    if payment_status not in _SETTLED_PAYMENT_STATUSES:
        logger.info(
            "Checkout for customer=%s not upgraded; payment_status=%s",
            data_object.get("customer"),
            payment_status,
        )
        return

    customer_id = data_object.get("customer")
    subscription = _subscription_by_customer(db, customer_id)
    if subscription is None:
        logger.warning(
            "Checkout event for unknown customer=%s", customer_id
        )
        return

    subscription.tier = SubscriptionTier.paid
    subscription.status = "active"
    subscription_id = data_object.get("subscription")
    if subscription_id:
        subscription.stripe_subscription_id = subscription_id
    db.commit()
    logger.info("Checkout completed; user_id=%s upgraded to paid", subscription.user_id)


def handle_webhook(db: Any, payload: bytes, sig_header: str | None) -> dict[str, Any]:
    """Verify and process a Stripe webhook event, syncing subscription state.

    The signature is always verified via the wrapped ``construct_event`` before
    any payload data is trusted. Returns a small status dict for the response.
    """
    # An empty secret would make every signature check meaningless.
    if not settings.STRIPE_WEBHOOK_SECRET.strip():
        logger.error("Stripe webhook refused: STRIPE_WEBHOOK_SECRET is not set")
        raise AppException("Billing is not configured", "BILLING_NOT_CONFIGURED", 503)

    if not sig_header:
        logger.warning("Stripe webhook received without a signature header")
        raise ValidationError("Missing Stripe signature")

    event = _construct_event(payload, sig_header)
    event_type = event["type"]
    data_object = event["data"]["object"]

    if event_type in {
        "checkout.session.completed",
        "checkout.session.async_payment_succeeded",
    }:
        _handle_checkout_completed(db, data_object)
    elif event_type == "customer.subscription.updated":
        active = data_object.get("status") in {"active", "trialing", "past_due"}
        _apply_subscription_object(db, data_object, active=active)
    elif event_type == "customer.subscription.deleted":
        _apply_subscription_object(db, data_object, active=False)
    else:
        logger.debug("Ignoring unhandled Stripe event type: %s", event_type)

    return {"received": True, "type": event_type}
