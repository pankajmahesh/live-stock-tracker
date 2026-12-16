import { useState, useEffect } from 'react';

interface FreshDataOptions {
  pollInterval?: number;
}

export function useFreshData<T = any>(
  url: string,
  options?: FreshDataOptions,
  dependencies?: any[]
) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;

    const fetchData = async () => {
      setLoading(true);
      setError(null);
      console.log('[useFreshData] Fetching:', url);
      try {
        const timestampUrl = `${url}${url.includes('?') ? '&' : '?'}_t=${Date.now()}`;
        console.log('[useFreshData] URL with timestamp:', timestampUrl);
        const response = await fetch(timestampUrl, {
          headers: {
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache',
          },
        });
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        const result = await response.json();
        console.log('[useFreshData] Response:', result);
        if (mounted) {
          setData(result);
        }
      } catch (err) {
        console.error('[useFreshData] Error:', err);
        if (mounted) {
          const errorMsg = err instanceof Error ? err.message : 'Unknown error';
          setError(errorMsg);
        }
      } finally {
        if (mounted) {
          setLoading(false);
        }
      }
    };

    fetchData();

    return () => {
      mounted = false;
    };
  }, [url, ...(dependencies || [])]);

  return { data, loading, error };
}

export function usePollingFreshData<T = any>(
  url: string,
  interval: number = 5000
) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    let pollTimeout: NodeJS.Timeout;

    const poll = async () => {
      setLoading(true);
      setError(null);
      try {
        const timestampUrl = `${url}${url.includes('?') ? '&' : '?'}_t=${Date.now()}`;
        const response = await fetch(timestampUrl, {
          headers: {
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache',
          },
        });
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        const result = await response.json();
        if (mounted) {
          setData(result);
        }
      } catch (err) {
        if (mounted) {
          const errorMsg = err instanceof Error ? err.message : 'Unknown error';
          setError(errorMsg);
        }
      } finally {
        if (mounted) {
          setLoading(false);
          pollTimeout = setTimeout(poll, interval);
        }
      }
    };

    poll();

    return () => {
      mounted = false;
      clearTimeout(pollTimeout);
    };
  }, [url, interval]);

  return { data, loading, error };
}

export function refetchFreshData(url: string) {
  const timestampUrl = `${url}${url.includes('?') ? '&' : '?'}_t=${Date.now()}`;
  return fetch(timestampUrl, {
    headers: {
      'Cache-Control': 'no-cache',
      'Pragma': 'no-cache',
    },
  }).then(r => r.json());
}
