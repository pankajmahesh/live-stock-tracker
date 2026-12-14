import { useState, useEffect } from 'react';

interface CalendarEvent {
  symbol: string;
  event_type: 'results' | 'dividend_record';
  event_date: string;
  days_away: number;
  title: string;
  link: string | null;
  amount_text: string | null;
}

const FILTERS = ['All', 'Results', 'Dividends'] as const;
type Filter = (typeof FILTERS)[number];
const PAGE_SIZE = 10;
const REFRESH_MS = 300000;
const API = 'http://localhost:8000/api/events/upcoming?days=30';

function daysLabel(n: number): string {
  if (n <= 0) return 'today';
  if (n === 1) return 'tomorrow';
  return `in ${n} days`;
}

function dateLabel(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
}

export default function CalendarPanel() {
  const [events, setEvents] = useState<CalendarEvent[]>([]);
  const [filter, setFilter] = useState<Filter>('All');
  const [visible, setVisible] = useState(PAGE_SIZE);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const res = await fetch(API);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const json = await res.json();
        if (alive) {
          setEvents(json.events || []);
          setError('');
        }
      } catch (err: any) {
        if (alive) setError(err.message || 'calendar unavailable');
      } finally {
        if (alive) setLoading(false);
      }
    };
    load();
    const id = setInterval(load, REFRESH_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  const filtered = events.filter(e =>
    filter === 'All' ? true : filter === 'Results' ? e.event_type === 'results' : e.event_type === 'dividend_record'
  );
  const shown = filtered.slice(0, visible);
  const remaining = filtered.length - shown.length;

  const changeFilter = (f: Filter) => {
    setFilter(f);
    setVisible(PAGE_SIZE);
  };

  // Group the visible rows by date, keeping the server's date order.
  const groups: { date: string; days: number; rows: CalendarEvent[] }[] = [];
  shown.forEach(e => {
    const last = groups[groups.length - 1];
    if (last && last.date === e.event_date) last.rows.push(e);
    else groups.push({ date: e.event_date, days: e.days_away, rows: [e] });
  });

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
          Upcoming results and dividend dates
        </h2>
        <span style={{ fontSize: '12px', color: '#6b7280' }}>
          {error ? `(${error})` : `${filtered.length} in the next 30 days`}
        </span>
      </div>

      <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '16px' }}>
        {FILTERS.map(f => (
          <button
            key={f}
            onClick={() => changeFilter(f)}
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

      {loading && <p style={{ color: '#6b7280', fontSize: '13px' }}>Loading calendar...</p>}
      {!loading && !error && filtered.length === 0 && (
        <p style={{ color: '#6b7280', fontSize: '13px' }}>No upcoming dates in this category.</p>
      )}

      {groups.map((g, gi) => (
        <div key={g.date} style={{ padding: '12px 0', borderTop: gi ? '1px solid #e5e7eb' : 'none' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '8px' }}>
            <span style={{ fontSize: '14px', fontWeight: 'bold', color: '#111827' }}>{dateLabel(g.date)}</span>
            <span style={{ fontSize: '11px', color: '#6b7280', fontWeight: 600 }}>{daysLabel(g.days).toUpperCase()}</span>
          </div>
          {g.rows.map((e, i) => {
            const isResults = e.event_type === 'results';
            return (
              <div key={`${e.symbol}-${e.event_type}-${i}`} style={{
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                padding: '6px 0', gap: '12px'
              }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: '10px', minWidth: 0 }}>
                  <span style={{
                    padding: '4px 10px', borderRadius: '6px', backgroundColor: '#f9fafb',
                    border: '1px solid #e5e7eb', fontWeight: 'bold', fontSize: '13px', color: '#111827'
                  }}>
                    {e.symbol}
                  </span>
                  <span style={{ fontSize: '13px', color: '#374151' }}>
                    {e.link ? (
                      <a href={e.link} target="_blank" rel="noopener noreferrer" style={{ color: 'inherit', textDecoration: 'none' }}>
                        {isResults ? 'Board meeting for results' : 'Dividend record date'}
                      </a>
                    ) : (isResults ? 'Board meeting for results' : 'Dividend record date')}
                    {!isResults && e.amount_text ? ` (${e.amount_text})` : ''}
                  </span>
                </span>
                <span style={{ fontSize: '11px', color: '#6b7280', fontWeight: 600, whiteSpace: 'nowrap' }}>
                  {isResults ? 'RESULTS' : 'DIVIDEND'}
                </span>
              </div>
            );
          })}
        </div>
      ))}

      {remaining > 0 && (
        <div style={{ textAlign: 'center', paddingTop: '12px', borderTop: '1px solid #e5e7eb' }}>
          <button
            onClick={() => setVisible(v => v + PAGE_SIZE)}
            style={{
              padding: '10px 20px',
              borderRadius: '8px',
              border: '1px solid #d1d5db',
              backgroundColor: '#ffffff',
              color: '#111827',
              fontSize: '13px',
              fontWeight: 600,
              cursor: 'pointer'
            }}
          >
            {`Show more (${remaining} left)`}
          </button>
        </div>
      )}
    </div>
  );
}
