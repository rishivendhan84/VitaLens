"""Tests for the scan pipeline endpoints (/api/scans).

External seams (vision LLM + USDA nutrition) are mocked via the ``mock_vision``
and ``mock_nutrition`` fixtures so the hybrid pipeline runs deterministically
without network access.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.models.scan import Scan, ScanStatus
from app.services import quota_service

# A 1x1 PNG is unnecessary because vision is mocked; any non-empty bytes work.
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


# --------------------------------------------------------------------------- #
# Auth                                                                          #
# --------------------------------------------------------------------------- #
def test_scan_requires_auth(client: TestClient) -> None:
    resp = client.post(
        "/api/scans",
        files={"image": ("meal.png", _FAKE_IMAGE, "image/png")},
    )
    assert resp.status_code == 401


# --------------------------------------------------------------------------- #
# Create / pipeline                                                            #
# --------------------------------------------------------------------------- #
def test_create_scan_runs_pipeline(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    resp = _upload(client, auth_headers)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "complete"
    assert len(body["food_items"]) == 2

    # Macro grounding: chicken (165 x 1) + rice (130 x 2) = 165 + 260 = 425.
    assert body["total_calories"] == 425.0
    # Protein: 31 x 1 + 2.7 x 2 = 31 + 5.4 = 36.4.
    assert round(body["total_protein"], 1) == 36.4

    names = {item["name"] for item in body["food_items"]}
    assert names == {"grilled chicken", "white rice"}


def test_create_scan_rejects_bad_mime(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    resp = client.post(
        "/api/scans",
        headers=auth_headers,
        files={"image": ("meal.txt", b"hello", "text/plain")},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_create_scan_rejects_empty_image(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    resp = client.post(
        "/api/scans",
        headers=auth_headers,
        files={"image": ("meal.png", b"", "image/png")},
    )
    assert resp.status_code == 422


# --------------------------------------------------------------------------- #
# Quota enforcement                                                           #
# --------------------------------------------------------------------------- #
def test_free_tier_quota_enforced(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    """Free tier cap is 3/day; the 4th scan is rejected with 403."""
    for _ in range(3):
        assert _upload(client, auth_headers).status_code == 201

    resp = _upload(client, auth_headers)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_quota_endpoint_reflects_usage(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    before = client.get("/api/scans/quota", headers=auth_headers).json()
    assert before["tier"] == "free"
    assert before["daily_cap"] == 3
    assert before["remaining"] == 3
    assert before["unlimited"] is False

    _upload(client, auth_headers)

    after = client.get("/api/scans/quota", headers=auth_headers).json()
    assert after["used_today"] == 1
    assert after["remaining"] == 2


def test_paid_tier_unlimited_quota(
    client: TestClient, paid_auth_headers, mock_vision, mock_nutrition
) -> None:
    quota = client.get("/api/scans/quota", headers=paid_auth_headers).json()
    assert quota["tier"] == "paid"
    assert quota["unlimited"] is True
    assert quota["remaining"] is None


# --------------------------------------------------------------------------- #
# Portion update / recompute                                                  #
# --------------------------------------------------------------------------- #
def test_portion_update_recomputes(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    scan = _upload(client, auth_headers).json()
    scan_id = scan["id"]
    # Pick the chicken item (estimated_portion 1.0, base_calories 165).
    chicken = next(i for i in scan["food_items"] if i["name"] == "grilled chicken")
    item_id = chicken["id"]

    resp = client.patch(
        f"/api/scans/{scan_id}/items/{item_id}",
        headers=auth_headers,
        json={"portion_multiplier": 2.0},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    updated = next(i for i in body["food_items"] if i["id"] == item_id)
    assert updated["portion_multiplier"] == 2.0
    assert updated["was_corrected"] is True
    # Chicken effective calories now 165 x 1 x 2 = 330; rice unchanged 260.
    assert updated["effective_calories"] == 330.0
    assert body["total_calories"] == 330.0 + 260.0


def test_portion_update_unknown_item_404(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    scan = _upload(client, auth_headers).json()
    resp = client.patch(
        f"/api/scans/{scan['id']}/items/999999",
        headers=auth_headers,
        json={"portion_multiplier": 1.5},
    )
    assert resp.status_code == 404


def test_portion_update_rejects_invalid_multiplier(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    scan = _upload(client, auth_headers).json()
    item_id = scan["food_items"][0]["id"]
    resp = client.patch(
        f"/api/scans/{scan['id']}/items/{item_id}",
        headers=auth_headers,
        json={"portion_multiplier": 3.0},  # not in the allowed stepper set
    )
    assert resp.status_code == 422


# --------------------------------------------------------------------------- #
# List / get / delete + ownership                                             #
# --------------------------------------------------------------------------- #
def test_list_scans(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    _upload(client, auth_headers)
    _upload(client, auth_headers)

    resp = client.get("/api/scans", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 2
    assert len(body["items"]) == 2


def test_get_scan(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    created = _upload(client, auth_headers).json()
    resp = client.get(f"/api/scans/{created['id']}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == created["id"]


def test_get_missing_scan_404(client: TestClient, auth_headers) -> None:
    resp = client.get("/api/scans/424242", headers=auth_headers)
    assert resp.status_code == 404


def test_delete_scan(
    client: TestClient, auth_headers, mock_vision, mock_nutrition
) -> None:
    created = _upload(client, auth_headers).json()
    resp = client.delete(f"/api/scans/{created['id']}", headers=auth_headers)
    assert resp.status_code == 204

    # Subsequent fetch should 404.
    assert client.get(
        f"/api/scans/{created['id']}", headers=auth_headers
    ).status_code == 404


def test_ownership_isolation(
    client: TestClient,
    auth_headers,
    paid_auth_headers,
    mock_vision,
    mock_nutrition,
) -> None:
    """A user cannot read/delete another user's scan."""
    created = _upload(client, auth_headers).json()
    scan_id = created["id"]

    # The paid user (different account) must not see it.
    assert client.get(
        f"/api/scans/{scan_id}", headers=paid_auth_headers
    ).status_code == 404
    assert client.delete(
        f"/api/scans/{scan_id}", headers=paid_auth_headers
    ).status_code == 404


# --------------------------------------------------------------------------- #
# Consent enforcement                                                         #
# --------------------------------------------------------------------------- #
def _set_consent(client: TestClient, headers, *, processing: bool, training: bool):
    resp = client.post(
        "/consent/",
        headers=headers,
        json={
            "data_processing_opt_in": processing,
            "model_training_opt_in": training,
        },
    )
    assert resp.status_code == 200, resp.text


@pytest.fixture
def vision_calls(monkeypatch: pytest.MonkeyPatch) -> list[bytes]:
    """Record every image that would leave for the vision provider."""
    from app.services.vision_service import VisionService

    calls: list[bytes] = []

    async def _record(self, image_bytes, mime_type="image/jpeg"):  # noqa: ANN001
        calls.append(image_bytes)
        return []

    monkeypatch.setattr(VisionService, "identify_foods", _record)
    return calls


def test_scan_without_any_consent_row_is_refused(
    client: TestClient, paid_auth_headers, db, vision_calls
) -> None:
    """The paid user never recorded consent, so nothing may be processed."""
    resp = _upload(client, paid_auth_headers)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "CONSENT_REQUIRED"
    assert vision_calls == []
    assert db.query(Scan).count() == 0


def test_scan_after_consent_withdrawn_is_refused(
    client: TestClient, auth_headers, db, vision_calls
) -> None:
    _set_consent(client, auth_headers, processing=False, training=True)
    resp = _upload(client, auth_headers)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "CONSENT_REQUIRED"
    assert vision_calls == []
    assert db.query(Scan).count() == 0


@pytest.mark.parametrize("training", [False, True])
def test_raw_model_output_kept_only_with_training_consent(
    client: TestClient, auth_headers, db, mock_vision, mock_nutrition, training
) -> None:
    _set_consent(client, auth_headers, processing=True, training=training)
    scan_id = _upload(client, auth_headers).json()["id"]
    raw = db.get(Scan, scan_id).raw_llm_response
    assert (raw is not None) is training


# --------------------------------------------------------------------------- #
# Quota accounting                                                            #
# --------------------------------------------------------------------------- #
def test_failed_scans_do_not_use_the_quota(
    client: TestClient, auth_headers, db, monkeypatch, mock_nutrition
) -> None:
    from app.exceptions import AppException
    from app.services.vision_service import VisionService

    async def _fail(self, image_bytes, mime_type="image/jpeg"):  # noqa: ANN001
        raise AppException("Vision provider is down", "VISION_ERROR", 502)

    monkeypatch.setattr(VisionService, "identify_foods", _fail)
    for _ in range(4):
        assert _upload(client, auth_headers).status_code == 502

    assert [s.status for s in db.query(Scan)] == [ScanStatus.failed] * 4
    quota = client.get("/api/scans/quota", headers=auth_headers).json()
    assert (quota["used_today"], quota["remaining"]) == (0, 3)


def test_scan_in_progress_holds_its_place(
    client: TestClient, auth_headers, db, monkeypatch, mock_nutrition
) -> None:
    """The scan is saved before the slow vision call, so parallel ones see it."""
    from app.services.vision_service import VisionService

    seen: list[int] = []

    async def _look(self, image_bytes, mime_type="image/jpeg"):  # noqa: ANN001
        db.rollback()  # drops anything that was not committed
        seen.append(quota_service.count_scans_today(db, db.query(Scan).one().user_id))
        return []

    monkeypatch.setattr(VisionService, "identify_foods", _look)
    assert _upload(client, auth_headers).status_code == 201
    assert seen == [1]


def test_interrupted_scan_stops_counting(db, test_user) -> None:
    now = datetime.now(timezone.utc)
    stale = now - quota_service.STALE_SCAN_AFTER - timedelta(minutes=1)
    for created in (now, stale):
        db.add(
            Scan(
                user_id=test_user.id,
                status=ScanStatus.processing,
                created_at=created,
            )
        )
    db.commit()
    assert quota_service.count_scans_today(db, test_user.id) == 1
