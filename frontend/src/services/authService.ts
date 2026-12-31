// Auth & consent service.
//
// NOTE ON BASE URL: the shared `api` client in `./api` is configured against
// `${VITE_API_URL}/api/v1`, but the auth and consent endpoints are mounted at
// the application ROOT (`/auth/*`, `/consent`) — not under `/api/v1`. To reuse
// the project's token-attach + 401-refresh behaviour without polluting the
// shared client, we create a dedicated instance pointed at the root base URL
// and mirror the same interceptors.

import axios, {
  AxiosError,
  type AxiosInstance,
  type InternalAxiosRequestConfig,
} from 'axios';
import type { AuthTokens, Consent, User } from '../types';

const ROOT_URL = `${import.meta.env.VITE_API_URL}`;

interface RetriableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

const authApi: AxiosInstance = axios.create({
  baseURL: ROOT_URL,
});

// Attach the JWT access token to every outgoing request.
authApi.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// On 401, attempt a single refresh, then replay the original request.
authApi.interceptors.response.use(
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
        return authApi(originalConfig);
      } catch (refreshError) {
        localStorage.clear();
        return Promise.reject(refreshError);
      }
    }

    return Promise.reject(error);
  }
);

export interface RegisterPayload {
  email: string;
  password: string;
  full_name?: string;
  data_processing_opt_in: boolean;
  model_training_opt_in: boolean;
}

export interface ConsentPayload {
  data_processing_opt_in: boolean;
  model_training_opt_in: boolean;
}

/**
 * Create a new account. The backend records initial consent alongside the
 * user so the opt-in flags are passed through here.
 */
async function register(payload: RegisterPayload): Promise<User> {
  const { data } = await authApi.post<User>('/auth/register', payload);
  return data;
}

/**
 * Exchange credentials for access + refresh tokens.
 *
 * The backend `/auth/login` endpoint accepts a JSON body with `email` and
 * `password` (see backend `LoginRequest`) and returns an access/refresh pair.
 */
async function login(email: string, password: string): Promise<AuthTokens> {
  const { data } = await authApi.post<AuthTokens>('/auth/login', {
    email,
    password,
  });
  return data;
}

/** Trade a refresh token for a fresh pair of tokens. */
async function refresh(refreshToken: string): Promise<AuthTokens> {
  const { data } = await authApi.post<AuthTokens>('/auth/refresh', {
    refresh_token: refreshToken,
  });
  return data;
}

/** Fetch the currently authenticated user. */
async function getMe(): Promise<User> {
  const { data } = await authApi.get<User>('/auth/me');
  return data;
}

/** Get the current consent state for the authenticated user. */
async function getConsent(): Promise<Consent> {
  const { data } = await authApi.get<Consent>('/consent/');
  return data;
}

/** Record or update the authenticated user's consent opt-ins. */
async function setConsent(payload: ConsentPayload): Promise<Consent> {
  const { data } = await authApi.post<Consent>('/consent/', payload);
  return data;
}

export const authService = {
  register,
  login,
  refresh,
  getMe,
  getConsent,
  setConsent,
};

export default authService;
