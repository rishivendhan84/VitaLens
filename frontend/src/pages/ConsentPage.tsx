import { useEffect, useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { PageWrapper } from '../components/layout/PageWrapper';
import { MeshBackground } from '../components/layout/MeshBackground';
import { GlassCard } from '../components/ui/GlassCard';
import { GradientButton } from '../components/ui/GradientButton';
import { authService, type ConsentPayload } from '../services/authService';
import type { Consent } from '../types';

export function ConsentPage() {
  const queryClient = useQueryClient();

  const consentQuery = useQuery<Consent>({
    queryKey: ['consent'],
    queryFn: () => authService.getConsent(),
  });

  const [dataProcessingOptIn, setDataProcessingOptIn] = useState<boolean>(false);
  const [modelTrainingOptIn, setModelTrainingOptIn] = useState<boolean>(false);

  // Sync local form state once the server value resolves.
  useEffect(() => {
    if (consentQuery.data) {
      setDataProcessingOptIn(consentQuery.data.data_processing_opt_in);
      setModelTrainingOptIn(consentQuery.data.model_training_opt_in);
    }
  }, [consentQuery.data]);

  const mutation = useMutation<Consent, unknown, ConsentPayload>({
    mutationFn: (payload) => authService.setConsent(payload),
    onSuccess: (data) => {
      queryClient.setQueryData(['consent'], data);
    },
  });

  const handleSave = (): void => {
    mutation.mutate({
      data_processing_opt_in: dataProcessingOptIn,
      model_training_opt_in: modelTrainingOptIn,
    });
  };

  return (
    <PageWrapper>
      <MeshBackground />
      <div className="flex min-h-screen items-center justify-center p-6">
        <GlassCard className="w-full max-w-lg">
          <h1 className="mb-1 text-2xl font-bold text-gray-800">Privacy &amp; Consent</h1>
          <p className="mb-6 text-sm text-gray-600">
            Control how VitaLens uses your data. You can update these preferences at any time.
          </p>

          {consentQuery.isLoading && <p className="text-sm text-gray-600">Loading your preferences…</p>}

          {consentQuery.isError && (
            <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600" role="alert">
              Unable to load your consent preferences. Please try again later.
            </p>
          )}

          {!consentQuery.isLoading && !consentQuery.isError && (
            <div className="space-y-4">
              <label className="flex items-start gap-3 rounded-xl border border-white/30 bg-white/30 p-4 text-sm text-gray-700">
                <input
                  type="checkbox"
                  className="mt-1 h-4 w-4 shrink-0 accent-purple-500"
                  checked={dataProcessingOptIn}
                  onChange={(e) => setDataProcessingOptIn(e.target.checked)}
                />
                <span>
                  <span className="font-semibold">Data processing</span>
                  <br />
                  Allow VitaLens to process my data to analyse meals and provide nutrition
                  insights. This is required to use the app.
                </span>
              </label>

              <label className="flex items-start gap-3 rounded-xl border border-white/30 bg-white/30 p-4 text-sm text-gray-700">
                <input
                  type="checkbox"
                  className="mt-1 h-4 w-4 shrink-0 accent-purple-500"
                  checked={modelTrainingOptIn}
                  onChange={(e) => setModelTrainingOptIn(e.target.checked)}
                />
                <span>
                  <span className="font-semibold">Model training</span>
                  <br />
                  Allow VitaLens to use my anonymised data to improve its models. This is
                  optional.
                </span>
              </label>

              {mutation.isError && (
                <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600" role="alert">
                  Unable to save your preferences. Please try again.
                </p>
              )}

              {mutation.isSuccess && (
                <p className="rounded-lg bg-green-50 px-3 py-2 text-sm text-green-600">
                  Your preferences have been saved.
                </p>
              )}

              <GradientButton
                type="button"
                onClick={handleSave}
                disabled={mutation.isPending}
                className="w-full"
              >
                {mutation.isPending ? 'Saving…' : 'Save preferences'}
              </GradientButton>
            </div>
          )}
        </GlassCard>
      </div>
    </PageWrapper>
  );
}

export default ConsentPage;
