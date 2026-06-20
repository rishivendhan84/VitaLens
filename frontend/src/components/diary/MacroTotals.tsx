import { motion } from 'framer-motion';
import { GlassCard } from '../ui/GlassCard';

interface MacroTotalsProps {
  calories: number;
  protein: number;
  carbs: number;
  fat: number;
  className?: string;
}

interface MacroBar {
  label: string;
  grams: number;
  /** kcal contribution, used to size the proportional bar. */
  kcal: number;
  color: string;
  track: string;
}

/**
 * Visual breakdown of a day's macros: a prominent calorie figure plus
 * proportional protein/carbs/fat bars sized by their energy contribution.
 */
export function MacroTotals({
  calories,
  protein,
  carbs,
  fat,
  className = '',
}: MacroTotalsProps) {
  const bars: MacroBar[] = [
    {
      label: 'Protein',
      grams: protein,
      kcal: protein * 4,
      color: 'from-emerald-400 to-emerald-600',
      track: 'bg-emerald-100',
    },
    {
      label: 'Carbs',
      grams: carbs,
      kcal: carbs * 4,
      color: 'from-amber-400 to-amber-600',
      track: 'bg-amber-100',
    },
    {
      label: 'Fat',
      grams: fat,
      kcal: fat * 9,
      color: 'from-rose-400 to-rose-600',
      track: 'bg-rose-100',
    },
  ];

  const totalKcal = bars.reduce((sum, bar) => sum + bar.kcal, 0);

  const percentOf = (kcal: number): number =>
    totalKcal > 0 ? Math.round((kcal / totalKcal) * 100) : 0;

  return (
    <GlassCard className={className}>
      <div className="flex flex-col gap-6">
        <div className="text-center">
          <p className="text-sm font-medium uppercase tracking-wide text-gray-500">
            Total Calories
          </p>
          <p className="mt-1 text-5xl font-bold text-gray-900">
            {Math.round(calories)}
            <span className="ml-2 text-lg font-medium text-gray-500">kcal</span>
          </p>
        </div>

        <div className="flex flex-col gap-4">
          {bars.map((bar) => (
            <div key={bar.label}>
              <div className="mb-1 flex items-baseline justify-between text-sm">
                <span className="font-semibold text-gray-700">{bar.label}</span>
                <span className="text-gray-500">
                  {Math.round(bar.grams)}g
                  <span className="ml-2 text-xs text-gray-400">
                    {percentOf(bar.kcal)}%
                  </span>
                </span>
              </div>
              <div className={`h-3 w-full overflow-hidden rounded-full ${bar.track}`}>
                <motion.div
                  className={`h-full rounded-full bg-gradient-to-r ${bar.color}`}
                  initial={{ width: 0 }}
                  animate={{ width: `${percentOf(bar.kcal)}%` }}
                  transition={{ duration: 0.6, ease: 'easeOut' }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>
    </GlassCard>
  );
}
