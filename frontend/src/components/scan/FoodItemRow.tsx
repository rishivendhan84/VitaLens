import type { FoodItem, PortionMultiplier } from '../../types';
import { effectiveMacros, roundGrams, roundWhole } from '../../lib/macros';
import { PortionStepper } from './PortionStepper';

interface FoodItemRowProps {
  item: FoodItem;
  /** Persist a portion correction for this item. */
  onPortionChange: (itemId: number, multiplier: PortionMultiplier) => void;
  /** Disable the stepper while a correction is in flight. */
  isUpdating?: boolean;
}

/** A single food item with its effective macros and a portion stepper. */
export function FoodItemRow({ item, onPortionChange, isUpdating = false }: FoodItemRowProps) {
  const macros = effectiveMacros(item);

  return (
    <div className="rounded-2xl border border-white/30 bg-white/40 p-4 backdrop-blur-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-semibold text-gray-800">{item.name}</p>
          {item.was_corrected && (
            <span className="mt-1 inline-block rounded-full bg-purple-100 px-2 py-0.5 text-xs font-medium text-purple-700">
              corrected
            </span>
          )}
        </div>
        <p className="text-lg font-bold text-gray-900">{roundWhole(macros.calories)} cal</p>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <dl className="flex gap-4 text-sm text-gray-600">
          <div>
            <dt className="sr-only">Protein</dt>
            <dd>
              <span className="font-semibold text-gray-800">{roundGrams(macros.protein)}g</span> protein
            </dd>
          </div>
          <div>
            <dt className="sr-only">Carbs</dt>
            <dd>
              <span className="font-semibold text-gray-800">{roundGrams(macros.carbs)}g</span> carbs
            </dd>
          </div>
          <div>
            <dt className="sr-only">Fat</dt>
            <dd>
              <span className="font-semibold text-gray-800">{roundGrams(macros.fat)}g</span> fat
            </dd>
          </div>
        </dl>

        <PortionStepper
          value={item.portion_multiplier}
          onChange={(multiplier) => onPortionChange(item.id, multiplier)}
          disabled={isUpdating}
        />
      </div>
    </div>
  );
}

export default FoodItemRow;
