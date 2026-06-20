import { MacroTotals } from '../diary/MacroTotals';
import { GlassCard } from '../ui/GlassCard';
import type { DiaryDay } from '../../types';

interface TodaySummaryProps {
  day: DiaryDay | undefined;
  isLoading: boolean;
  isError: boolean;
  className?: string;
}

/** Dashboard hero: today's macro totals (or loading/error/empty states). */
export function TodaySummary({
  day,
  isLoading,
  isError,
  className = '',
}: TodaySummaryProps) {
  if (isLoading) {
    return (
      <GlassCard className={`text-center ${className}`}>
        <p className="text-gray-600">Loading today&rsquo;s summary&hellip;</p>
      </GlassCard>
    );
  }

  if (isError || !day) {
    return (
      <GlassCard className={`text-center ${className}`}>
        <p className="text-gray-600">Could not load today&rsquo;s summary.</p>
      </GlassCard>
    );
  }

  return (
    <div className={className}>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-gray-900">Today</h2>
        <span className="text-sm text-gray-500">
          {day.scan_count} {day.scan_count === 1 ? 'meal' : 'meals'}
        </span>
      </div>
      <MacroTotals
        calories={day.total_calories}
        protein={day.total_protein}
        carbs={day.total_carbs}
        fat={day.total_fat}
      />
    </div>
  );
}
