import { useState, useEffect } from 'react';
import ErrorDisplay from './ErrorDisplay';
import EventsPanel from './EventsPanel';
import CalendarPanel from './CalendarPanel';
import LiveSystemStatus from './LiveSystemStatus';

export default function HomePage() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const fetchPortfolio = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetch('http://localhost:8000/api/portfolio');
      if (!res.ok) throw new Error(`HTTP ${res.status}: Backend not responding`);
      const json = await res.json();
      // The dashboard shows agents and their activity only, so an empty holdings list is not an error.
      setData(json);
    } catch (err: any) {
      setError(err.message || 'Unknown error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPortfolio();
  }, []);

  if (loading) return <div className="p-8 text-center"><div className="text-gray-600">Loading portfolio...</div></div>;
  if (error) return <ErrorDisplay error={error} details="Failed to load portfolio data" onRetry={fetchPortfolio} />;
  if (!data) return <ErrorDisplay error="No data" details="Portfolio data is empty" onRetry={fetchPortfolio} />;

  return (
    <div className="p-8">
      <h1 className="text-4xl font-bold text-gray-900 mb-8">Portfolio Dashboard</h1>

      {/* Live System Status (agents idle / working) */}
      <LiveSystemStatus />

      {/* Today's news and events (Screener announcements) */}
      <EventsPanel />

      {/* Upcoming results and dividend dates */}
      <CalendarPanel />


    </div>
  );
}
