"""Macro service: pure functions for the hybrid macro math.

Effective macros for a food = base macros x estimated_portion x
portion_multiplier. Scan totals are the sum of its items' effective macros.
These functions are intentionally side-effect free for easy unit testing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Protocol


class _MacroSource(Protocol):
    """Minimal interface a FoodItem-like object must satisfy."""

    base_calories: float
    base_protein: float
    base_carbs: float
    base_fat: float
    estimated_portion: float
    portion_multiplier: float


@dataclass(frozen=True)
class EffectiveMacros:
    """Computed (DB-grounded) macros for a single food item."""

    calories: float
    protein: float
    carbs: float
    fat: float


@dataclass(frozen=True)
class MacroTotals:
    """Aggregated macros across a set of food items."""

    total_calories: float
    total_protein: float
    total_carbs: float
    total_fat: float


def _scaled(base: float, estimated_portion: float, portion_multiplier: float) -> float:
    """Return ``base * estimated_portion * portion_multiplier``, rounded."""
    return round(base * estimated_portion * portion_multiplier, 2)


def compute_effective_macros(item: _MacroSource) -> EffectiveMacros:
    """Compute effective macros for one food item from its base + portions."""
    portion = item.estimated_portion
    multiplier = item.portion_multiplier
    return EffectiveMacros(
        calories=_scaled(item.base_calories, portion, multiplier),
        protein=_scaled(item.base_protein, portion, multiplier),
        carbs=_scaled(item.base_carbs, portion, multiplier),
        fat=_scaled(item.base_fat, portion, multiplier),
    )


def compute_scan_totals(items: Iterable[_MacroSource]) -> MacroTotals:
    """Sum effective macros across all items to produce scan-level totals."""
    total_cal = total_pro = total_carb = total_fat = 0.0
    for item in items:
        eff = compute_effective_macros(item)
        total_cal += eff.calories
        total_pro += eff.protein
        total_carb += eff.carbs
        total_fat += eff.fat
    return MacroTotals(
        total_calories=round(total_cal, 2),
        total_protein=round(total_pro, 2),
        total_carbs=round(total_carb, 2),
        total_fat=round(total_fat, 2),
    )
