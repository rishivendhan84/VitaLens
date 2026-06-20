import { motion } from 'framer-motion';
import type { FoodItem } from '../../types';
import { roundGrams, roundWhole, sumMacros } from '../../lib/macros';

interface LiveMacroSummaryProps {
  items: FoodItem[];
}

interface MacroStat {
  label: string;
  value: number;
  unit: string;
  accent: string;
}

/**
 * Running macro totals (calories / protein / carbs / fat) computed from the
 * effective macros of every item. Totals animate as portion corrections
 * flow through the optimistic cache update.
 */
export function LiveMacroSummary({ items }: LiveMacroSummaryProps) {
  const totals = sumMacros(items);

  const stats: MacroStat[] = [
    { label: 'Calories', value: roundWhole(totals.calories), unit: 'cal', accent: 'text-purple-600' },
    { label: 'Protein', value: roundGrams(totals.protein), unit: 'g', accent: 'text-pink-600' },
    { label: 'Carbs', value: roundGrams(totals.carbs), unit: 'g', accent: 'text-amber-600' },
    { label: 'Fat', value: roundGrams(totals.fat), unit: 'g', accent: 'text-sky-600' },
  ];

  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {stats.map((stat) => (
        <div
          key={stat.label}
          className="rounded-2xl border border-white/30 bg-white/50 p-4 text-center backdrop-blur-sm"
        >
          <p className="text-xs font-medium uppercase tracking-wide text-gray-500">{stat.label}</p>
          <motion.p
            key={stat.value}
            initial={{ scale: 0.85, opacity: 0.6 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ type: 'spring', stiffness: 400, damping: 22 }}
            className={`mt-1 text-2xl font-bold ${stat.accent}`}
          >
            {stat.value}
            <span className="ml-0.5 text-sm font-medium text-gray-500">{stat.unit}</span>
          </motion.p>
        </div>
      ))}
    </div>
  );
}

export default LiveMacroSummary;
