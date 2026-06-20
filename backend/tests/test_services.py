"""Unit tests for service-layer pure logic that needs no network.

These exercise the parsing/contract code in ``vision_service`` and
``nutrition_service`` (the HTTP transport itself is mocked elsewhere), plus the
macro math and the async ``lookup`` cache path with a mocked ``_search`` seam.
"""

from __future__ import annotations

import asyncio

import pytest

from app.services import macro_service
from app.services.nutrition_service import NutritionMacros, NutritionService
from app.services.vision_service import (
    IdentifiedFood,
    VisionError,
    VisionService,
)


# --------------------------------------------------------------------------- #
# vision_service.parse_response                                               #
# --------------------------------------------------------------------------- #
def test_parse_response_plain_json() -> None:
    foods = VisionService.parse_response(
        '{"foods": [{"name": "Apple", "estimated_portion": 1.5}]}'
    )
    assert foods == [IdentifiedFood(name="Apple", estimated_portion=1.5)]


def test_parse_response_strips_code_fences() -> None:
    raw = '```json\n{"foods": [{"name": "Banana", "estimated_portion": 2}]}\n```'
    foods = VisionService.parse_response(raw)
    assert foods == [IdentifiedFood(name="Banana", estimated_portion=2.0)]


def test_parse_response_defaults_bad_portion() -> None:
    foods = VisionService.parse_response(
        '{"foods": [{"name": "Egg", "estimated_portion": "oops"}]}'
    )
    assert foods[0].estimated_portion == 1.0


def test_parse_response_skips_invalid_entries() -> None:
    raw = (
        '{"foods": ['
        '{"name": "", "estimated_portion": 1},'
        '"not-a-dict",'
        '{"name": "Rice", "estimated_portion": -3}]}'
    )
    foods = VisionService.parse_response(raw)
    # Empty name + non-dict dropped; negative portion normalised to 1.0.
    assert foods == [IdentifiedFood(name="Rice", estimated_portion=1.0)]


def test_parse_response_invalid_json_raises() -> None:
    with pytest.raises(VisionError):
        VisionService.parse_response("not json at all")


def test_parse_response_missing_foods_raises() -> None:
    with pytest.raises(VisionError):
        VisionService.parse_response('{"items": []}')


def test_vision_service_reads_settings_defaults() -> None:
    svc = VisionService()
    assert svc.provider  # defaulted from settings
    assert svc.model


# --------------------------------------------------------------------------- #
# nutrition_service: parsing + cache (with mocked _search seam)               #
# --------------------------------------------------------------------------- #
def test_parse_first_match_extracts_macros() -> None:
    payload = {
        "foods": [
            {
                "fdcId": 12345,
                "foodNutrients": [
                    {"nutrientNumber": "208", "value": 200.0},
                    {"nutrientNumber": "203", "value": 10.0},
                    {"nutrientNumber": "205", "value": 25.0},
                    {"nutrientNumber": "204", "value": 5.0},
                ],
            }
        ]
    }
    macros = NutritionService._parse_first_match(payload)
    assert macros.fdc_id == "12345"
    assert macros.base_calories == 200.0
    assert macros.base_protein == 10.0
    assert macros.base_carbs == 25.0
    assert macros.base_fat == 5.0


def test_parse_first_match_empty_payload() -> None:
    assert NutritionService._parse_first_match({"foods": []}) == NutritionMacros.empty()
    assert NutritionService._parse_first_match({}) == NutritionMacros.empty()


def test_lookup_uses_cache(monkeypatch) -> None:
    svc = NutritionService(api_key="x")
    calls = {"n": 0}

    async def _fake_search(self, food_name):  # noqa: ANN001
        calls["n"] += 1
        return {
            "foods": [
                {
                    "fdcId": 1,
                    "foodNutrients": [{"nutrientNumber": "208", "value": 50.0}],
                }
            ]
        }

    monkeypatch.setattr(NutritionService, "_search", _fake_search)

    async def _run() -> None:
        first = await svc.lookup("Toast")
        second = await svc.lookup("toast")  # same key (normalised) -> cached
        assert first.base_calories == 50.0
        assert second == first

    asyncio.run(_run())
    assert calls["n"] == 1  # only one network-equivalent call


def test_lookup_no_match_returns_empty(monkeypatch) -> None:
    svc = NutritionService(api_key="x")

    async def _fake_search(self, food_name):  # noqa: ANN001
        return {"foods": []}

    monkeypatch.setattr(NutritionService, "_search", _fake_search)

    result = asyncio.run(svc.lookup("nonexistent food"))
    assert result.fdc_id is None
    assert result.base_calories == 0.0


# --------------------------------------------------------------------------- #
# macro_service pure math                                                     #
# --------------------------------------------------------------------------- #
class _Item:
    def __init__(self, cal, pro, carb, fat, portion, mult):
        self.base_calories = cal
        self.base_protein = pro
        self.base_carbs = carb
        self.base_fat = fat
        self.estimated_portion = portion
        self.portion_multiplier = mult


def test_compute_effective_macros() -> None:
    eff = macro_service.compute_effective_macros(
        _Item(100, 10, 20, 5, 2.0, 1.5)
    )
    assert eff.calories == 300.0
    assert eff.protein == 30.0
    assert eff.carbs == 60.0
    assert eff.fat == 15.0


def test_compute_scan_totals_sums_items() -> None:
    totals = macro_service.compute_scan_totals(
        [_Item(100, 10, 20, 5, 1.0, 1.0), _Item(200, 5, 10, 2, 1.0, 2.0)]
    )
    assert totals.total_calories == 500.0
    assert totals.total_protein == 20.0
    assert totals.total_carbs == 40.0
    assert totals.total_fat == 9.0


def test_compute_scan_totals_empty() -> None:
    totals = macro_service.compute_scan_totals([])
    assert totals.total_calories == 0.0
