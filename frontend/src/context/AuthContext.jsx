import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { apiClient, clearApiCache, TOKEN_STORAGE_KEY } from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_STORAGE_KEY));
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    clearApiCache();
    setToken(null);
    setUser(null);
  }, []);

  const loadCurrentUser = useCallback(async () => {
    const storedToken = localStorage.getItem(TOKEN_STORAGE_KEY);
    if (!storedToken) {
      setUser(null);
      setToken(null);
      setLoading(false);
      return;
    }
    try {
      const res = await apiClient.get('/me');
      setToken(storedToken);
      setUser(res.data);
    } catch (err) {
      logout();
    } finally {
      setLoading(false);
    }
  }, [logout]);

  useEffect(() => {
    loadCurrentUser();
    const handleUnauthorized = () => logout();
    window.addEventListener('terralux:unauthorized', handleUnauthorized);
    return () => window.removeEventListener('terralux:unauthorized', handleUnauthorized);
  }, [loadCurrentUser, logout]);

  const login = async (email, password) => {
    clearApiCache();
    const res = await apiClient.post('/auth/login', { email, password });
    const accessToken = res.data.access_token;
    localStorage.setItem(TOKEN_STORAGE_KEY, accessToken);
    setToken(accessToken);
    const me = await apiClient.get('/me');
    setUser(me.data);
    return me.data;
  };

  const register = async (email, password, role = 'farmer', language = 'en') => {
    await apiClient.post('/auth/register', { email, password, role, language });
    return login(email, password);
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, isAuthenticated: Boolean(token && user), login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return ctx;
}
