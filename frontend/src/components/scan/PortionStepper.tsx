import { motion } from 'framer-motion';
import type { PortionMultiplier } from '../../types';

interface PortionStepperProps {
  /** Currently selected multiplier. */
  value: PortionMultiplier;
  /** Fired when the user taps a new multiplier. */
  onChange: (multiplier: PortionMultiplier) => void;
  /** Disable while a correction is in flight. */
  disabled?: boolean;
}

interface StepOption {
  value: PortionMultiplier;
  label: string;
}

const OPTIONS: StepOption[] = [
  { value: 0.5, label: '½×' },
  { value: 1, label: '1×' },
  { value: 1.5, label: '1.5×' },
  { value: 2, label: '2×' },
];

/**
 * One-tap portion stepper offering ½× · 1× · 1.5× · 2×. Selecting a value
 * invokes `onChange` so the parent can persist the correction; macros recalc
 * live via the optimistic update in `useUpdatePortion`.
 */
export function PortionStepper({ value, onChange, disabled = false }: PortionStepperProps) {
  return (
    <div
      role="radiogroup"
      aria-label="Portion size"
      className="inline-flex rounded-full bg-white/50 p-1 shadow-inner"
    >
      {OPTIONS.map((option) => {
        const isActive = option.value === value;
        return (
          <motion.button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={isActive}
            disabled={disabled}
            whileHover={disabled ? undefined : { scale: 1.05 }}
            whileTap={disabled ? undefined : { scale: 0.95 }}
            onClick={() => {
              if (!disabled && !isActive) {
                onChange(option.value);
              }
            }}
            className={[
              'min-w-[3rem] rounded-full px-3 py-1.5 text-sm font-semibold transition-colors',
              isActive
                ? 'bg-gradient-to-r from-purple-500 to-pink-500 text-white shadow'
                : 'text-gray-600 hover:text-purple-600',
              disabled ? 'cursor-not-allowed opacity-60' : '',
            ].join(' ')}
          >
            {option.label}
          </motion.button>
        );
      })}
    </div>
  );
}

export default PortionStepper;
