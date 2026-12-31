// Scan & macro-breakdown service (Module 2).
//
// NOTE ON BASE URL: the shared `api` client in `./api` is configured against
// `${VITE_API_URL}/api/v1`, but the scan endpoints are mounted under `/api/*`
// (e.g. `/api/scans`), NOT under `/api/v1`. To reuse the project's
// token-attach + 401-refresh behaviour without colliding with the versioned
// prefix, we create a dedicated instance pointed at the application root and
// mirror the same interceptors — matching the pattern used by `authService`.

import axios, {
  AxiosError,
  type AxiosInstance,
  type InternalAxiosRequestConfig,
} from 'axios';
import type { AuthTokens, PortionMultiplier, Scan, ScanPage, ScanQuota } from '../types';

const ROOT_URL = `${import.meta.env.VITE_API_URL}`;

interface RetriableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

const scanApi: AxiosInstance = axios.create({
  baseURL: ROOT_URL,
});

// Attach the JWT access token to every outgoing request.
scanApi.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// On 401, attempt a single refresh, then replay the original request.
scanApi.interceptors.response.use(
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
        return scanApi(originalConfig);
      } catch (refreshError) {
        localStorage.clear();
        return Promise.reject(refreshError);
      }
    }

    return Promise.reject(error);
  }
);

/**
 * Upload a meal image and run the hybrid scan pipeline. The backend expects a
 * multipart form with the image under the `image` field and returns the fully
 * resolved scan (food items + totals).
 */
async function uploadScan(file: File): Promise<Scan> {
  const form = new FormData();
  form.append('image', file);

  const { data } = await scanApi.post<Scan>('/api/scans', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return data;
}

/** List the authenticated user's scans (most recent first, server-paginated). */
async function listScans(): Promise<Scan[]> {
  const { data } = await scanApi.get<ScanPage>('/api/scans');
  return data.items;
}

/** Fetch a single scan with its food items. */
async function getScan(id: number): Promise<Scan> {
  const { data } = await scanApi.get<Scan>(`/api/scans/${id}`);
  return data;
}

/** Get the remaining scan quota for today vs. the user's tier cap. */
async function getQuota(): Promise<ScanQuota> {
  const { data } = await scanApi.get<ScanQuota>('/api/scans/quota');
  return data;
}

/**
 * Correct a food item's portion multiplier. The backend recomputes and
 * persists the affected macros and returns the updated scan.
 */
async function updatePortion(
  scanId: number,
  itemId: number,
  multiplier: PortionMultiplier
): Promise<Scan> {
  const { data } = await scanApi.patch<Scan>(`/api/scans/${scanId}/items/${itemId}`, {
    portion_multiplier: multiplier,
  });
  return data;
}

/** Permanently delete a scan. */
async function deleteScan(id: number): Promise<void> {
  await scanApi.delete(`/api/scans/${id}`);
}

export const scanService = {
  uploadScan,
  listScans,
  getScan,
  getQuota,
  updatePortion,
  deleteScan,
};

export default scanService;
