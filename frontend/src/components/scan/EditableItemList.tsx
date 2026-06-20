import type { FoodItem, PortionMultiplier } from '../../types';
import { AnimatedList } from '../ui/AnimatedList';
import { FoodItemRow } from './FoodItemRow';

interface EditableItemListProps {
  items: FoodItem[];
  /** Persist a portion correction for the given item. */
  onPortionChange: (itemId: number, multiplier: PortionMultiplier) => void;
  /** Disable steppers while a correction is in flight. */
  isUpdating?: boolean;
}

/** Animated, editable list of detected food items. */
export function EditableItemList({
  items,
  onPortionChange,
  isUpdating = false,
}: EditableItemListProps) {
  if (items.length === 0) {
    return (
      <p className="rounded-xl bg-white/40 px-4 py-6 text-center text-sm text-gray-500">
        No food items were detected in this scan.
      </p>
    );
  }

  return (
    <AnimatedList className="space-y-3">
      {items.map((item) => (
        <FoodItemRow
          key={item.id}
          item={item}
          onPortionChange={onPortionChange}
          isUpdating={isUpdating}
        />
      ))}
    </AnimatedList>
  );
}

export default EditableItemList;
