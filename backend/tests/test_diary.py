"""Tests for the diary endpoints (/api/diary)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

_FAKE_IMAGE = b"\x89PNG\r\n\x1a\n-fake-image-bytes-for-testing"


@pytest.fixture
def auth_headers(consenting_headers: dict[str, str]) -> dict[str, str]:
    """Scanning needs consent, so this module's user has opted in."""
    return consenting_headers


def _upload(client: TestClient, headers: dict[str, str]):
    return client.post(
        "/api/scans",
        headers=headers,
        files={"image": ("meal.png", _FAKE_IMAGE, "image/png")},
    )


def _today_str() -> str:
    return datetime.now(timezone.utc).date().isoformat()


# --------------------------------------------------------------------------- #
# Auth                                                                          #
# --------------------------------------------------------------------------- #
def test_diary_requires_auth(client: TestClient) -> None:
    assert client.get("/api/diary").status_code == 401


# --------------------------------------------------------------------------- #
# Today                                                                         #
# --------------------------------------------------------------------------- #
def test_today_empty_zeros(client: TestClient, auth_headers) -> None:
    resp = client.get("/api/diary", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total_calories"] == 0.0
    assert body["total_protein"] == 0.0
    assert body["scan_count"] == 0
    assert body["scans"] == []


def test_today_after_scan(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    _upload(client, auth_headers)
    resp = client.get("/api/diary", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # Aggregates are driven by the stored DailyLog (maintained by scan_service)
    # and are backend-portable.
    assert body["scan_count"] == 1
    assert body["total_calories"] == 425.0
    # NOTE: the per-scan list comes from ``cast(Scan.created_at, Date)`` which is
    # only reliable on Postgres; SQLite has no native DATE cast, so the embedded
    # ``scans`` list is not asserted here. See the README/coverage note.


# --------------------------------------------------------------------------- #
# Specific day                                                                 #
# --------------------------------------------------------------------------- #
def test_specific_day_empty_zeros(client: TestClient, auth_headers) -> None:
    some_day = "2020-01-15"
    resp = client.get(f"/api/diary/{some_day}", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["log_date"] == some_day
    assert body["total_calories"] == 0.0
    assert body["scan_count"] == 0


def test_specific_day_today(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    _upload(client, auth_headers)
    resp = client.get(f"/api/diary/{_today_str()}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["scan_count"] == 1


# --------------------------------------------------------------------------- #
# Range                                                                        #
# --------------------------------------------------------------------------- #
def test_range_includes_today(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    _upload(client, auth_headers)
    today = datetime.now(timezone.utc).date()
    start = (today - timedelta(days=2)).isoformat()
    end = (today + timedelta(days=1)).isoformat()

    resp = client.get(
        "/api/diary/range",
        headers=auth_headers,
        params={"start": start, "end": end},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["start"] == start
    assert body["end"] == end
    # Only days with data are returned -> exactly today.
    assert len(body["days"]) == 1
    assert body["days"][0]["scan_count"] == 1


def test_range_empty_window(client: TestClient, auth_headers) -> None:
    resp = client.get(
        "/api/diary/range",
        headers=auth_headers,
        params={"start": "2019-01-01", "end": "2019-01-31"},
    )
    assert resp.status_code == 200
    assert resp.json()["days"] == []


def test_range_inverted_rejected(client: TestClient, auth_headers) -> None:
    resp = client.get(
        "/api/diary/range",
        headers=auth_headers,
        params={"start": "2024-02-01", "end": "2024-01-01"},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"
