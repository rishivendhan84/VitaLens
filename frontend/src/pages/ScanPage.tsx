import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { isAxiosError } from 'axios';
import { PageWrapper } from '../components/layout/PageWrapper';
import { MeshBackground } from '../components/layout/MeshBackground';
import { GlassCard } from '../components/ui/GlassCard';
import { GradientButton } from '../components/ui/GradientButton';
import { ImageUploader } from '../components/scan/ImageUploader';
import { ScanProgress } from '../components/scan/ScanProgress';
import { useQuota, useUploadScan } from '../hooks/useScans';
import { isQuotaExhausted, quotaLabel } from '../lib/quota';

/** True when the backend refused the scan because consent is missing. */
function isConsentError(error: unknown): boolean {
  if (!isAxiosError(error)) {
    return false;
  }
  const data = error.response?.data as { error?: { code?: string } } | undefined;
  return data?.error?.code === 'CONSENT_REQUIRED';
}

/** /scan — pick a meal photo, upload it, then jump to the result page. */
export function ScanPage() {
  const navigate = useNavigate();
  const quotaQuery = useQuota();
  const uploadScan = useUploadScan();
  const [file, setFile] = useState<File | null>(null);

  const quota = quotaQuery.data;
  const quotaExhausted = quota ? isQuotaExhausted(quota) : false;
  const isUploading = uploadScan.isPending;

  const handleScan = (): void => {
    if (!file || quotaExhausted) {
      return;
    }
    uploadScan.mutate(file, {
      onSuccess: (scan) => {
        navigate(`/scan/${scan.id}`);
      },
    });
  };

  return (
    <PageWrapper>
      <MeshBackground />
      <div className="flex min-h-screen items-center justify-center p-6">
        <GlassCard className="w-full max-w-xl">
          <div className="mb-5 flex items-start justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold text-gray-800">Scan a Meal</h1>
              <p className="mt-1 text-sm text-gray-600">
                Upload a photo and VitaLens breaks down the macros.
              </p>
            </div>
            {quota && (
              <span
                className={[
                  'shrink-0 rounded-full px-3 py-1 text-xs font-semibold',
                  quotaExhausted
                    ? 'bg-red-100 text-red-700'
                    : 'bg-purple-100 text-purple-700',
                ].join(' ')}
              >
                {quotaLabel(quota)}
              </span>
            )}
          </div>

          {isUploading ? (
            <ScanProgress />
          ) : (
            <div className="space-y-4">
              <ImageUploader onSelect={setFile} disabled={quotaExhausted} />

              {quotaExhausted && (
                <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600" role="alert">
                  You have used all of today&apos;s free scans. Upgrade for unlimited scans.
                </p>
              )}

              {uploadScan.isError && (
                <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600" role="alert">
                  {isConsentError(uploadScan.error) ? (
                    <>
                      We need your permission to process meal photos before you can scan.{' '}
                      <Link to="/consent" className="font-semibold underline">
                        Review your consent
                      </Link>
                    </>
                  ) : (
                    'Something went wrong while scanning your meal. Please try again.'
                  )}
                </p>
              )}

              <GradientButton
                type="button"
                onClick={handleScan}
                disabled={!file || quotaExhausted}
                className="w-full"
              >
                Scan meal
              </GradientButton>
            </div>
          )}
        </GlassCard>
      </div>
    </PageWrapper>
  );
}

export default ScanPage;
