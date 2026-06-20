import { GlassCard } from '../ui/GlassCard';
import { cn } from '../../lib/cn';
import { useSubscription } from '../../hooks/useBilling';
import type { SubscriptionTier } from '../../types';

const TIER_LABEL: Record<SubscriptionTier, string> = {
  free: 'Free',
  paid: 'Paid',
};

/** Human-readable label for a renewal/period-end date string. */
function formatDate(value: string | null): string {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  });
}

/** Colour treatment for a Stripe subscription status string. */
function statusClasses(status: string): string {
  const normalized = status.toLowerCase();
  if (normalized === 'active' || normalized === 'trialing') {
    return 'bg-green-100 text-green-700';
  }
  if (normalized === 'past_due' || normalized === 'unpaid' || normalized === 'canceled') {
    return 'bg-red-100 text-red-700';
  }
  return 'bg-gray-100 text-gray-700';
}

/**
 * Displays the authenticated user's current tier, subscription status and the
 * next renewal date. Self-fetching via the `useSubscription` hook.
 */
export function SubscriptionStatus() {
  const { data, isLoading, isError } = useSubscription();

  if (isLoading) {
    return (
      <GlassCard>
        <p className="text-sm text-gray-600">Loading your subscription…</p>
      </GlassCard>
    );
  }

  if (isError || !data) {
    return (
      <GlassCard>
        <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600" role="alert">
          Unable to load your subscription details. Please try again later.
        </p>
      </GlassCard>
    );
  }

  const isPaid = data.tier === 'paid';
  const renewalLabel = isPaid ? 'Renews on' : 'Period ends';

  return (
    <GlassCard>
      <h2 className="mb-4 text-lg font-bold text-gray-800">Subscription</h2>

      <dl className="space-y-3 text-sm">
        <div className="flex items-center justify-between">
          <dt className="text-gray-600">Plan</dt>
          <dd className="font-semibold text-gray-900">{TIER_LABEL[data.tier]}</dd>
        </div>

        <div className="flex items-center justify-between">
          <dt className="text-gray-600">Status</dt>
          <dd>
            <span
              className={cn(
                'rounded-full px-3 py-1 text-xs font-semibold capitalize',
                statusClasses(data.status)
              )}
            >
              {data.status.replace(/_/g, ' ')}
            </span>
          </dd>
        </div>

        <div className="flex items-center justify-between">
          <dt className="text-gray-600">{renewalLabel}</dt>
          <dd className="font-semibold text-gray-900">
            {formatDate(data.current_period_end)}
          </dd>
        </div>
      </dl>
    </GlassCard>
  );
}

export default SubscriptionStatus;
