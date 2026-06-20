import { Link } from 'react-router-dom';
import { AnimatedList } from '../ui/AnimatedList';
import { GlassCard } from '../ui/GlassCard';
import type { ScanSummary } from '../../types';

interface MealCardListProps {
  scans: ScanSummary[];
  className?: string;
}

/** Format an ISO timestamp as a local HH:MM time label. */
function timeLabel(iso: string): string {
  return new Date(iso).toLocaleTimeString(undefined, {
    hour: '2-digit',
    minute: '2-digit',
  });
}

/** Vertical list of a day's scanned meals; each card links to its detail. */
export function MealCardList({ scans, className = '' }: MealCardListProps) {
  if (scans.length === 0) {
    return (
      <GlassCard className={`text-center ${className}`}>
        <p className="text-gray-600">No meals logged for this day yet.</p>
      </GlassCard>
    );
  }

  return (
    <AnimatedList className={`flex flex-col gap-4 ${className}`}>
      {scans.map((scan) => (
        <Link key={scan.id} to={`/scan/${scan.id}`} className="block">
          <GlassCard className="flex items-center gap-4">
            {scan.image_url ? (
              <img
                src={scan.image_url}
                alt="Scanned meal"
                className="h-16 w-16 flex-shrink-0 rounded-xl object-cover"
              />
            ) : (
              <div className="flex h-16 w-16 flex-shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-purple-200 to-pink-200 text-2xl">
                <span aria-hidden="true">&#127869;</span>
              </div>
            )}

            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-semibold text-gray-900">
                  {Math.round(scan.total_calories)} kcal
                </span>
                <span className="text-xs text-gray-400">
                  {timeLabel(scan.created_at)}
                </span>
              </div>
              <p className="mt-1 truncate text-sm text-gray-500">
                P {Math.round(scan.total_protein)}g &middot; C{' '}
                {Math.round(scan.total_carbs)}g &middot; F{' '}
                {Math.round(scan.total_fat)}g
              </p>
            </div>
          </GlassCard>
        </Link>
      ))}
    </AnimatedList>
  );
}
