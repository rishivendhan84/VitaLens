"""Tests for the consent endpoints (/consent)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_get_consent_requires_auth(client: TestClient) -> None:
    assert client.get("/consent/").status_code == 401


def test_post_consent_requires_auth(client: TestClient) -> None:
    resp = client.post(
        "/consent/",
        json={
            "data_processing_opt_in": True,
            "model_training_opt_in": True,
        },
    )
    assert resp.status_code == 401


def test_get_consent_default(client: TestClient, auth_headers) -> None:
    """A freshly registered test user has a default consent row (all False)."""
    resp = client.get("/consent/", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["data_processing_opt_in"] is False
    assert body["model_training_opt_in"] is False
    assert body["consent_version"] == "1.0"


def test_update_consent_opt_in(client: TestClient, auth_headers) -> None:
    resp = client.post(
        "/consent/",
        headers=auth_headers,
        json={
            "data_processing_opt_in": True,
            "model_training_opt_in": True,
            "consent_version": "2.0",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["data_processing_opt_in"] is True
    assert body["model_training_opt_in"] is True
    assert body["consent_version"] == "2.0"
    assert body["granted_at"] is not None

    # Re-read to confirm persistence.
    again = client.get("/consent/", headers=auth_headers)
    assert again.json()["data_processing_opt_in"] is True


def test_update_consent_opt_out_sets_revoked(client: TestClient, auth_headers) -> None:
    # Opt in first.
    client.post(
        "/consent/",
        headers=auth_headers,
        json={"data_processing_opt_in": True, "model_training_opt_in": True},
    )
    # Then withdraw all consent.
    resp = client.post(
        "/consent/",
        headers=auth_headers,
        json={"data_processing_opt_in": False, "model_training_opt_in": False},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["data_processing_opt_in"] is False
    assert body["revoked_at"] is not None
