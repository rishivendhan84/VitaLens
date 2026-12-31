// Checks that the services read the response shapes the backend really sends.
import axios, { type AxiosAdapter } from 'axios';
import { beforeEach, expect, it, vi } from 'vitest';
import { isQuotaExhausted, quotaLabel } from '../lib/quota';

const responses: Record<string, unknown> = {
  '/api/scans': { items: [{ id: 7 }], total: 1, skip: 0, limit: 20 },
  '/api/diary/range': {
    start: '2026-01-01',
    end: '2026-01-02',
    days: [{ log_date: '2026-01-01', scan_count: 1 }],
  },
};

const adapter: AxiosAdapter = async (config) => ({
  data: responses[config.url ?? ''],
  status: 200,
  statusText: 'OK',
  headers: {},
  config,
});

beforeEach(() => {
  vi.stubGlobal('localStorage', { getItem: () => null });
  axios.defaults.adapter = adapter;
  vi.resetModules();
});

it('lists the scans inside the page object', async () => {
  const { scanService } = await import('./scanService');
  expect(await scanService.listScans()).toEqual([{ id: 7 }]);
});

it('lists the days inside the diary range object', async () => {
  const { diaryService } = await import('./diaryService');
  expect(await diaryService.getRange('2026-01-01', '2026-01-02')).toEqual([
    { log_date: '2026-01-01', scan_count: 1 },
  ]);
});

it('never blocks a paid user from scanning', () => {
  const paid = {
    tier: 'paid' as const,
    used_today: 40,
    daily_cap: null,
    remaining: null,
    unlimited: true,
  };
  expect(isQuotaExhausted(paid)).toBe(false);
  expect(quotaLabel(paid)).toBe('Unlimited scans');
});

it('blocks a free user only when no scans are left', () => {
  const free = (remaining: number) => ({
    tier: 'free' as const,
    used_today: 3 - remaining,
    daily_cap: 3,
    remaining,
    unlimited: false,
  });
  expect(isQuotaExhausted(free(1))).toBe(false);
  expect(quotaLabel(free(1))).toBe('1/3 scans left');
  expect(isQuotaExhausted(free(0))).toBe(true);
});
