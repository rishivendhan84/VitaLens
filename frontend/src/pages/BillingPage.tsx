import { Link } from 'react-router-dom';
import { PageWrapper } from '../components/layout/PageWrapper';
import { MeshBackground } from '../components/layout/MeshBackground';
import { GradientButton } from '../components/ui/GradientButton';
import { SubscriptionStatus } from '../components/billing/SubscriptionStatus';
import { usePortal, useSubscription } from '../hooks/useBilling';

export function BillingPage() {
  const subscription = useSubscription();
  const portal = usePortal();

  const isPaid = subscription.data?.tier === 'paid';

  return (
    <PageWrapper>
      <MeshBackground />
      <div className="mx-auto flex min-h-screen max-w-xl flex-col justify-center px-6 py-12">
        <h1 className="mb-6 text-2xl font-bold text-gray-800">Billing</h1>

        <div className="space-y-6">
          <SubscriptionStatus />

          {isPaid ? (
            <div className="space-y-2">
              <GradientButton
                type="button"
                className="w-full"
                onClick={() => portal.mutate()}
                disabled={portal.isPending}
              >
                {portal.isPending ? 'Redirecting…' : 'Manage billing'}
              </GradientButton>
              {portal.isError && (
                <p
                  className="rounded-lg bg-red-50 px-3 py-2 text-center text-sm text-red-600"
                  role="alert"
                >
                  Unable to open the billing portal. Please try again.
                </p>
              )}
            </div>
          ) : (
            <Link to="/pricing" className="block">
              <GradientButton type="button" className="w-full">
                Upgrade to Pro
              </GradientButton>
            </Link>
          )}
        </div>
      </div>
    </PageWrapper>
  );
}

export default BillingPage;
