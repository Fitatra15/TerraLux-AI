import axios from 'axios';

const API_BASE = '/api';
const CACHE_TTL_MS = 5 * 60 * 1000; // 5 minutes (F15-A)
const CACHE_PREFIX = 'terralux_cache_';
export const TOKEN_STORAGE_KEY = 'terralux_token';

export const apiClient = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 15000,
});

export function clearApiCache() {
  try {
    const keysToRemove = [];
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (key && key.startsWith(CACHE_PREFIX)) {
        keysToRemove.push(key);
      }
    }
    keysToRemove.forEach((k) => localStorage.removeItem(k));
  } catch (e) {
    // Ignore storage access errors
  }
}

// Intercepteur Auth JWT
apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_STORAGE_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Intercepteur 401 : purge token/cache et notifie l'application
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status;
    const reqUrl = error?.config?.url || '';
    const isAuthEndpoint = reqUrl.startsWith('/auth/login') || reqUrl.startsWith('/auth/register');
    if (status === 401 && !isAuthEndpoint) {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
      clearApiCache();
      window.dispatchEvent(new Event('terralux:unauthorized'));
    }
    return Promise.reject(error);
  }
);

/**
 * Cached GET helper scoped per session cache (cleared on login/logout/401)
 */
export async function cachedGet(url, params = {}) {
  const cacheKey = `${CACHE_PREFIX}${url}_${JSON.stringify(params)}`;
  const cached = localStorage.getItem(cacheKey);

  if (cached) {
    try {
      const parsed = JSON.parse(cached);
      if (Date.now() - parsed.timestamp < CACHE_TTL_MS) {
        return parsed.data;
      }
    } catch (e) {
      localStorage.removeItem(cacheKey);
    }
  }

  const response = await apiClient.get(url, { params });
  try {
    localStorage.setItem(cacheKey, JSON.stringify({
      timestamp: Date.now(),
      data: response.data
    }));
  } catch (e) {
    // Quota localStorage dépassé, ignorer
  }
  return response.data;
}

/**
 * Downloads a protected binary file (e.g. PDF) using the Bearer JWT header.
 */
export async function downloadAuthenticatedFile(url, fallbackFilename = 'document.pdf') {
  const response = await apiClient.get(url, { responseType: 'blob' });
  const blobUrl = URL.createObjectURL(response.data);
  const link = document.createElement('a');
  link.href = blobUrl;
  link.setAttribute('download', fallbackFilename);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
}

export default apiClient;
