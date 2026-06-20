import { PageWrapper } from '../components/layout/PageWrapper';
import { MeshBackground } from '../components/layout/MeshBackground';
import { TodaySummary } from '../components/dashboard/TodaySummary';
import { ScanCta } from '../components/dashboard/ScanCta';
import { RecentScans } from '../components/dashboard/RecentScans';
import { useToday } from '../hooks/useDiary';

/** Route: / — dashboard with today's summary, scan CTA, and recent scans. */
export function DashboardPage() {
  const { data: today, isLoading, isError } = useToday();

  return (
    <PageWrapper>
      <MeshBackground />
      <div className="mx-auto flex max-w-xl flex-col gap-8 p-6">
        <TodaySummary day={today} isLoading={isLoading} isError={isError} />

        <ScanCta />

        <RecentScans
          scans={today?.scans ?? []}
          isLoading={isLoading}
          isError={isError}
        />
      </div>
    </PageWrapper>
  );
}

export default DashboardPage;
