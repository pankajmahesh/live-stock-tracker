/**
 * React Hook for Always-Fresh Data
 * Ensures UI always fetches latest data from server, never cached
 */

import { useEffect, useState, useRef } from 'react';

interface FetchOptions {
  method?: string;
  headers?: Record<string, string>;
  body?: any;
}

export function useFreshData<T>(
  url: string,
  options: FetchOptions = {},
  dependencies: any[] = []
) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);
  const fetchControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true);
        setError(null);

        // Abort previous request if any
        if (fetchControllerRef.current) {
          fetchControllerRef.current.abort();
        }

        // Create new request with abort controller
        fetchControllerRef.current = new AbortController();

        // Add cache-busting query parameter
        const urlWithBuster = new URL(url, window.location.origin);
        urlWithBuster.searchParams.set('_t', Date.now().toString());

        // Force fresh data headers
        const headers = {
          'Cache-Control': 'no-store, no-cache, must-revalidate, max-age=0',
          'Pragma': 'no-cache',
          'X-Fresh-Data': 'true',
          ...options.headers,
        };

        const response = await fetch(urlWithBuster.toString(), {
          ...options,
          method: options.method || 'GET',
          headers,
          signal: fetchControllerRef.current.signal,
          // Force network request, ignore cache
          cache: 'no-store',
        });

        if (!response.ok) {
          throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }

        const result = await response.json();
        setData(result);
      } catch (err) {
        // Ignore abort errors
        if (err instanceof Error && err.name !== 'AbortError') {
          console.error(`Failed to fetch ${url}:`, err);
          setError(err);
        }
      } finally {
        setLoading(false);
      }
    };

    fetchData();

    return () => {
      // Cleanup: abort pending request
      if (fetchControllerRef.current) {
        fetchControllerRef.current.abort();
      }
    };
  }, [url, ...dependencies]);

  return { data, loading, error };
}

/**
 * Manually refetch fresh data
 * Use this in event handlers to force a refresh
 */
export async function refetchFreshData(url: string) {
  try {
    const urlWithBuster = new URL(url, window.location.origin);
    urlWithBuster.searchParams.set('_t', Date.now().toString());

    const response = await fetch(urlWithBuster.toString(), {
      method: 'GET',
      headers: {
        'Cache-Control': 'no-store, no-cache, must-revalidate, max-age=0',
        'Pragma': 'no-cache',
        'X-Fresh-Data': 'true',
      },
      cache: 'no-store',
    });

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    return await response.json();
  } catch (err) {
    console.error(`Refetch failed for ${url}:`, err);
    throw err;
  }
}

/**
 * Poll for fresh data at intervals
 * Useful for real-time updates
 */
export function usePollingFreshData<T>(
  url: string,
  intervalMs: number = 30000, // 30 seconds default
  options: FetchOptions = {},
  dependencies: any[] = []
) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);
  const intervalRef = useRef<NodeJS.Timeout | null>(null);
  const fetchControllerRef = useRef<AbortController | null>(null);

  const fetch = async () => {
    try {
      setError(null);

      if (fetchControllerRef.current) {
        fetchControllerRef.current.abort();
      }

      fetchControllerRef.current = new AbortController();

      const urlWithBuster = new URL(url, window.location.origin);
      urlWithBuster.searchParams.set('_t', Date.now().toString());

      const response = await fetch(urlWithBuster.toString(), {
        ...options,
        method: options.method || 'GET',
        headers: {
          'Cache-Control': 'no-store, no-cache, must-revalidate, max-age=0',
          'Pragma': 'no-cache',
          'X-Fresh-Data': 'true',
          ...options.headers,
        },
        signal: fetchControllerRef.current.signal,
        cache: 'no-store',
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }

      const result = await response.json();
      setData(result);
      setLoading(false);
    } catch (err) {
      if (err instanceof Error && err.name !== 'AbortError') {
        console.error(`Poll fetch failed for ${url}:`, err);
        setError(err);
        setLoading(false);
      }
    }
  };

  useEffect(() => {
    // Initial fetch
    fetch();

    // Set up polling
    intervalRef.current = setInterval(fetch, intervalMs);

    return () => {
      // Cleanup
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
      }
      if (fetchControllerRef.current) {
        fetchControllerRef.current.abort();
      }
    };
  }, [url, intervalMs, ...dependencies]);

  return { data, loading, error, refetch: fetch };
}
