"""Tests for request rate limits."""

from __future__ import annotations

from fastapi.testclient import TestClient

_BAD_LOGIN = {"email": "tester@example.com", "password": "wrong-password"}


def test_login_attempts_are_limited(client: TestClient, test_user) -> None:
    codes = [client.post("/auth/login", json=_BAD_LOGIN).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]

    # The right password is refused too, so guessing cannot simply continue.
    good = {**_BAD_LOGIN, "password": "password123"}
    resp = client.post("/auth/login", json=good)
    assert resp.status_code == 429
    assert resp.json()["error"]["code"] == "RATE_LIMITED"


def test_register_and_refresh_are_limited(client: TestClient) -> None:
    codes = [
        client.post(
            "/auth/register",
            json={"email": f"u{n}@example.com", "password": "password123"},
        ).status_code
        for n in range(6)
    ]
    assert codes == [201] * 5 + [429]

    codes = [
        client.post("/auth/refresh", json={"refresh_token": "bad"}).status_code
        for _ in range(31)
    ]
    assert codes == [401] * 30 + [429]


def test_scans_are_limited_per_user(
    client: TestClient, consenting_headers, paid_auth_headers
) -> None:
    def scan(headers: dict[str, str]) -> int:
        files = {"image": ("meal.txt", b"x", "text/plain")}
        return client.post("/api/scans", headers=headers, files=files).status_code

    assert [scan(consenting_headers) for _ in range(11)] == [422] * 10 + [429]
    assert scan(paid_auth_headers) != 429  # another user is unaffected
