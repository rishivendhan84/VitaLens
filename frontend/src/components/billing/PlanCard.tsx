import type { ReactNode } from 'react';
import { GlassCard } from '../ui/GlassCard';
import { cn } from '../../lib/cn';
import type { SubscriptionTier } from '../../types';

/** A single feature line within a plan, with availability. */
export interface PlanFeature {
  label: string;
  included: boolean;
}

interface PlanCardProps {
  tier: SubscriptionTier;
  name: string;
  price: string;
  priceSuffix?: string;
  tagline: string;
  features: PlanFeature[];
  /** Marks this plan as the recommended/highlighted option. */
  highlighted?: boolean;
  /** Marks this plan as the user's current plan (disables the CTA). */
  isCurrent?: boolean;
  /** Optional call-to-action rendered at the bottom of the card. */
  action?: ReactNode;
}

function CheckIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      className="mt-0.5 h-4 w-4 shrink-0 text-green-500"
      fill="currentColor"
    >
      <path
        fillRule="evenodd"
        d="M16.704 5.29a1 1 0 010 1.42l-7.5 7.5a1 1 0 01-1.42 0l-3.5-3.5a1 1 0 111.42-1.42l2.79 2.79 6.79-6.79a1 1 0 011.42 0z"
        clipRule="evenodd"
      />
    </svg>
  );
}

function CrossIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      className="mt-0.5 h-4 w-4 shrink-0 text-gray-400"
      fill="currentColor"
    >
      <path
        fillRule="evenodd"
        d="M10 8.586l3.293-3.293a1 1 0 111.414 1.414L11.414 10l3.293 3.293a1 1 0 01-1.414 1.414L10 11.414l-3.293 3.293a1 1 0 01-1.414-1.414L8.586 10 5.293 6.707a1 1 0 011.414-1.414L10 8.586z"
        clipRule="evenodd"
      />
    </svg>
  );
}

/**
 * Feature-comparison card for a subscription plan (Free vs Paid). The CTA is
 * passed in via `action` so the card stays presentational.
 */
export function PlanCard({
  name,
  price,
  priceSuffix = '',
  tagline,
  features,
  highlighted = false,
  isCurrent = false,
  action,
}: PlanCardProps) {
  return (
    <GlassCard
      className={cn(
        'flex w-full flex-col',
        highlighted && 'border-purple-300/60 ring-2 ring-purple-400/40'
      )}
    >
      <div className="mb-4 flex items-start justify-between gap-2">
        <div>
          <h2 className="text-xl font-bold text-gray-800">{name}</h2>
          <p className="mt-1 text-sm text-gray-600">{tagline}</p>
        </div>
        {highlighted && (
          <span className="rounded-full bg-gradient-to-r from-purple-500 to-pink-500 px-3 py-1 text-xs font-semibold text-white">
            Recommended
          </span>
        )}
      </div>

      <div className="mb-6 flex items-baseline gap-1">
        <span className="text-3xl font-extrabold text-gray-900">{price}</span>
        {priceSuffix && <span className="text-sm text-gray-600">{priceSuffix}</span>}
      </div>

      <ul className="mb-6 space-y-3">
        {features.map((feature) => (
          <li
            key={feature.label}
            className={cn(
              'flex items-start gap-2 text-sm',
              feature.included ? 'text-gray-700' : 'text-gray-400 line-through'
            )}
          >
            {feature.included ? <CheckIcon /> : <CrossIcon />}
            <span>{feature.label}</span>
          </li>
        ))}
      </ul>

      <div className="mt-auto">
        {isCurrent ? (
          <p className="rounded-full bg-white/40 px-4 py-2 text-center text-sm font-semibold text-gray-600">
            Your current plan
          </p>
        ) : (
          action
        )}
      </div>
    </GlassCard>
  );
}

export default PlanCard;
