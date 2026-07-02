"""Nutrition service: map a food name -> grounded macros from a nutrition DB.

Two providers are supported, selected via ``settings.NUTRITION_PROVIDER``:

* ``usda`` — USDA FoodData Central (free; generic/raw foods).
* ``nutritionix`` — Nutritionix natural-language API (paid; adds branded and
  restaurant foods plus far better name matching). When Nutritionix is the
  primary provider, any failure or miss **falls back to USDA** so a paid-API
  outage degrades accuracy instead of failing scans.

Results are cached in a process-wide TTL cache (food names repeat heavily
across users — "chicken breast" should cost one upstream call per few hours,
not one per scan) and all HTTP goes through the pooled/retrying transport in
:mod:`app.services.http_utils`.
"""

from __future__ import annotations

import logging
import time
from collections import OrderedDict
from dataclasses import dataclass

from app.config import settings
from app.exceptions import AppException
from app.services.http_utils import request_with_retries

logger = logging.getLogger("vitalens.services.nutrition")

_USDA_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
_NUTRITIONIX_NATURAL_URL = "https://trackapi.nutritionix.com/v2/natural/nutrients"
_DEFAULT_TIMEOUT = 20.0

# USDA nutrient numbers for the macros we care about.
_NUTRIENT_CALORIES = "208"  # Energy (kcal)
_NUTRIENT_PROTEIN = "203"
_NUTRIENT_FAT = "204"
_NUTRIENT_CARBS = "205"


class NutritionError(AppException):
    """Raised when the nutrition lookup fails at the transport level."""

    def __init__(self, message: str = "Nutrition lookup failed") -> None:
        super().__init__(message, "NUTRITION_ERROR", 502)


@dataclass(frozen=True)
class NutritionMacros:
    """Base macros for a food (per the provider's base serving)."""

    fdc_id: str | None
    base_calories: float
    base_protein: float
    base_carbs: float
    base_fat: float

    @classmethod
    def empty(cls) -> "NutritionMacros":
        """Zeroed macros used when no match is found."""
        return cls(
            fdc_id=None,
            base_calories=0.0,
            base_protein=0.0,
            base_carbs=0.0,
            base_fat=0.0,
        )


class _TTLCache:
    """A tiny LRU cache with per-entry TTL (single event loop; no locking)."""

    def __init__(self, max_entries: int, ttl_seconds: float) -> None:
        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self._entries: OrderedDict[str, tuple[float, NutritionMacros]] = OrderedDict()

    def get(self, key: str) -> NutritionMacros | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        stored_at, value = entry
        if time.monotonic() - stored_at > self.ttl_seconds:
            del self._entries[key]
            return None
        self._entries.move_to_end(key)
        return value

    def set(self, key: str, value: NutritionMacros) -> None:
        self._entries[key] = (time.monotonic(), value)
        self._entries.move_to_end(key)
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)

    def clear(self) -> None:
        self._entries.clear()


_CACHE = _TTLCache(
    max_entries=settings.NUTRITION_CACHE_MAX_ENTRIES,
    ttl_seconds=settings.NUTRITION_CACHE_TTL_SECONDS,
)


def clear_nutrition_cache() -> None:
    """Empty the shared lookup cache (used by tests and admin tooling)."""
    _CACHE.clear()


class NutritionService:
    """Resolve food names to base macros via the configured provider chain."""

    def __init__(
        self,
        api_key: str | None = None,
        timeout: float = _DEFAULT_TIMEOUT,
        provider: str | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.USDA_FDC_API_KEY
        self.timeout = timeout
        self.provider = (provider or settings.NUTRITION_PROVIDER or "usda").lower()

    async def lookup(self, food_name: str) -> NutritionMacros:
        """Return base macros for ``food_name``.

        Returns :meth:`NutritionMacros.empty` when no match is found so the
        pipeline can persist the item with a null ``fdc_id`` rather than fail.
        """
        key = f"{self.provider}:{food_name.strip().lower()}"
        cached = _CACHE.get(key)
        if cached is not None:
            return cached

        macros = await self._lookup_uncached(food_name)
        _CACHE.set(key, macros)
        if macros.fdc_id is None:
            logger.info("No nutrition match for food name %r", food_name)
        return macros

    async def _lookup_uncached(self, food_name: str) -> NutritionMacros:
        """Run the provider chain: primary provider, then USDA fallback."""
        if self.provider == "nutritionix" and self._nutritionix_configured():
            try:
                payload = await self._search_nutritionix(food_name)
                macros = self._parse_nutritionix(payload)
                if macros.fdc_id is not None:
                    return macros
                logger.info(
                    "Nutritionix had no match for %r; falling back to USDA",
                    food_name,
                )
            except NutritionError:
                logger.warning(
                    "Nutritionix lookup failed for %r; falling back to USDA",
                    food_name,
                )
        payload = await self._search(food_name)
        return self._parse_first_match(payload)

    @staticmethod
    def _nutritionix_configured() -> bool:
        return bool(settings.NUTRITIONIX_APP_ID and settings.NUTRITIONIX_API_KEY)

    # ------------------------------------------------------------------ #
    # USDA FoodData Central
    # ------------------------------------------------------------------ #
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
        try:
            resp = await request_with_retries(
                "GET", _USDA_SEARCH_URL, params=params, timeout=self.timeout
            )
        except Exception as exc:  # httpx.TransportError after retries
            raise NutritionError("USDA request failed") from exc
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

    # ------------------------------------------------------------------ #
    # Nutritionix (natural-language endpoint; branded + restaurant foods)
    # ------------------------------------------------------------------ #
    async def _search_nutritionix(self, food_name: str) -> dict:
        """Call the Nutritionix natural-nutrients endpoint and return JSON.

        This is the Nutritionix seam tests mock.
        """
        try:
            resp = await request_with_retries(
                "POST",
                _NUTRITIONIX_NATURAL_URL,
                headers={
                    "x-app-id": settings.NUTRITIONIX_APP_ID,
                    "x-app-key": settings.NUTRITIONIX_API_KEY,
                    "content-type": "application/json",
                },
                json={"query": food_name},
                timeout=self.timeout,
            )
        except Exception as exc:
            raise NutritionError("Nutritionix request failed") from exc
        # Nutritionix answers 404 for "no foods matched"; treat it as a miss
        # (empty payload), not an error, so we still fall back cleanly.
        if resp.status_code == 404:
            return {"foods": []}
        if resp.status_code >= 400:
            logger.error(
                "Nutritionix returned %s: %s", resp.status_code, resp.text[:500]
            )
            raise NutritionError(f"Nutritionix error ({resp.status_code})")
        try:
            return resp.json()
        except ValueError as exc:
            raise NutritionError("Nutritionix returned non-JSON body") from exc

    @staticmethod
    def _parse_nutritionix(payload: dict) -> NutritionMacros:
        """Extract macros from the first Nutritionix natural-language hit.

        Nutritionix returns macros per stated serving, which matches the
        pipeline's "base serving" contract. The source id is stored with a
        ``nix:`` prefix in ``fdc_id`` to keep provenance distinguishable.
        """
        foods = payload.get("foods") if isinstance(payload, dict) else None
        if not isinstance(foods, list) or not foods:
            return NutritionMacros.empty()

        food = foods[0]
        if not isinstance(food, dict):
            return NutritionMacros.empty()

        tags = food.get("tags") if isinstance(food.get("tags"), dict) else {}
        source_id = (
            food.get("nix_item_id")
            or food.get("ndb_no")
            or tags.get("tag_id")
        )

        def _num(key: str) -> float:
            value = food.get(key)
            return float(value) if isinstance(value, (int, float)) else 0.0

        return NutritionMacros(
            fdc_id=f"nix:{source_id}" if source_id is not None else None,
            base_calories=_num("nf_calories"),
            base_protein=_num("nf_protein"),
            base_carbs=_num("nf_total_carbohydrate"),
            base_fat=_num("nf_total_fat"),
        )
