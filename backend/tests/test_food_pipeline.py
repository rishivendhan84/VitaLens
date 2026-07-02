"""Tests for the upgraded food-analysis pipeline.

Covers: Nutritionix parsing + USDA fallback, the tiered vision model
selection, image preprocessing, retrying HTTP transport, and concurrent
nutrition lookups. No test touches the network — provider seams are mocked.
"""

from __future__ import annotations

import asyncio
import io

import httpx
import pytest
from PIL import Image

from app.config import settings
from app.services import http_utils
from app.services.image_service import optimize_for_vision
from app.services.nutrition_service import (
    NutritionError,
    NutritionMacros,
    NutritionService,
)
from app.services.vision_service import IdentifiedFood, VisionService

_NUTRITIONIX_PAYLOAD = {
    "foods": [
        {
            "food_name": "cheeseburger",
            "nix_item_id": "abc123",
            "nf_calories": 303.0,
            "nf_protein": 15.5,
            "nf_total_carbohydrate": 30.3,
            "nf_total_fat": 14.1,
        }
    ]
}

_USDA_PAYLOAD = {
    "foods": [
        {
            "fdcId": 555,
            "foodNutrients": [
                {"nutrientNumber": "208", "value": 100.0},
                {"nutrientNumber": "203", "value": 5.0},
                {"nutrientNumber": "205", "value": 10.0},
                {"nutrientNumber": "204", "value": 2.0},
            ],
        }
    ]
}


@pytest.fixture
def nutritionix_settings(monkeypatch: pytest.MonkeyPatch):
    """Configure Nutritionix as the primary nutrition provider."""
    monkeypatch.setattr(settings, "NUTRITION_PROVIDER", "nutritionix")
    monkeypatch.setattr(settings, "NUTRITIONIX_APP_ID", "app-id")
    monkeypatch.setattr(settings, "NUTRITIONIX_API_KEY", "app-key")


# --------------------------------------------------------------------------- #
# Nutritionix parsing                                                          #
# --------------------------------------------------------------------------- #
def test_parse_nutritionix_extracts_macros() -> None:
    macros = NutritionService._parse_nutritionix(_NUTRITIONIX_PAYLOAD)
    assert macros.fdc_id == "nix:abc123"
    assert macros.base_calories == 303.0
    assert macros.base_protein == 15.5
    assert macros.base_carbs == 30.3
    assert macros.base_fat == 14.1


def test_parse_nutritionix_uses_tag_id_when_no_item_id() -> None:
    payload = {
        "foods": [
            {
                "food_name": "apple",
                "tags": {"tag_id": "384"},
                "nf_calories": 95.0,
            }
        ]
    }
    macros = NutritionService._parse_nutritionix(payload)
    assert macros.fdc_id == "nix:384"
    assert macros.base_calories == 95.0


def test_parse_nutritionix_empty_payload() -> None:
    assert NutritionService._parse_nutritionix({}) == NutritionMacros.empty()
    assert (
        NutritionService._parse_nutritionix({"foods": []})
        == NutritionMacros.empty()
    )


# --------------------------------------------------------------------------- #
# Provider chain: Nutritionix primary, USDA fallback                           #
# --------------------------------------------------------------------------- #
def test_nutritionix_primary_hit_skips_usda(
    monkeypatch: pytest.MonkeyPatch, nutritionix_settings
) -> None:
    svc = NutritionService(api_key="usda-key")
    usda_calls = {"n": 0}

    async def _fake_nix(self, food_name):  # noqa: ANN001
        return _NUTRITIONIX_PAYLOAD

    async def _fake_usda(self, food_name):  # noqa: ANN001
        usda_calls["n"] += 1
        return _USDA_PAYLOAD

    monkeypatch.setattr(NutritionService, "_search_nutritionix", _fake_nix)
    monkeypatch.setattr(NutritionService, "_search", _fake_usda)

    macros = asyncio.run(svc.lookup("cheeseburger"))
    assert macros.fdc_id == "nix:abc123"
    assert usda_calls["n"] == 0


def test_nutritionix_error_falls_back_to_usda(
    monkeypatch: pytest.MonkeyPatch, nutritionix_settings
) -> None:
    svc = NutritionService(api_key="usda-key")

    async def _fail_nix(self, food_name):  # noqa: ANN001
        raise NutritionError("Nutritionix error (500)")

    async def _fake_usda(self, food_name):  # noqa: ANN001
        return _USDA_PAYLOAD

    monkeypatch.setattr(NutritionService, "_search_nutritionix", _fail_nix)
    monkeypatch.setattr(NutritionService, "_search", _fake_usda)

    macros = asyncio.run(svc.lookup("cheeseburger"))
    assert macros.fdc_id == "555"
    assert macros.base_calories == 100.0


def test_nutritionix_miss_falls_back_to_usda(
    monkeypatch: pytest.MonkeyPatch, nutritionix_settings
) -> None:
    svc = NutritionService(api_key="usda-key")

    async def _empty_nix(self, food_name):  # noqa: ANN001
        return {"foods": []}

    async def _fake_usda(self, food_name):  # noqa: ANN001
        return _USDA_PAYLOAD

    monkeypatch.setattr(NutritionService, "_search_nutritionix", _empty_nix)
    monkeypatch.setattr(NutritionService, "_search", _fake_usda)

    macros = asyncio.run(svc.lookup("mystery food"))
    assert macros.fdc_id == "555"


def test_nutritionix_unconfigured_uses_usda_directly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "NUTRITION_PROVIDER", "nutritionix")
    monkeypatch.setattr(settings, "NUTRITIONIX_APP_ID", "")
    monkeypatch.setattr(settings, "NUTRITIONIX_API_KEY", "")
    svc = NutritionService(api_key="usda-key")
    nix_calls = {"n": 0}

    async def _fake_nix(self, food_name):  # noqa: ANN001
        nix_calls["n"] += 1
        return _NUTRITIONIX_PAYLOAD

    async def _fake_usda(self, food_name):  # noqa: ANN001
        return _USDA_PAYLOAD

    monkeypatch.setattr(NutritionService, "_search_nutritionix", _fake_nix)
    monkeypatch.setattr(NutritionService, "_search", _fake_usda)

    macros = asyncio.run(svc.lookup("cheeseburger"))
    assert macros.fdc_id == "555"
    assert nix_calls["n"] == 0


def test_lookup_cache_is_shared_across_instances(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"n": 0}

    async def _fake_usda(self, food_name):  # noqa: ANN001
        calls["n"] += 1
        return _USDA_PAYLOAD

    monkeypatch.setattr(NutritionService, "_search", _fake_usda)

    async def _run() -> None:
        first = await NutritionService(api_key="x").lookup("Chicken Breast")
        second = await NutritionService(api_key="x").lookup("chicken breast")
        assert first == second

    asyncio.run(_run())
    assert calls["n"] == 1


# --------------------------------------------------------------------------- #
# Tiered vision model selection                                                #
# --------------------------------------------------------------------------- #
def test_for_tier_free_uses_default_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "VISION_MODEL_PREMIUM", "claude-sonnet-5")
    svc = VisionService.for_tier(premium=False)
    assert svc.model == settings.VISION_MODEL
    assert svc.provider == settings.VISION_PROVIDER


def test_for_tier_premium_uses_premium_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "VISION_PROVIDER_PREMIUM", "anthropic")
    monkeypatch.setattr(settings, "VISION_API_KEY_PREMIUM", "premium-key")
    monkeypatch.setattr(settings, "VISION_MODEL_PREMIUM", "claude-sonnet-5")
    svc = VisionService.for_tier(premium=True)
    assert svc.provider == "anthropic"
    assert svc.api_key == "premium-key"
    assert svc.model == "claude-sonnet-5"


def test_for_tier_premium_unconfigured_falls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "VISION_MODEL_PREMIUM", "")
    svc = VisionService.for_tier(premium=True)
    assert svc.model == settings.VISION_MODEL


def test_for_tier_premium_inherits_default_key_and_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "VISION_PROVIDER_PREMIUM", "")
    monkeypatch.setattr(settings, "VISION_API_KEY_PREMIUM", "")
    monkeypatch.setattr(settings, "VISION_MODEL_PREMIUM", "gemini-1.5-pro")
    svc = VisionService.for_tier(premium=True)
    assert svc.provider == settings.VISION_PROVIDER
    assert svc.api_key == settings.VISION_API_KEY
    assert svc.model == "gemini-1.5-pro"


# --------------------------------------------------------------------------- #
# Image preprocessing                                                          #
# --------------------------------------------------------------------------- #
def _png_bytes(width: int, height: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color=(200, 120, 40)).save(
        buffer, format="PNG"
    )
    return buffer.getvalue()


def test_optimize_downscales_large_images(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "VISION_MAX_IMAGE_DIM", 512)
    original = _png_bytes(2000, 1500)
    optimized, mime = optimize_for_vision(original, "image/png")
    assert mime == "image/jpeg"
    assert len(optimized) < len(original)
    with Image.open(io.BytesIO(optimized)) as img:
        assert max(img.size) <= 512


def test_optimize_passthrough_on_undecodable_bytes() -> None:
    payload = b"definitely-not-an-image"
    optimized, mime = optimize_for_vision(payload, "image/heic")
    assert optimized == payload
    assert mime == "image/heic"


def test_optimize_keeps_original_when_already_small() -> None:
    # A tiny, already-compressed JPEG should not be replaced by a larger one.
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32)).save(buffer, format="JPEG", quality=30)
    original = buffer.getvalue()
    optimized, mime = optimize_for_vision(original, "image/jpeg")
    assert len(optimized) <= len(original)


# --------------------------------------------------------------------------- #
# Retrying transport                                                           #
# --------------------------------------------------------------------------- #
class _FakeClient:
    """Stands in for httpx.AsyncClient; returns queued responses/errors."""

    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = outcomes
        self.calls = 0

    async def request(self, method: str, url: str, **kwargs: object):
        outcome = self.outcomes[min(self.calls, len(self.outcomes) - 1)]
        self.calls += 1
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _response(status_code: int) -> httpx.Response:
    return httpx.Response(status_code, request=httpx.Request("GET", "http://t"))


def test_retries_on_retryable_status(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(http_utils, "_BACKOFF_BASE_SECONDS", 0.0)
    client = _FakeClient([_response(503), _response(200)])
    resp = asyncio.run(
        http_utils.request_with_retries("GET", "http://t", client=client)
    )
    assert resp.status_code == 200
    assert client.calls == 2


def test_retries_on_transport_error_then_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(http_utils, "_BACKOFF_BASE_SECONDS", 0.0)
    client = _FakeClient([httpx.ConnectError("boom")])
    with pytest.raises(httpx.ConnectError):
        asyncio.run(
            http_utils.request_with_retries(
                "GET", "http://t", client=client, retries=2
            )
        )
    assert client.calls == 3


def test_non_retryable_status_returned_immediately(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(http_utils, "_BACKOFF_BASE_SECONDS", 0.0)
    client = _FakeClient([_response(404)])
    resp = asyncio.run(
        http_utils.request_with_retries("GET", "http://t", client=client)
    )
    assert resp.status_code == 404
    assert client.calls == 1


# --------------------------------------------------------------------------- #
# Concurrent nutrition lookups                                                 #
# --------------------------------------------------------------------------- #
def test_lookup_macros_deduplicates_names(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.scan_service import _lookup_macros

    calls: list[str] = []

    async def _fake_lookup(self, food_name):  # noqa: ANN001
        calls.append(food_name)
        return NutritionMacros(
            fdc_id="1",
            base_calories=10.0,
            base_protein=1.0,
            base_carbs=1.0,
            base_fat=1.0,
        )

    monkeypatch.setattr(NutritionService, "lookup", _fake_lookup)
    foods = [
        IdentifiedFood(name="Rice", estimated_portion=1.0),
        IdentifiedFood(name="rice ", estimated_portion=2.0),
        IdentifiedFood(name="Beans", estimated_portion=1.0),
    ]
    result = asyncio.run(_lookup_macros(NutritionService(api_key="x"), foods))
    assert len(calls) == 2  # "rice" deduplicated
    assert set(result) == {"rice", "beans"}
