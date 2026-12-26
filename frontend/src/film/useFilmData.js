import { useEffect, useState } from 'react';
import apiClient from '../api/client';
import { DEFAULT_SCENES } from './director';

/**
 * Public film data loader. Prefers the consolidated `/journey/film` payload;
 * if it is unreachable, the seven legacy journey slices are fetched
 * independently and wrapped into the same shape. Every degraded slice keeps an
 * explicit UNAVAILABLE status instead of blocking the sequence.
 */
const FALLBACK_ENDPOINTS = {
  context: '/journey/context',
  climate: '/journey/climate',
  soil: '/journey/soil',
  recommendation: '/journey/recommendation',
  farm: '/journey/farm',
  growth: '/journey/growth',
  market: '/journey/market',
};

const unavailableSlice = (error) => ({
  data_status: 'UNAVAILABLE',
  error: error || 'Request failed',
  provenance: [],
});

export function useFilmData() {
  const [film, setFilm] = useState(null);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState({});

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const response = await apiClient.get('/journey/film', { timeout: 20000 });
        if (alive) {
          setFilm(response.data);
          setLoading(false);
          return;
        }
      } catch (error) {
        setFailed({ film: error?.response?.status || error?.message || 'network error' });
      }

      const entries = await Promise.all(
        Object.entries(FALLBACK_ENDPOINTS).map(async ([key, url]) => {
          try {
            const response = await apiClient.get(url, { timeout: 15000 });
            return [key, response.data];
          } catch (error) {
            const detail = error?.response?.status
              ? `HTTP ${error.response.status}`
              : error?.message || 'network error';
            return [key, unavailableSlice(detail)];
          }
        }),
      );
      const slices = Object.fromEntries(entries);
      if (!alive) return;
      setFailed(Object.fromEntries(
        entries.filter(([, slice]) => slice?.data_status === 'UNAVAILABLE')
          .map(([key, slice]) => [key, slice.error]),
      ));
      setFilm({
        contract_version: 'fallback-slices-v1',
        auto_presentation: true,
        visitor_controls: false,
        scenes: DEFAULT_SCENES,
        parcel_identity: slices.context?.parcel || { country: 'LUX', latitude: 49.4958, longitude: 5.9806 },
        slices,
        bindings: [],
        sources_inventory: [],
      });
      setLoading(false);
    })();
    return () => { alive = false; };
  }, []);

  return { film, loading, failed };
}
