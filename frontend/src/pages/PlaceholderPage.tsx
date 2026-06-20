import { PageWrapper } from '../components/layout/PageWrapper';
import { GlassCard } from '../components/ui/GlassCard';
import { MeshBackground } from '../components/layout/MeshBackground';

interface PlaceholderPageProps {
  title: string;
}

/**
 * Foundation-phase placeholder. Each route renders this until the
 * corresponding module agent replaces it with the real page.
 */
export function PlaceholderPage({ title }: PlaceholderPageProps) {
  return (
    <PageWrapper>
      <MeshBackground />
      <div className="flex min-h-screen items-center justify-center p-6">
        <GlassCard className="max-w-md text-center">
          <h1 className="text-2xl font-bold text-gray-800">{title}</h1>
          <p className="mt-2 text-gray-600">Coming soon — VitaLens foundation scaffold.</p>
        </GlassCard>
      </div>
    </PageWrapper>
  );
}
