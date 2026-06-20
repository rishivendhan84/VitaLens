import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import type { AuthTokens, User } from '../types';
import { authService, type RegisterPayload } from '../services/authService';
import { AuthContext, type AuthContextValue } from './authContextValue';

function persistTokens(tokens: AuthTokens): void {
  localStorage.setItem('access_token', tokens.access_token);
  localStorage.setItem('refresh_token', tokens.refresh_token);
}

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  // On mount, hydrate the session from a persisted access token.
  useEffect(() => {
    const token = localStorage.getItem('access_token');

    if (!token) {
      setIsLoading(false);
      return;
    }

    let active = true;
    authService
      .getMe()
      .then((me) => {
        if (active) {
          setUser(me);
        }
      })
      .catch(() => {
        localStorage.clear();
        if (active) {
          setUser(null);
        }
      })
      .finally(() => {
        if (active) {
          setIsLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string): Promise<void> => {
    const tokens = await authService.login(email, password);
    persistTokens(tokens);
    const me = await authService.getMe();
    setUser(me);
  }, []);

  const register = useCallback(async (payload: RegisterPayload): Promise<User> => {
    const created = await authService.register(payload);
    const tokens = await authService.login(payload.email, payload.password);
    persistTokens(tokens);
    const me = await authService.getMe();
    setUser(me);
    return created;
  }, []);

  const logout = useCallback((): void => {
    localStorage.clear();
    setUser(null);
  }, []);

  const refreshUser = useCallback(async (): Promise<void> => {
    const me = await authService.getMe();
    setUser(me);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      isAuthenticated: user !== null,
      login,
      register,
      logout,
      refreshUser,
    }),
    [user, isLoading, login, register, logout, refreshUser]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
