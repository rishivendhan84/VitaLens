import { PageWrapper } from '../components/layout/PageWrapper';
import { MeshBackground } from '../components/layout/MeshBackground';
import { GradientButton } from '../components/ui/GradientButton';
import { PlanCard, type PlanFeature } from '../components/billing/PlanCard';
import { useCheckout, useSubscription } from '../hooks/useBilling';

const FREE_FEATURES: PlanFeature[] = [
  { label: '~3 scans per day', included: true },
  { label: 'Basic per-meal results', included: true },
  { label: 'Limited history', included: true },
  { label: 'Unlimited scans', included: false },
  { label: 'Personalised coaching', included: false },
  { label: 'Full history & export', included: false },
];

const PAID_FEATURES: PlanFeature[] = [
  { label: 'Unlimited scans', included: true },
  { label: 'Detailed per-meal results', included: true },
  { label: 'Personalised coaching', included: true },
  { label: 'Full history', included: true },
  { label: 'Data export', included: true },
];

export function PricingPage() {
  const subscription = useSubscription();
  const checkout = useCheckout();

  const currentTier = subscription.data?.tier;
  const isPaid = currentTier === 'paid';

  return (
    <PageWrapper>
      <MeshBackground />
      <div className="mx-auto flex min-h-screen max-w-5xl flex-col items-center justify-center px-6 py-12">
        <div className="mb-10 text-center">
          <h1 className="text-3xl font-bold text-gray-800 sm:text-4xl">
            Choose your plan
          </h1>
          <p className="mt-3 text-gray-600">
            Start free, upgrade for unlimited scans and personalised coaching.
          </p>
        </div>

        <div className="grid w-full grid-cols-1 gap-6 md:grid-cols-2">
          <PlanCard
            tier="free"
            name="Free"
            price="$0"
            priceSuffix="/ month"
            tagline="Everything you need to get started."
            features={FREE_FEATURES}
            isCurrent={currentTier === 'free'}
          />

          <PlanCard
            tier="paid"
            name="Pro"
            price="$9.99"
            priceSuffix="/ month"
            tagline="Unlock the full VitaLens experience."
            features={PAID_FEATURES}
            highlighted
            isCurrent={isPaid}
            action={
              <div className="space-y-2">
                <GradientButton
                  type="button"
                  className="w-full"
                  onClick={() => checkout.mutate()}
                  disabled={checkout.isPending}
                >
                  {checkout.isPending ? 'Redirecting…' : 'Upgrade to Pro'}
                </GradientButton>
                {checkout.isError && (
                  <p
                    className="rounded-lg bg-red-50 px-3 py-2 text-center text-sm text-red-600"
                    role="alert"
                  >
                    Unable to start checkout. Please try again.
                  </p>
                )}
              </div>
            }
          />
        </div>
      </div>
    </PageWrapper>
  );
}

export default PricingPage;
