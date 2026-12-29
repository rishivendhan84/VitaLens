// Macro math shared across the scan UI.
//
// Effective macros for a food item = base macros × estimated_portion ×
// portion_multiplier (per PRP Module 2). The backend persists the same
// formula; we mirror it on the client so portion corrections recalc live
// before/independently of the server round-trip.

import type { FoodItem } from '../types';

export interface MacroTotals {
  calories: number;
  protein: number;
  carbs: number;
  fat: number;
}

/** Effective macros for a single food item, given its current portion state. */
export function effectiveMacros(item: FoodItem): MacroTotals {
  const factor = item.estimated_portion * item.portion_multiplier;
  return {
    calories: item.base_calories * factor,
    protein: item.base_protein * factor,
    carbs: item.base_carbs * factor,
    fat: item.base_fat * factor,
  };
}

/** Sum of effective macros across every food item in a scan. */
export function sumMacros(items: FoodItem[]): MacroTotals {
  return items.reduce<MacroTotals>(
    (totals, item) => {
      const macros = effectiveMacros(item);
      return {
        calories: totals.calories + macros.calories,
        protein: totals.protein + macros.protein,
        carbs: totals.carbs + macros.carbs,
        fat: totals.fat + macros.fat,
      };
    },
    { calories: 0, protein: 0, carbs: 0, fat: 0 }
  );
}

/** Round to a whole number for display (calories). */
export function roundWhole(value: number): number {
  return Math.round(value);
}

/** Round to one decimal place for display (grams). */
export function roundGrams(value: number): number {
  return Math.round(value * 10) / 10;
}
