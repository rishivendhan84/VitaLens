"""Tests for the authentication endpoints (/auth)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import TEST_USER_EMAIL, TEST_USER_PASSWORD


def test_register_success(client: TestClient) -> None:
    resp = client.post(
        "/auth/register",
        json={
            "email": "new@example.com",
            "password": "password123",
            "full_name": "New User",
            "data_processing_opt_in": True,
            "model_training_opt_in": False,
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["email"] == "new@example.com"
    assert body["tier"] == "free"
    assert body["consent"]["data_processing_opt_in"] is True


def test_register_duplicate_conflict(client: TestClient, test_user) -> None:
    resp = client.post(
        "/auth/register",
        json={"email": TEST_USER_EMAIL, "password": "password123"},
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"


def test_register_invalid_password(client: TestClient) -> None:
    resp = client.post(
        "/auth/register",
        json={"email": "short@example.com", "password": "short"},
    )
    assert resp.status_code == 422


def test_login_success(client: TestClient, test_user) -> None:
    resp = client.post(
        "/auth/login",
        json={"email": TEST_USER_EMAIL, "password": TEST_USER_PASSWORD},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "access_token" in body
    assert "refresh_token" in body
    assert body["token_type"] == "bearer"


def test_login_bad_password(client: TestClient, test_user) -> None:
    resp = client.post(
        "/auth/login",
        json={"email": TEST_USER_EMAIL, "password": "wrong-password"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHORIZED"


def test_login_unknown_email(client: TestClient) -> None:
    resp = client.post(
        "/auth/login",
        json={"email": "nobody@example.com", "password": "password123"},
    )
    assert resp.status_code == 401


def test_refresh_success(client: TestClient, test_user) -> None:
    login = client.post(
        "/auth/login",
        json={"email": TEST_USER_EMAIL, "password": TEST_USER_PASSWORD},
    )
    refresh_token = login.json()["refresh_token"]

    resp = client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "access_token" in body
    assert "refresh_token" in body


def test_refresh_rejects_access_token(client: TestClient, test_user) -> None:
    """An access token must not be accepted where a refresh token is required."""
    login = client.post(
        "/auth/login",
        json={"email": TEST_USER_EMAIL, "password": TEST_USER_PASSWORD},
    )
    access_token = login.json()["access_token"]

    resp = client.post("/auth/refresh", json={"refresh_token": access_token})
    assert resp.status_code == 401


def test_refresh_invalid_token(client: TestClient) -> None:
    resp = client.post("/auth/refresh", json={"refresh_token": "not-a-jwt"})
    assert resp.status_code == 401


def test_me_unauthorized(client: TestClient) -> None:
    assert client.get("/auth/me").status_code == 401


def test_me_invalid_token(client: TestClient) -> None:
    resp = client.get(
        "/auth/me", headers={"Authorization": "Bearer garbage.token.value"}
    )
    assert resp.status_code == 401


def test_me_authorized(client: TestClient, auth_headers) -> None:
    resp = client.get("/auth/me", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["email"] == TEST_USER_EMAIL
    assert body["tier"] == "free"


def test_me_uses_one_query(client, auth_headers, db) -> None:
    """Subscription and consent load together with the user."""
    from sqlalchemy import event

    db.expunge_all()
    statements: list[str] = []

    def _record(conn, cursor, statement, *args):  # noqa: ANN001
        statements.append(statement)

    bind = db.get_bind()
    event.listen(bind, "before_cursor_execute", _record)
    try:
        assert client.get("/auth/me", headers=auth_headers).status_code == 200
    finally:
        event.remove(bind, "before_cursor_execute", _record)
    assert len(statements) == 1, statements
