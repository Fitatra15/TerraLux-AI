import React, { useState, useEffect } from 'react';
import { apiClient } from '../api/client';

/**
 * Loads a private authenticated image endpoint via Axios (Bearer token)
 * and renders it safely from a temporary object URL.
 */
export default function AuthenticatedImage({ url, alt, className }) {
  const [blobUrl, setBlobUrl] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl = null;
    if (!url) {
      setFailed(true);
      return undefined;
    }

    const normalizedUrl = url.startsWith('/api/') ? url.slice(4) : url;
    apiClient
      .get(normalizedUrl, { responseType: 'blob' })
      .then((res) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(res.data);
        setBlobUrl(objectUrl);
        setFailed(false);
      })
      .catch(() => {
        if (active) setFailed(true);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url]);

  if (failed) {
    return (
      <div className={`${className || ''} flex items-center justify-center bg-gray-100 text-[10px] font-mono text-gray-500`}>
        Image unavailable
      </div>
    );
  }
  if (!blobUrl) {
    return <div className={`${className || ''} bg-gray-100 animate-pulse`} />;
  }
  return <img src={blobUrl} alt={alt || 'Parcel photo'} className={className} />;
}
