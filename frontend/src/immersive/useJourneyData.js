import { useEffect, useState } from 'react';
import apiClient from '../api/client';

/**
 * Public journey data loader shared by the immersive 3D experience.
 * Each slice degrades independently to an explicit UNAVAILABLE payload instead
 * of blocking the scene.
 */
export const JOURNEY_ENDPOINTS = {
  context: '/journey/context',
  climate: '/journey/climate',
  soil: '/journey/soil',
  recommendation: '/journey/recommendation',
  farm: '/journey/farm',
  growth: '/journey/growth',
  market: '/journey/market',
};

const UNAVAILABLE_SLICE = (error) => ({
  data_status: 'UNAVAILABLE',
  error: error || 'Request failed',
  provenance: [],
});

export function useJourneyData() {
  const [data, setData] = useState({});
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState({});

  useEffect(() => {
    let alive = true;
    const calls = Object.entries(JOURNEY_ENDPOINTS).map(async ([key, url]) => {
      try {
        const response = await apiClient.get(url, { timeout: 20000 });
        return [key, response.data];
      } catch (error) {
        const detail = error?.response?.status
          ? `HTTP ${error.response.status}`
          : error?.message || 'network error';
        return [key, UNAVAILABLE_SLICE(detail)];
      }
    });

    Promise.all(calls).then((entries) => {
      if (!alive) return;
      setData(Object.fromEntries(entries));
      setFailed(Object.fromEntries(
        entries.filter(([, slice]) => slice?.data_status === 'UNAVAILABLE' && slice?.error)
          .map(([key, slice]) => [key, slice.error]),
      ));
      setLoading(false);
    });

    return () => { alive = false; };
  }, []);

  return { data, loading, failed };
}
