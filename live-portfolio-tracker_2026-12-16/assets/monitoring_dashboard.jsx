/**
 * AI Harness Monitoring Dashboard - Enhanced Graphical Version
 * Real-time system monitoring with charts, gauges, and visual alerts
 */

import { useState, useEffect } from 'react';

export default function AIHarnessMonitoringDashboard() {
  const [harness, setHarness] = useState({
    status: 'initializing',
    run_count: 0,
    crash_count: 0,
    last_check: null,
    last_metrics: {
      conviction: { avg_conviction: 0 },
      buy_signals: 0,
      contrarian_opportunities: 0,
      freshness: { minutes_ago: 0 }
    },
    recent_alerts: [],
    recent_anomalies: []
  });

  const [loading, setLoading] = useState(true);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [historyMetrics, setHistoryMetrics] = useState([]);

  // Fetch harness status
  const fetchHarnessStatus = async () => {
    try {
      const res = await fetch('http://localhost:8000/api/monitoring/harness-status');
      if (res.ok) {
        const data = await res.json();
        setHarness({
          status: data.status || 'initializing',
          run_count: data.run_count || 0,
          crash_count: data.crash_count || 0,
          last_check: data.last_check,
          last_metrics: data.last_metrics || {
            conviction: { avg_conviction: 0 },
            buy_signals: 0,
            contrarian_opportunities: 0,
            freshness: { minutes_ago: 0 }
          },
          recent_alerts: Array.isArray(data.recent_alerts) ? data.recent_alerts : [],
          recent_anomalies: Array.isArray(data.recent_anomalies) ? data.recent_anomalies : []
        });

        // Track history for trends
        setHistoryMetrics(prev => {
          const updated = [...prev, {
            timestamp: new Date().toLocaleTimeString(),
            conviction: data.last_metrics?.conviction?.avg_conviction || 0,
            buy_signals: data.last_metrics?.buy_signals || 0,
            contrarian: data.last_metrics?.contrarian_opportunities || 0
          }];
          return updated.slice(-20); // Keep last 20 data points
        });
      } else {
        console.error('API returned non-ok status:', res.status);
      }
    } catch (error) {
      console.error('Harness fetch error:', error);
    } finally {
      setLoading(false);
    }
  };

  // Auto-refresh with immediate initial load
  useEffect(() => {
    setLoading(true);
    fetchHarnessStatus();

    if (autoRefresh) {
      const interval = setInterval(fetchHarnessStatus, 30000); // 30 sec
      return () => clearInterval(interval);
    }
  }, [autoRefresh]);

  const getSeverityColor = (severity) => {
    switch (severity) {
      case 'info':
        return 'bg-blue-50 border-blue-300 text-blue-900';
      case 'warning':
        return 'bg-yellow-50 border-yellow-300 text-yellow-900';
      case 'critical':
        return 'bg-red-50 border-red-300 text-red-900';
      default:
        return 'bg-gray-50 border-gray-300 text-gray-900';
    }
  };

  const getSeverityIcon = (severity) => {
    switch (severity) {
      case 'info':
        return 'ℹ️';
      case 'warning':
        return '⚠️';
      case 'critical':
        return '❌';
      default:
        return '📋';
    }
  };

  const getMetricStatus = (conviction) => {
    if (conviction >= 80) return { text: 'Excellent', color: 'text-green-600', bg: 'bg-green-50' };
    if (conviction >= 70) return { text: 'Good', color: 'text-blue-600', bg: 'bg-blue-50' };
    if (conviction >= 60) return { text: 'Fair', color: 'text-yellow-600', bg: 'bg-yellow-50' };
    if (conviction >= 50) return { text: 'Poor', color: 'text-orange-600', bg: 'bg-orange-50' };
    return { text: 'Critical', color: 'text-red-600', bg: 'bg-red-50' };
  };

  const conviction = harness.last_metrics?.conviction?.avg_conviction || 0;
  const status = getMetricStatus(conviction);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="animate-spin text-4xl">⏳</div>
      </div>
    );
  }

  return (
    <div className="space-y-6 p-4">
      {/* Header */}
      <div className="flex justify-between items-center">
        <h2 className="text-3xl font-bold text-gray-900">🤖 AI Harness Monitoring</h2>
        <button
          onClick={() => setAutoRefresh(!autoRefresh)}
          className={`px-4 py-2 rounded-full text-sm font-bold transition-all ${
            autoRefresh
              ? 'bg-green-600 text-white shadow-lg'
              : 'bg-gray-400 text-white'
          }`}
        >
          {autoRefresh ? '🔴 LIVE' : '⏸️ PAUSED'}
        </button>
      </div>

      {/* Main Conviction Gauge */}
      <div className={`${status.bg} border-2 ${status.color} rounded-lg p-8 shadow-lg`}>
        <div className="text-center">
          <p className="text-sm font-semibold opacity-75 mb-2">Average System Conviction</p>
          <div className="text-6xl font-bold mb-2">{conviction.toFixed(1)}%</div>
          <p className={`text-xl font-bold ${status.color} mb-4`}>{status.text}</p>

          {/* Visual gauge bar */}
          <div className="w-full bg-gray-300 h-3 rounded-full overflow-hidden mb-4">
            <div
              className={`h-full transition-all duration-500 ${
                conviction >= 80 ? 'bg-green-500' :
                conviction >= 70 ? 'bg-blue-500' :
                conviction >= 60 ? 'bg-yellow-500' :
                'bg-red-500'
              }`}
              style={{ width: `${Math.min(conviction, 100)}%` }}
            />
          </div>

          <p className="text-xs opacity-70">Target: 80% | Warning: {'<60%'} | Critical: {'<50%'}</p>
        </div>
      </div>

      {/* Key Metrics Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* BUY Signals */}
        <div className="bg-gradient-to-br from-green-500 to-green-700 text-white rounded-lg p-6 shadow-lg">
          <div className="flex justify-between items-start mb-3">
            <span className="text-3xl">🎯</span>
            <span className="text-xs bg-white text-green-700 px-2 py-1 rounded-full font-bold">24H</span>
          </div>
          <p className="text-sm opacity-90 mb-2">BUY Signals (70%+ conviction)</p>
          <p className="text-4xl font-bold">{harness.last_metrics?.buy_signals || 0}</p>
          <p className="text-xs opacity-75 mt-2">Threshold: 3+ signals</p>
        </div>

        {/* Contrarian Opportunities */}
        <div className="bg-gradient-to-br from-cyan-500 to-cyan-700 text-white rounded-lg p-6 shadow-lg">
          <div className="flex justify-between items-start mb-3">
            <span className="text-3xl">💎</span>
            <span className="text-xs bg-white text-cyan-700 px-2 py-1 rounded-full font-bold">DIP</span>
          </div>
          <p className="text-sm opacity-90 mb-2">Contrarian Opportunities</p>
          <p className="text-4xl font-bold">{harness.last_metrics?.contrarian_opportunities || 0}</p>
          <p className="text-xs opacity-75 mt-2">Buy the downtrend</p>
        </div>

        {/* System Health */}
        <div className="bg-gradient-to-br from-purple-500 to-purple-700 text-white rounded-lg p-6 shadow-lg">
          <div className="flex justify-between items-start mb-3">
            <span className="text-3xl">⚙️</span>
            <span className="text-xs bg-white text-purple-700 px-2 py-1 rounded-full font-bold">v{harness.run_count}</span>
          </div>
          <p className="text-sm opacity-90 mb-2">Harness Health</p>
          <p className="text-4xl font-bold">{harness.run_count}</p>
          <p className="text-xs opacity-75 mt-2">Checks: {harness.run_count} | Crashes: {harness.crash_count}</p>
        </div>
      </div>

      {/* Conviction Trend Chart (Visual) */}
      {historyMetrics.length > 1 && (
        <div className="bg-white border rounded-lg p-6 shadow-md">
          <h3 className="text-xl font-bold mb-4">📈 Conviction Trend (Last 20 checks)</h3>
          <div className="flex items-end gap-1 h-40 bg-gray-50 p-4 rounded">
            {historyMetrics.map((metric, idx) => {
              const maxConviction = Math.max(...historyMetrics.map(m => m.conviction), 100);
              const height = (metric.conviction / maxConviction) * 100;
              return (
                <div
                  key={idx}
                  className="flex-1 bg-gradient-to-t from-blue-500 to-blue-300 rounded-t transition-all hover:from-blue-600 hover:to-blue-400"
                  style={{ height: `${Math.max(height, 5)}%` }}
                  title={`${metric.conviction.toFixed(1)}% @ ${metric.timestamp}`}
                />
              );
            })}
          </div>
          <p className="text-xs text-gray-600 mt-2 text-center">
            {historyMetrics.length} data points | Min: {Math.min(...historyMetrics.map(m => m.conviction)).toFixed(1)}% |
            Max: {Math.max(...historyMetrics.map(m => m.conviction)).toFixed(1)}%
          </p>
        </div>
      )}

      {/* Alert Timeline */}
      <div className="bg-white border rounded-lg p-6 shadow-md">
        <h3 className="text-xl font-bold mb-4">🚨 Alert Timeline ({harness.recent_alerts?.length || 0})</h3>
        {harness.recent_alerts && harness.recent_alerts.length > 0 ? (
          <div className="space-y-3">
            {harness.recent_alerts.map((alert, idx) => (
              <div
                key={alert.alert_id || idx}
                className={`border-l-4 p-4 rounded-r flex items-start gap-3 ${getSeverityColor(alert.severity)}`}
              >
                <span className="text-2xl mt-1">{getSeverityIcon(alert.severity)}</span>
                <div className="flex-1">
                  <div className="font-bold text-lg">{alert.title}</div>
                  <div className="text-sm mt-1 opacity-90 break-words">{alert.description}</div>
                  <div className="text-xs opacity-60 mt-2">
                    {alert.timestamp ? new Date(alert.timestamp).toLocaleTimeString() : 'Unknown time'}
                  </div>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="bg-green-50 border border-green-300 text-green-900 p-4 rounded text-center">
            ✅ No alerts - System healthy
          </div>
        )}
      </div>

      {/* Anomalies Detection */}
      {harness.recent_anomalies && harness.recent_anomalies.length > 0 && (
        <div className="bg-white border border-orange-300 rounded-lg p-6 shadow-md">
          <h3 className="text-xl font-bold mb-4">🔍 Detected Anomalies</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {harness.recent_anomalies.map((anomaly, idx) => (
              <div
                key={idx}
                className="bg-orange-50 border border-orange-200 rounded-lg p-4"
              >
                <p className="font-bold text-orange-900 capitalize">
                  {anomaly.anomaly_type?.replace(/_/g, ' ')}
                </p>
                <p className="text-sm text-orange-800 mt-1">{anomaly.description}</p>
                <p className="text-xs text-orange-600 mt-2">
                  Change: {anomaly.metric_change?.toFixed(1)}%
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* System Status Footer */}
      <div className="bg-gradient-to-r from-gray-800 to-gray-900 text-white rounded-lg p-4">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-center text-sm">
          <div>
            <p className="opacity-75">Last Check</p>
            <p className="font-bold">
              {harness.last_check ? new Date(harness.last_check).toLocaleTimeString() : '—'}
            </p>
          </div>
          <div>
            <p className="opacity-75">Run Count</p>
            <p className="font-bold">{harness.run_count}</p>
          </div>
          <div>
            <p className="opacity-75">Crash Recovery</p>
            <p className={`font-bold ${harness.crash_count === 0 ? 'text-green-400' : 'text-yellow-400'}`}>
              {harness.crash_count}x
            </p>
          </div>
          <div>
            <p className="opacity-75">Status</p>
            <p className="font-bold text-green-400">🟢 Running</p>
          </div>
        </div>
      </div>
    </div>
  );
}
