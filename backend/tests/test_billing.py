"""Tests for the billing endpoints (/api/billing).

All Stripe access is mocked via the ``mock_stripe`` fixture; the bad-signature
test instead drives the real signature-verification seam to assert rejection.
"""

from __future__ import annotations

import json

import stripe
from fastapi.testclient import TestClient


# --------------------------------------------------------------------------- #
# Auth                                                                          #
# --------------------------------------------------------------------------- #
def test_checkout_requires_auth(client: TestClient) -> None:
    assert client.post("/api/billing/checkout").status_code == 401


def test_subscription_requires_auth(client: TestClient) -> None:
    assert client.get("/api/billing/subscription").status_code == 401


# --------------------------------------------------------------------------- #
# Checkout / portal                                                            #
# --------------------------------------------------------------------------- #
def test_create_checkout_session(
    client: TestClient, auth_headers, mock_stripe
) -> None:
    resp = client.post("/api/billing/checkout", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["url"].startswith("https://checkout.stripe.test/")


def test_create_portal_session(
    client: TestClient, auth_headers, mock_stripe
) -> None:
    resp = client.post("/api/billing/portal", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["url"].startswith("https://billing.stripe.test/")


# --------------------------------------------------------------------------- #
# Subscription fetch                                                           #
# --------------------------------------------------------------------------- #
def test_get_subscription_defaults_free(
    client: TestClient, auth_headers
) -> None:
    resp = client.get("/api/billing/subscription", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["tier"] == "free"


def test_get_subscription_paid(
    client: TestClient, paid_auth_headers
) -> None:
    resp = client.get("/api/billing/subscription", headers=paid_auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["tier"] == "paid"
    assert body["status"] == "active"


# --------------------------------------------------------------------------- #
# Webhook                                                                       #
# --------------------------------------------------------------------------- #
def test_webhook_missing_signature(client: TestClient) -> None:
    resp = client.post("/api/billing/webhook", content=b"{}")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_webhook_bad_signature_rejected(
    client: TestClient, monkeypatch
) -> None:
    """A forged signature must be rejected by the verification seam."""

    def _raise(*args, **kwargs):
        raise stripe.error.SignatureVerificationError("bad sig", "sig-header")

    monkeypatch.setattr(stripe.Webhook, "construct_event", _raise)

    resp = client.post(
        "/api/billing/webhook",
        content=b'{"type": "checkout.session.completed"}',
        headers={"Stripe-Signature": "t=1,v1=forged"},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_webhook_checkout_completed_upgrades(
    client: TestClient, auth_headers, mock_stripe
) -> None:
    """A verified checkout.session.completed event upgrades the user to paid."""
    # First, create a checkout session so the user has a Stripe customer id
    # (cus_test_123 per the mock_stripe fixture).
    client.post("/api/billing/checkout", headers=auth_headers)

    event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "customer": "cus_test_123",
                "subscription": "sub_test_123",
            }
        },
    }
    resp = client.post(
        "/api/billing/webhook",
        content=json.dumps(event).encode(),
        headers={"Stripe-Signature": "t=1,v1=valid"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"received": True, "type": "checkout.session.completed"}

    # The user should now read as paid.
    sub = client.get("/api/billing/subscription", headers=auth_headers)
    assert sub.json()["tier"] == "paid"


def test_webhook_unknown_customer_ignored(
    client: TestClient, mock_stripe
) -> None:
    """An event for an unknown Stripe customer is accepted but is a no-op."""
    event = {
        "type": "customer.subscription.deleted",
        "data": {"object": {"customer": "cus_nonexistent", "status": "canceled"}},
    }
    resp = client.post(
        "/api/billing/webhook",
        content=json.dumps(event).encode(),
        headers={"Stripe-Signature": "t=1,v1=valid"},
    )
    assert resp.status_code == 200
    assert resp.json()["received"] is True
