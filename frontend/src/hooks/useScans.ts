// React Query hooks for the scan & macro-breakdown module.

import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from '@tanstack/react-query';
import type { PortionMultiplier, Scan, ScanQuota } from '../types';
import { scanService } from '../services/scanService';
import { sumMacros } from '../lib/macros';

const scanKeys = {
  all: ['scans'] as const,
  list: () => [...scanKeys.all, 'list'] as const,
  detail: (id: number) => [...scanKeys.all, 'detail', id] as const,
  quota: () => [...scanKeys.all, 'quota'] as const,
};

export { scanKeys };

/** List the authenticated user's scans. */
export function useScans(): UseQueryResult<Scan[]> {
  return useQuery({
    queryKey: scanKeys.list(),
    queryFn: () => scanService.listScans(),
  });
}

/** Fetch a single scan. Polls while the scan is still processing. */
export function useScan(id: number | undefined): UseQueryResult<Scan> {
  return useQuery({
    queryKey: scanKeys.detail(id ?? -1),
    queryFn: () => scanService.getScan(id as number),
    enabled: typeof id === 'number' && id > 0,
    refetchInterval: (query) =>
      query.state.data?.status === 'processing' ? 2000 : false,
  });
}

/** Remaining scan quota for today vs. the user's tier cap. */
export function useQuota(): UseQueryResult<ScanQuota> {
  return useQuery({
    queryKey: scanKeys.quota(),
    queryFn: () => scanService.getQuota(),
  });
}

/** Upload a meal image; seeds the detail cache and invalidates list + quota. */
export function useUploadScan(): UseMutationResult<Scan, unknown, File> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => scanService.uploadScan(file),
    onSuccess: (scan) => {
      queryClient.setQueryData(scanKeys.detail(scan.id), scan);
      void queryClient.invalidateQueries({ queryKey: scanKeys.list() });
      void queryClient.invalidateQueries({ queryKey: scanKeys.quota() });
    },
  });
}

export interface UpdatePortionVariables {
  scanId: number;
  itemId: number;
  multiplier: PortionMultiplier;
}

interface UpdatePortionContext {
  previous: Scan | undefined;
}

/**
 * Correct a food item's portion multiplier with an optimistic update so the
 * stepper and live macro totals react instantly. The cached scan's item is
 * updated locally and the totals are recomputed from the effective macros;
 * the server response then reconciles the cache.
 */
export function useUpdatePortion(): UseMutationResult<
  Scan,
  unknown,
  UpdatePortionVariables,
  UpdatePortionContext
> {
  const queryClient = useQueryClient();

  return useMutation<Scan, unknown, UpdatePortionVariables, UpdatePortionContext>({
    mutationFn: ({ scanId, itemId, multiplier }) =>
      scanService.updatePortion(scanId, itemId, multiplier),
    onMutate: async ({ scanId, itemId, multiplier }) => {
      await queryClient.cancelQueries({ queryKey: scanKeys.detail(scanId) });

      const previous = queryClient.getQueryData<Scan>(scanKeys.detail(scanId));

      if (previous) {
        const food_items = previous.food_items.map((item) =>
          item.id === itemId
            ? { ...item, portion_multiplier: multiplier, was_corrected: true }
            : item
        );
        const totals = sumMacros(food_items);

        queryClient.setQueryData<Scan>(scanKeys.detail(scanId), {
          ...previous,
          food_items,
          total_calories: totals.calories,
          total_protein: totals.protein,
          total_carbs: totals.carbs,
          total_fat: totals.fat,
        });
      }

      return { previous };
    },
    onError: (_error, variables, context) => {
      if (context?.previous) {
        queryClient.setQueryData(scanKeys.detail(variables.scanId), context.previous);
      }
    },
    onSuccess: (scan) => {
      queryClient.setQueryData(scanKeys.detail(scan.id), scan);
    },
    onSettled: (_data, _error, variables) => {
      void queryClient.invalidateQueries({ queryKey: scanKeys.detail(variables.scanId) });
    },
  });
}
