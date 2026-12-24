import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  clearStoredSession,
  getStoredToken,
  getStoredUser,
  onUnauthorized,
  setStoredSession,
} from '../api/client';
import { authApi, designsApi, systemApi, usersApi } from '../api/endpoints';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => getStoredUser());
  const [token, setToken] = useState(() => getStoredToken());
  const [authLoading, setAuthLoading] = useState(Boolean(getStoredToken()));
  const [health, setHealth] = useState(null);
  const [savedCount, setSavedCount] = useState(0);

  const refreshHealth = useCallback(async () => {
    try {
      const status = await systemApi.getHealth();
      setHealth(status);
      return status;
    } catch {
      setHealth({
        status: 'offline',
        database: 'disconnected',
        groq_configured: false,
        image_gen_provider: 'cloudflare',
        image_gen_configured: false,
      });
      return null;
    }
  }, []);

  const refreshSavedCount = useCallback(async () => {
    if (!getStoredToken()) {
      setSavedCount(0);
      return;
    }
    try {
      const res = await designsApi.list();
      setSavedCount(res?.total ?? res?.items?.length ?? 0);
    } catch {
      // Ignore silent badge refresh failures
    }
  }, []);

  const clearSession = useCallback(() => {
    clearStoredSession();
    setToken(null);
    setUser(null);
    setSavedCount(0);
  }, []);

  useEffect(() => {
    onUnauthorized(() => {
      clearSession();
    });
  }, [clearSession]);

  useEffect(() => {
    refreshHealth();
  }, [refreshHealth]);

  useEffect(() => {
    let active = true;
    async function hydrate() {
      if (!token) {
        setAuthLoading(false);
        return;
      }
      try {
        const me = await authApi.me();
        if (!active) return;
        setUser(me);
        setStoredSession(token, me);
        refreshSavedCount();
      } catch {
        if (!active) return;
        clearSession();
      } finally {
        if (active) setAuthLoading(false);
      }
    }
    hydrate();
    return () => {
      active = false;
    };
  }, [token, clearSession, refreshSavedCount]);

  const login = useCallback(async (email, password) => {
    const res = await authApi.login({ email, password });
    setStoredSession(res.access_token, res.user);
    setToken(res.access_token);
    setUser(res.user);
    return res;
  }, []);

  const register = useCallback(async (full_name, email, password) => {
    const res = await authApi.register({ full_name, email, password });
    setStoredSession(res.access_token, res.user);
    setToken(res.access_token);
    setUser(res.user);
    return res;
  }, []);

  const logout = useCallback(async () => {
    try {
      if (getStoredToken()) {
        await authApi.logout();
      }
    } catch {
      // Still clear client session even if token was already expired/revoked
    } finally {
      clearSession();
    }
  }, [clearSession]);

  const updateProfile = useCallback(async (full_name) => {
    const updated = await usersApi.updateProfile({ full_name });
    setUser(updated);
    setStoredSession(getStoredToken(), updated);
    return updated;
  }, []);

  const value = {
    user,
    token,
    isAuthenticated: Boolean(token && user),
    authLoading,
    health,
    savedCount,
    setSavedCount,
    refreshHealth,
    refreshSavedCount,
    login,
    register,
    logout,
    updateProfile,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return ctx;
}
