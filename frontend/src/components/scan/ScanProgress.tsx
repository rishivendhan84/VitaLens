import { motion } from 'framer-motion';

interface ScanProgressProps {
  /** Short label describing the current pipeline stage. */
  label?: string;
}

/**
 * Animated processing indicator shown while the hybrid scan pipeline
 * (vision LLM → nutrition DB → macro calc) runs.
 */
export function ScanProgress({ label = 'Analysing your meal…' }: ScanProgressProps) {
  return (
    <div className="flex flex-col items-center justify-center gap-6 py-8">
      <div className="relative h-20 w-20">
        <motion.span
          className="absolute inset-0 rounded-full border-4 border-purple-200"
          aria-hidden
        />
        <motion.span
          className="absolute inset-0 rounded-full border-4 border-transparent border-t-purple-500"
          animate={{ rotate: 360 }}
          transition={{ repeat: Infinity, duration: 1, ease: 'linear' }}
          aria-hidden
        />
        <motion.span
          className="absolute inset-3 rounded-full bg-gradient-to-r from-purple-500 to-pink-500"
          animate={{ scale: [1, 0.85, 1], opacity: [0.7, 1, 0.7] }}
          transition={{ repeat: Infinity, duration: 1.4, ease: 'easeInOut' }}
          aria-hidden
        />
      </div>

      <div className="text-center" role="status" aria-live="polite">
        <p className="font-semibold text-gray-800">{label}</p>
        <p className="mt-1 text-sm text-gray-500">
          Identifying foods and grounding macros against the nutrition database.
        </p>
      </div>

      <div className="flex gap-2" aria-hidden>
        {[0, 1, 2].map((dot) => (
          <motion.span
            key={dot}
            className="h-2.5 w-2.5 rounded-full bg-purple-400"
            animate={{ y: [0, -6, 0], opacity: [0.4, 1, 0.4] }}
            transition={{
              repeat: Infinity,
              duration: 0.9,
              delay: dot * 0.15,
              ease: 'easeInOut',
            }}
          />
        ))}
      </div>
    </div>
  );
}

export default ScanProgress;
