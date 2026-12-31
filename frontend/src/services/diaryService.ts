// Daily diary service.
//
// NOTE ON BASE URL: the shared `api` client in `./api` is configured against
// `${VITE_API_URL}/api/v1`, but the diary endpoints are mounted under `/api`
// (e.g. `/api/diary`) — NOT under `/api/v1`. To reuse the project's
// token-attach + 401-refresh behaviour without polluting the shared client,
// we create a dedicated instance pointed at the root base URL and mirror the
// same interceptors (matching the approach in `authService.ts`).

import axios, {
  AxiosError,
  type AxiosInstance,
  type InternalAxiosRequestConfig,
} from 'axios';
import type { AuthTokens, DiaryDay, DiaryDaySummary, DiaryRange } from '../types';

const ROOT_URL = `${import.meta.env.VITE_API_URL}`;

interface RetriableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

const diaryApi: AxiosInstance = axios.create({
  baseURL: ROOT_URL,
});

// Attach the JWT access token to every outgoing request.
diaryApi.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// On 401, attempt a single refresh, then replay the original request.
diaryApi.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalConfig = error.config as RetriableRequestConfig | undefined;

    if (error.response?.status === 401 && originalConfig && !originalConfig._retry) {
      originalConfig._retry = true;
      const refreshToken = localStorage.getItem('refresh_token');

      if (!refreshToken) {
        localStorage.clear();
        return Promise.reject(error);
      }

      try {
        const { data } = await axios.post<AuthTokens>(`${ROOT_URL}/auth/refresh`, {
          refresh_token: refreshToken,
        });
        localStorage.setItem('access_token', data.access_token);
        localStorage.setItem('refresh_token', data.refresh_token);
        originalConfig.headers.Authorization = `Bearer ${data.access_token}`;
        return diaryApi(originalConfig);
      } catch (refreshError) {
        localStorage.clear();
        return Promise.reject(refreshError);
      }
    }

    return Promise.reject(error);
  }
);

/** Today's diary day: aggregated totals plus today's scans. */
async function getToday(): Promise<DiaryDay> {
  const { data } = await diaryApi.get<DiaryDay>('/api/diary');
  return data;
}

/**
 * Diary day for a specific calendar date.
 * @param date ISO date string (YYYY-MM-DD).
 */
async function getDay(date: string): Promise<DiaryDay> {
  const { data } = await diaryApi.get<DiaryDay>(`/api/diary/${date}`);
  return data;
}

/**
 * Per-day aggregates across an inclusive date range (trend preview).
 * @param start ISO date string (YYYY-MM-DD).
 * @param end   ISO date string (YYYY-MM-DD).
 */
async function getRange(start: string, end: string): Promise<DiaryDaySummary[]> {
  const { data } = await diaryApi.get<DiaryRange>('/api/diary/range', {
    params: { start, end },
  });
  return data.days;
}

export const diaryService = {
  getToday,
  getDay,
  getRange,
};

export default diaryService;
