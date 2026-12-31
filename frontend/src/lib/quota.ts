import type { ScanQuota } from '../types';

/** True when a free user has no scans left today. Paid users never run out. */
export function isQuotaExhausted(quota: ScanQuota): boolean {
  return !quota.unlimited && quota.remaining !== null && quota.remaining <= 0;
}

/** Badge text for the scan page. */
export function quotaLabel(quota: ScanQuota): string {
  return quota.unlimited
    ? 'Unlimited scans'
    : `${quota.remaining}/${quota.daily_cap} scans left`;
}
