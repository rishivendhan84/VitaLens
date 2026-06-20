// Billing & subscription service.
//
// NOTE ON BASE URL: the shared `api` client in `./api` is configured against
// `${VITE_API_URL}/api/v1`, but the billing endpoints are mounted under
// `/api/billing/*` (root `/api`, not `/api/v1`). To reuse the project's
// token-attach + 401-refresh behaviour without polluting the shared client,
// we create a dedicated instance pointed at the `${VITE_API_URL}/api` base and
// mirror the same interceptors (matching the authService pattern).

import axios, {
  AxiosError,
  type AxiosInstance,
  type InternalAxiosRequestConfig,
} from 'axios';
import type { AuthTokens, SubscriptionTier } from '../types';

const API_URL = `${import.meta.env.VITE_API_URL}/api`;

interface RetriableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

const billingApi: AxiosInstance = axios.create({
  baseURL: API_URL,
});

// Attach the JWT access token to every outgoing request.
billingApi.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// On 401, attempt a single refresh, then replay the original request.
billingApi.interceptors.response.use(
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
        const { data } = await axios.post<AuthTokens>(
          `${import.meta.env.VITE_API_URL}/auth/refresh`,
          { refresh_token: refreshToken }
        );
        localStorage.setItem('access_token', data.access_token);
        localStorage.setItem('refresh_token', data.refresh_token);
        originalConfig.headers.Authorization = `Bearer ${data.access_token}`;
        return billingApi(originalConfig);
      } catch (refreshError) {
        localStorage.clear();
        return Promise.reject(refreshError);
      }
    }

    return Promise.reject(error);
  }
);

/** Hosted-checkout / portal redirect responses both return a Stripe URL. */
interface RedirectResponse {
  url: string;
}

/** Current subscription summary returned by GET /api/billing/subscription. */
export interface SubscriptionSummary {
  tier: SubscriptionTier;
  status: string;
  current_period_end: string | null;
}

/**
 * Create a Stripe Checkout session for upgrading to the paid tier.
 * Returns the hosted-checkout URL the browser should be redirected to.
 */
async function createCheckout(): Promise<string> {
  const { data } = await billingApi.post<RedirectResponse>('/billing/checkout');
  return data.url;
}

/**
 * Create a Stripe customer-portal session for managing an existing
 * subscription. Returns the portal URL the browser should be redirected to.
 */
async function createPortal(): Promise<string> {
  const { data } = await billingApi.post<RedirectResponse>('/billing/portal');
  return data.url;
}

/** Fetch the authenticated user's current tier + status + renewal date. */
async function getSubscription(): Promise<SubscriptionSummary> {
  const { data } = await billingApi.get<SubscriptionSummary>('/billing/subscription');
  return data;
}

export const billingService = {
  createCheckout,
  createPortal,
  getSubscription,
};

export default billingService;
