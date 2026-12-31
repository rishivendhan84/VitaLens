"""Tests for the diary endpoints (/api/diary)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.models.scan import Scan, ScanStatus
from app.services.day_bounds import utc_bounds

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
    assert [s["total_calories"] for s in body["scans"]] == [425.0]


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


def test_scans_are_split_at_utc_midnight(
    client: TestClient, auth_headers, test_user, db
) -> None:
    day = datetime(2026, 3, 10, tzinfo=timezone.utc)
    times = {
        1.0: day - timedelta(seconds=1),
        2.0: day + timedelta(seconds=1),
        3.0: day + timedelta(hours=23, minutes=59, seconds=59),
        4.0: day + timedelta(days=1, seconds=1),
    }
    for calories, created in times.items():
        db.add(
            Scan(
                user_id=test_user.id,
                status=ScanStatus.complete,
                total_calories=calories,
                created_at=created,
            )
        )
    db.add(
        Scan(
            user_id=test_user.id,
            status=ScanStatus.processing,
            created_at=day + timedelta(hours=5),
        )
    )
    db.commit()

    body = client.get("/api/diary/2026-03-10", headers=auth_headers).json()
    assert [s["total_calories"] for s in body["scans"]] == [2.0, 3.0]
    assert body["scan_count"] == 2

    days = client.get(
        "/api/diary/range",
        headers=auth_headers,
        params={"start": "2026-03-09", "end": "2026-03-10"},
    ).json()["days"]
    assert [(d["log_date"], d["total_calories"]) for d in days] == [
        ("2026-03-09", 1.0),
        ("2026-03-10", 5.0),
    ]


def test_utc_bounds_cover_whole_days() -> None:
    start, end = utc_bounds(datetime(2026, 2, 27).date(), datetime(2026, 2, 28).date())
    assert start == datetime(2026, 2, 27, tzinfo=timezone.utc)
    assert end == datetime(2026, 3, 1, tzinfo=timezone.utc)
