import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import { diaryService } from '../services/diaryService';
import type { DiaryDay, DiaryDaySummary } from '../types';

/** Query-key factory keeps diary cache keys consistent across the app. */
export const diaryKeys = {
  all: ['diary'] as const,
  today: () => [...diaryKeys.all, 'today'] as const,
  day: (date: string) => [...diaryKeys.all, 'day', date] as const,
  range: (start: string, end: string) =>
    [...diaryKeys.all, 'range', start, end] as const,
};

/** Today's diary day (totals + scans). */
export function useToday(): UseQueryResult<DiaryDay> {
  return useQuery({
    queryKey: diaryKeys.today(),
    queryFn: () => diaryService.getToday(),
  });
}

/**
 * Diary day for a specific date. Pass `null`/`undefined` to keep the query
 * disabled until a date is selected.
 */
export function useDiaryDay(date: string | null | undefined): UseQueryResult<DiaryDay> {
  return useQuery({
    queryKey: diaryKeys.day(date ?? ''),
    queryFn: () => diaryService.getDay(date as string),
    enabled: Boolean(date),
  });
}

/** Per-day aggregates across an inclusive date range. */
export function useDiaryRange(
  start: string | null | undefined,
  end: string | null | undefined
): UseQueryResult<DiaryDaySummary[]> {
  return useQuery({
    queryKey: diaryKeys.range(start ?? '', end ?? ''),
    queryFn: () => diaryService.getRange(start as string, end as string),
    enabled: Boolean(start) && Boolean(end),
  });
}
