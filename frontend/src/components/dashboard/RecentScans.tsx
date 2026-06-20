import { Link } from 'react-router-dom';
import { MealCardList } from '../diary/MealCardList';
import { GlassCard } from '../ui/GlassCard';
import type { ScanSummary } from '../../types';

interface RecentScansProps {
  scans: ScanSummary[];
  isLoading: boolean;
  isError: boolean;
  /** Cap the number of cards shown (most recent first). Defaults to 5. */
  limit?: number;
  className?: string;
}

/**
 * Recent scans for the dashboard. Sources its data from today's diary day
 * scan summaries (no hard dependency on a separate scan service).
 */
export function RecentScans({
  scans,
  isLoading,
  isError,
  limit = 5,
  className = '',
}: RecentScansProps) {
  const recent = [...scans]
    .sort(
      (a, b) =>
        new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
    )
    .slice(0, limit);

  return (
    <div className={className}>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-gray-900">Recent scans</h2>
        <Link
          to="/diary"
          className="text-sm font-medium text-purple-600 hover:text-purple-700"
        >
          View diary
        </Link>
      </div>

      {isLoading ? (
        <GlassCard className="text-center">
          <p className="text-gray-600">Loading recent scans&hellip;</p>
        </GlassCard>
      ) : isError ? (
        <GlassCard className="text-center">
          <p className="text-gray-600">Could not load recent scans.</p>
        </GlassCard>
      ) : (
        <MealCardList scans={recent} />
      )}
    </div>
  );
}
