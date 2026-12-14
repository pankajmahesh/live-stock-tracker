import { useState, useEffect, useCallback } from 'react';

interface EventItem {
  symbol: string;
  time: string;
  title: string;
  detail: string | null;
  link: string | null;
  category: 'News' | 'Earnings' | 'Corp Action' | 'Dividends';
  day_change: number | null;
  ai_summary?: string | null;
  ai_direction?: string | null;
}

const FILTERS = ['All', 'News', 'Earnings', 'Corp Action', 'Dividends'] as const;
type Filter = (typeof FILTERS)[number];
const PAGE_SIZE = 10;
const REFRESH_MS = 60000;
const API = 'http://localhost:8000/api/events/recent';

function timeAgo(iso: string): string {
  const t = new Date(iso).getTime();
  if (isNaN(t)) return iso;
  const mins = Math.max(0, Math.round((Date.now() - t) / 60000));
  if (mins < 60) return `${mins} MIN AGO`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `${hrs} HOURS AGO`;
  const days = Math.round(hrs / 24);
  return `${days} DAYS AGO`;
}

export default function EventsPanel() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [filter, setFilter] = useState<Filter>('All');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);

  // Fetch one page via AJAX. offset 0 replaces the list, otherwise the page is appended.
  const fetchPage = useCallback(async (offset: number, cat: Filter) => {
    const params = new URLSearchParams({
      hours: '336',
      offset: String(offset),
      limit: String(PAGE_SIZE),
      category: cat,
    });
    const res = await fetch(`${API}?${params.toString()}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }, []);

  const loadFirst = useCallback(async (cat: Filter) => {
    try {
      const json = await fetchPage(0, cat);
      setEvents(json.events || []);
      setTotal(json.total || 0);
      setHasMore(!!json.has_more);
      setError('');
    } catch (err: any) {
      setError(err.message || 'events unavailable');
    } finally {
      setLoading(false);
    }
  }, [fetchPage]);

  const loadMore = async () => {
    setLoadingMore(true);
    try {
      const json = await fetchPage(events.length, filter);
      setEvents(prev => [...prev, ...(json.events || [])]);
      setTotal(json.total || 0);
      setHasMore(!!json.has_more);
    } catch (err: any) {
      setError(err.message || 'could not load more');
    } finally {
      setLoadingMore(false);
    }
  };

  // Reload the first page when the filter changes, and refresh every minute.
  useEffect(() => {
    setLoading(true);
    loadFirst(filter);
    const id = setInterval(() => loadFirst(filter), REFRESH_MS);
    return () => clearInterval(id);
  }, [filter, loadFirst]);

  return (
    <div style={{
      backgroundColor: '#ffffff',
      border: '2px solid #d1d5db',
      borderRadius: '8px',
      padding: '20px',
      marginBottom: '24px'
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
        <h2 style={{ margin: 0, fontSize: '20px', fontWeight: 'bold', color: '#000000' }}>
          Today's news and events
        </h2>
        <span style={{ fontSize: '12px', color: '#6b7280' }}>
          {error ? `(${error})` : `Showing ${events.length} of ${total} in the last 14 days`}
        </span>
      </div>

      {/* Filter chips */}
      <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '16px' }}>
        {FILTERS.map(f => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            style={{
              padding: '8px 14px',
              borderRadius: '999px',
              border: `1px solid ${filter === f ? '#111827' : '#d1d5db'}`,
              backgroundColor: filter === f ? '#111827' : '#ffffff',
              color: filter === f ? '#ffffff' : '#111827',
              fontSize: '13px',
              fontWeight: 600,
              cursor: 'pointer'
            }}
          >
            {f}
          </button>
        ))}
      </div>

      {loading && <p style={{ color: '#6b7280', fontSize: '13px' }}>Loading events...</p>}
      {!loading && events.length === 0 && (
        <p style={{ color: '#6b7280', fontSize: '13px' }}>No events in this category.</p>
      )}

      {/* Event cards: first 10, then appended pages */}
      {events.map((e, idx) => {
        const up = (e.day_change ?? 0) >= 0;
        return (
          <div key={`${e.symbol}-${e.time}-${idx}`} style={{ padding: '14px 0', borderTop: idx ? '1px solid #e5e7eb' : 'none' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
              <span style={{
                display: 'inline-flex', alignItems: 'center', gap: '6px',
                padding: '4px 10px', borderRadius: '6px',
                backgroundColor: up ? '#f0fdf4' : '#fef2f2',
                fontWeight: 'bold', fontSize: '13px', color: '#111827'
              }}>
                {e.symbol}
                {e.day_change !== null && (
                  <span style={{ color: up ? '#16a34a' : '#dc2626' }}>{up ? '▲' : '▼'}</span>
                )}
              </span>
              <span style={{ fontSize: '11px', color: '#6b7280', fontWeight: 600 }}>{e.category.toUpperCase()}</span>
            </div>
            <p style={{ margin: '0 0 8px 0', fontSize: '15px', color: '#111827', lineHeight: 1.4 }}>
              {e.link ? (
                <a href={e.link} target="_blank" rel="noopener noreferrer" style={{ color: 'inherit', textDecoration: 'none' }}>
                  {e.title}
                </a>
              ) : e.title}
            </p>
            {e.ai_summary && (
              <div style={{
                padding: '8px 12px', marginBottom: '8px', backgroundColor: '#eff6ff',
                border: '1px solid #bfdbfe', borderRadius: '8px', fontSize: '13px', color: '#1e3a8a'
              }}>
                <span style={{ fontSize: '10px', fontWeight: 700, letterSpacing: '0.04em' }}>AI SUMMARY (MODEL TEXT, NOT A SIGNAL) </span>
                <div style={{ marginTop: '4px' }}>{e.ai_summary}</div>
              </div>
            )}
            {e.detail && (
              <div style={{
                padding: '10px 12px', backgroundColor: '#f9fafb', border: '1px solid #e5e7eb',
                borderRadius: '8px', fontSize: '13px', color: '#374151', marginBottom: '8px'
              }}>
                {e.detail}
              </div>
            )}
            <div style={{ fontSize: '11px', color: '#6b7280', fontWeight: 600 }}>
              {timeAgo(e.time)} · SCREENER ANNOUNCEMENTS
            </div>
          </div>
        );
      })}

      {/* AJAX pagination: next 10 are fetched and appended, no page reload */}
      {hasMore && (
        <div style={{ textAlign: 'center', paddingTop: '12px', borderTop: '1px solid #e5e7eb' }}>
          <button
            onClick={loadMore}
            disabled={loadingMore}
            style={{
              padding: '10px 20px',
              borderRadius: '8px',
              border: '1px solid #d1d5db',
              backgroundColor: loadingMore ? '#f3f4f6' : '#ffffff',
              color: '#111827',
              fontSize: '13px',
              fontWeight: 600,
              cursor: loadingMore ? 'wait' : 'pointer'
            }}
          >
            {loadingMore ? 'Loading...' : `Load more (${total - events.length} left)`}
          </button>
        </div>
      )}
    </div>
  );
}
