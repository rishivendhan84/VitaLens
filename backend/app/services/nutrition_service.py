"""Nutrition service: map a food name -> USDA FoodData Central macros.

Given a food name, search USDA FoodData Central, pick the best match, and
return its ``fdc_id`` plus base macros (per 100 g serving). The HTTP layer is
isolated in :meth:`NutritionService._search` for easy mocking, and results are
cached per-instance to avoid duplicate lookups within a scan.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from app.config import settings
from app.exceptions import AppException

logger = logging.getLogger("vitalens.services.nutrition")

_USDA_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
_DEFAULT_TIMEOUT = 20.0

# USDA nutrient numbers for the macros we care about.
_NUTRIENT_CALORIES = "208"  # Energy (kcal)
_NUTRIENT_PROTEIN = "203"
_NUTRIENT_FAT = "204"
_NUTRIENT_CARBS = "205"


class NutritionError(AppException):
    """Raised when the USDA lookup fails at the transport level."""

    def __init__(self, message: str = "Nutrition lookup failed") -> None:
        super().__init__(message, "NUTRITION_ERROR", 502)


@dataclass(frozen=True)
class NutritionMacros:
    """Base macros for a food (per the USDA base serving, typically 100 g)."""

    fdc_id: str | None
    base_calories: float
    base_protein: float
    base_carbs: float
    base_fat: float

    @classmethod
    def empty(cls) -> "NutritionMacros":
        """Zeroed macros used when no USDA match is found."""
        return cls(
            fdc_id=None,
            base_calories=0.0,
            base_protein=0.0,
            base_carbs=0.0,
            base_fat=0.0,
        )


class NutritionService:
    """Resolve food names to USDA FoodData Central base macros."""

    def __init__(
        self,
        api_key: str | None = None,
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.USDA_FDC_API_KEY
        self.timeout = timeout
        self._cache: dict[str, NutritionMacros] = {}

    async def lookup(self, food_name: str) -> NutritionMacros:
        """Return base macros for ``food_name``.

        Returns :meth:`NutritionMacros.empty` when no match is found so the
        pipeline can persist the item with a null ``fdc_id`` rather than fail.
        """
        key = food_name.strip().lower()
        if key in self._cache:
            return self._cache[key]

        payload = await self._search(food_name)
        macros = self._parse_first_match(payload)
        self._cache[key] = macros
        if macros.fdc_id is None:
            logger.info("No USDA match for food name %r", food_name)
        return macros

    async def _search(self, food_name: str) -> dict:
        """Call the USDA search endpoint and return parsed JSON.

        This is the single seam tests typically mock.
        """
        params = {
            "api_key": self.api_key,
            "query": food_name,
            "pageSize": 1,
            "dataType": "Foundation,SR Legacy,Survey (FNDDS)",
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(_USDA_SEARCH_URL, params=params)
        if resp.status_code >= 400:
            logger.error(
                "USDA returned %s: %s", resp.status_code, resp.text[:500]
            )
            raise NutritionError(f"USDA error ({resp.status_code})")
        try:
            return resp.json()
        except ValueError as exc:
            raise NutritionError("USDA returned non-JSON body") from exc

    @staticmethod
    def _parse_first_match(payload: dict) -> NutritionMacros:
        """Extract macros from the first USDA search hit."""
        foods = payload.get("foods") if isinstance(payload, dict) else None
        if not isinstance(foods, list) or not foods:
            return NutritionMacros.empty()

        food = foods[0]
        fdc_id = food.get("fdcId")
        nutrients = food.get("foodNutrients") or []

        by_number: dict[str, float] = {}
        for nutrient in nutrients:
            if not isinstance(nutrient, dict):
                continue
            number = str(nutrient.get("nutrientNumber", "")).strip()
            value = nutrient.get("value")
            if number and isinstance(value, (int, float)):
                by_number[number] = float(value)

        return NutritionMacros(
            fdc_id=str(fdc_id) if fdc_id is not None else None,
            base_calories=by_number.get(_NUTRIENT_CALORIES, 0.0),
            base_protein=by_number.get(_NUTRIENT_PROTEIN, 0.0),
            base_carbs=by_number.get(_NUTRIENT_CARBS, 0.0),
            base_fat=by_number.get(_NUTRIENT_FAT, 0.0),
        )
