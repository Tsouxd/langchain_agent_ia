import { useCallback, useEffect, useState } from "react";
import type { LoginInput, RegisterInput, User } from "../domain/models";
import {
  apiClient,
  getAuthToken,
  setAuthToken,
  setUnauthorizedHandler,
} from "../infrastructure/apiClient";

export function useAuth() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(() => Boolean(getAuthToken()));
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null);
      setError("Session expirée. Veuillez vous reconnecter.");
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  useEffect(() => {
    const token = getAuthToken();
    if (!token) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    apiClient
      .me()
      .then((me) => {
        if (!cancelled) {
          setUser(me);
          setError(null);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setAuthToken(null);
          setUser(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (input: LoginInput) => {
    setError(null);
    const result = await apiClient.login(input);
    setAuthToken(result.access_token);
    setUser(result.user);
    return result.user;
  }, []);

  const register = useCallback(async (input: RegisterInput) => {
    setError(null);
    const result = await apiClient.register(input);
    setAuthToken(result.access_token);
    setUser(result.user);
    return result.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      if (getAuthToken()) {
        await apiClient.logout();
      }
    } catch {
      /* déconnexion locale même si le token a déjà expiré */
    } finally {
      setAuthToken(null);
      setUser(null);
      setError(null);
    }
  }, []);

  return {
    user,
    loading,
    error,
    setError,
    login,
    register,
    logout,
  };
}
