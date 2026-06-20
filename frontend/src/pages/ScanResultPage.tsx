import { useParams, useNavigate, Link } from 'react-router-dom';
import { PageWrapper } from '../components/layout/PageWrapper';
import { MeshBackground } from '../components/layout/MeshBackground';
import { GlassCard } from '../components/ui/GlassCard';
import { GradientButton } from '../components/ui/GradientButton';
import { EditableItemList } from '../components/scan/EditableItemList';
import { LiveMacroSummary } from '../components/scan/LiveMacroSummary';
import { ScanProgress } from '../components/scan/ScanProgress';
import { useScan, useUpdatePortion } from '../hooks/useScans';
import type { PortionMultiplier } from '../types';

/** /scan/:id — editable food items + live macro totals for a single scan. */
export function ScanResultPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const scanId = id ? Number.parseInt(id, 10) : undefined;
  const validId = typeof scanId === 'number' && Number.isFinite(scanId) ? scanId : undefined;

  const scanQuery = useScan(validId);
  const updatePortion = useUpdatePortion();

  const handlePortionChange = (itemId: number, multiplier: PortionMultiplier): void => {
    if (validId === undefined) {
      return;
    }
    updatePortion.mutate({ scanId: validId, itemId, multiplier });
  };

  const scan = scanQuery.data;

  return (
    <PageWrapper>
      <MeshBackground />
      <div className="mx-auto min-h-screen max-w-2xl p-6">
        <div className="mb-4 flex items-center justify-between">
          <Link to="/scan" className="text-sm font-semibold text-purple-600 hover:text-purple-700">
            ← New scan
          </Link>
          <Link to="/diary" className="text-sm font-semibold text-purple-600 hover:text-purple-700">
            Diary
          </Link>
        </div>

        <GlassCard className="w-full">
          <h1 className="mb-4 text-2xl font-bold text-gray-800">Scan Result</h1>

          {scanQuery.isLoading && (
            <p className="text-sm text-gray-600">Loading your scan…</p>
          )}

          {scanQuery.isError && (
            <div className="space-y-4">
              <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600" role="alert">
                We couldn&apos;t load this scan. It may have been removed.
              </p>
              <GradientButton type="button" onClick={() => navigate('/scan')} className="w-full">
                Back to scanning
              </GradientButton>
            </div>
          )}

          {scan && scan.status === 'processing' && <ScanProgress />}

          {scan && scan.status === 'failed' && (
            <div className="space-y-4">
              <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600" role="alert">
                This scan failed to process. Please try scanning again.
              </p>
              <GradientButton type="button" onClick={() => navigate('/scan')} className="w-full">
                Try another photo
              </GradientButton>
            </div>
          )}

          {scan && scan.status === 'complete' && (
            <div className="space-y-6">
              <LiveMacroSummary items={scan.food_items} />
              <EditableItemList
                items={scan.food_items}
                onPortionChange={handlePortionChange}
                isUpdating={updatePortion.isPending}
              />
              {updatePortion.isError && (
                <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600" role="alert">
                  Couldn&apos;t save that portion change. Please try again.
                </p>
              )}
            </div>
          )}
        </GlassCard>
      </div>
    </PageWrapper>
  );
}

export default ScanResultPage;
