import { motion, type HTMLMotionProps } from 'framer-motion';
import { forwardRef } from 'react';

interface AnimatedInputProps extends HTMLMotionProps<'input'> {
  label?: string;
  error?: string;
}

export const AnimatedInput = forwardRef<HTMLInputElement, AnimatedInputProps>(
  ({ label, error, className = '', id, ...props }, ref) => {
    return (
      <div className="w-full">
        {label && (
          <label htmlFor={id} className="mb-1 block text-sm font-medium text-gray-700">
            {label}
          </label>
        )}
        <motion.input
          ref={ref}
          id={id}
          whileFocus={{ scale: 1.01 }}
          className={`w-full rounded-xl border-2 px-4 py-3 outline-none transition-colors ${
            error ? 'border-red-500' : 'border-gray-200'
          } bg-white/70 focus:border-purple-500 ${className}`}
          {...props}
        />
        {error && <p className="mt-1 text-sm text-red-500">{error}</p>}
      </div>
    );
  }
);

AnimatedInput.displayName = 'AnimatedInput';
