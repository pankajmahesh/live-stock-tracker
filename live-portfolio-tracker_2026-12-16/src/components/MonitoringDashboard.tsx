import { useState, useEffect } from 'react';
import AIHarnessMonitoringDashboard from '../../assets/monitoring_dashboard.jsx';

interface ConvictionTrend {
  conviction_score: number;
  technical_score: number;
  screening_score: number;
  dcf_score: number;
  quality_score: number;
  timestamp: string;
  trend: string;
}

interface Alert {
  id: number;
  symbol: string;
  alert_type: string;
  conviction_score: number;
  message: string;
  timestamp: string;
}

interface EntryTarget {
  entry_price: number;
  target_price: number;
  stop_loss: number;
  conviction_score: number;
  profit_potential: number;
}

interface StockMonitoring {
  symbol: string;
  history: ConvictionTrend[];
  alerts: Alert[];
  targets: EntryTarget | null;
}

// Core 15 conviction stocks - updated Oct 10 2026
const CORE_15_STOCKS = [
  'TATAMOTORS', 'MARUTI', 'RELIANCE', 'WIPRO', 'HCLTECH',
  'HEROMOTOCO', 'AXISBANK', 'NESTLEIND', 'ICICIBANK', 'ASIANPAINT',
  'BAJFINANCE', 'BHARTIARTL', 'TCS', 'SBIN', 'INFY'
];

export default function MonitoringDashboard() {
  const [selectedSymbol, setSelectedSymbol] = useState('HCLTECH');
  const [monitoring, setMonitoring] = useState<StockMonitoring | null>(null);
  const [loading, setLoading] = useState(true);
  const [topAlerts, setTopAlerts] = useState<Alert[]>([]);
  const [availableStocks, setAvailableStocks] = useState<string[]>(CORE_15_STOCKS);
  const [activeTab, setActiveTab] = useState<'conviction' | 'validation' | 'harness'>('conviction');
  const [validationData, setValidationData] = useState<any>(null);
  const [validationLoading, setValidationLoading] = useState(false);

  useEffect(() => {
    fetchAvailableStocks();
    fetchValidationDashboard();
  }, []);

  useEffect(() => {
    fetchMonitoringData();
    fetchTopAlerts();
  }, [selectedSymbol]);

  const fetchValidationDashboard = async () => {
    setValidationLoading(true);
    try {
      const res = await fetch('http://localhost:8000/api/monitoring/dashboard');
      const data = await res.json();
      setValidationData(data);
    } catch (err) {
      console.error('Failed to fetch validation dashboard:', err);
    } finally {
      setValidationLoading(false);
    }
  };

  const fetchAvailableStocks = async () => {
    try {
      const res = await fetch('http://localhost:8000/api/stocks/master');
      const data = await res.json();
      const stocks = data.stocks?.map((s: any) => s.symbol) || [];
      setAvailableStocks(stocks.length > 0 ? stocks.sort() : CORE_15_STOCKS);
    } catch (err) {
      console.error('Failed to fetch available stocks:', err);
      setAvailableStocks(CORE_15_STOCKS);
    }
  };

  const fetchMonitoringData = async () => {
    setLoading(true);
    try {
      const [historyRes, alertsRes, targetsRes] = await Promise.all([
        fetch(`http://localhost:8000/api/conviction/history/${selectedSymbol}?days=7`),
        fetch(`http://localhost:8000/api/alerts/recent?symbol=${selectedSymbol}&limit=20`),
        fetch(`http://localhost:8000/api/entry-targets/${selectedSymbol}`)
      ]);

      const history = await historyRes.json();
      const alerts = await alertsRes.json();
      const targets = await targetsRes.json();

      setMonitoring({
        symbol: selectedSymbol,
        history: history.ok ? history.history : [],
        alerts: alerts.ok ? alerts.alerts : [],
        targets: targets.ok ? targets.target : null
      });
    } catch (err) {
      console.error('Fetch failed:', err);
      setMonitoring({ symbol: selectedSymbol, history: [], alerts: [], targets: null });
    } finally {
      setLoading(false);
    }
  };

  const fetchTopAlerts = async () => {
    try {
      const res = await fetch('http://localhost:8000/api/alerts/recent?limit=5');
      const data = await res.json();
      setTopAlerts(data.ok ? data.alerts : []);
    } catch (err) {
      console.error('Failed to fetch top alerts:', err);
    }
  };

  if (loading || !monitoring) {
    return <div className="p-8 text-center text-gray-600">Loading monitoring data...</div>;
  }

  const latestConviction = monitoring.history[monitoring.history.length - 1];
  const conviction = latestConviction?.conviction_score || 0;

  // Get conviction status
  const getConvictionStatus = (conv: number) => {
    if (conv >= 70) return { emoji: '🟢', status: 'BUY', color: 'text-green-600' };
    if (conv >= 40) return { emoji: '🟡', status: 'HOLD', color: 'text-yellow-600' };
    return { emoji: '🔴', status: 'SELL', color: 'text-red-600' };
  };

  const status = getConvictionStatus(conviction);

  // Calculate conviction change
  const convictionChange = monitoring.history.length > 1
    ? conviction - monitoring.history[0].conviction_score
    : 0;

  return (
    <div className="p-8 space-y-6">
      <h1 className="text-4xl font-bold text-gray-900">📊 System Monitoring Dashboard</h1>

      {/* Tab Selector */}
      <div className="flex gap-4 border-b border-gray-200">
        <button
          onClick={() => setActiveTab('conviction')}
          className={`py-3 px-4 font-semibold border-b-2 transition-colors ${
            activeTab === 'conviction'
              ? 'text-blue-600 border-blue-600'
              : 'text-gray-600 border-transparent hover:text-gray-900'
          }`}
        >
          📈 Conviction Tracking
        </button>
        <button
          onClick={() => setActiveTab('validation')}
          className={`py-3 px-4 font-semibold border-b-2 transition-colors ${
            activeTab === 'validation'
              ? 'text-blue-600 border-blue-600'
              : 'text-gray-600 border-transparent hover:text-gray-900'
          }`}
        >
          ✅ Validation Monitoring
        </button>
        <button
          onClick={() => setActiveTab('harness')}
          className={`py-3 px-4 font-semibold border-b-2 transition-colors ${
            activeTab === 'harness'
              ? 'text-blue-600 border-blue-600'
              : 'text-gray-600 border-transparent hover:text-gray-900'
          }`}
        >
          🤖 AI Harness Monitoring
        </button>
      </div>

      {/* Validation Monitoring Tab */}
      {activeTab === 'validation' && (
        <div className="space-y-6">
          {validationLoading ? (
            <div className="text-center text-gray-600">Loading validation data...</div>
          ) : validationData ? (
            <>
              {/* Metrics Grid - 3 Columns Compact */}
              <div className="grid grid-cols-3 gap-3">
                <div className="bg-gradient-to-br from-green-50 to-emerald-50 border-2 border-green-300 rounded-lg p-3">
                  <p className="text-xs font-semibold text-green-700 mb-1">✅ System Health</p>
                  <p className="text-xl font-bold text-green-600">{validationData.system_health?.status}</p>
                  <p className="text-xs text-gray-600 mt-1">{validationData.system_health?.stocks_tracked} stocks</p>
                </div>

                <div className="bg-gradient-to-br from-blue-50 to-cyan-50 border-2 border-blue-300 rounded-lg p-3">
                  <p className="text-xs font-semibold text-blue-700 mb-1">📈 Effectiveness</p>
                  <p className="text-xl font-bold text-blue-600">{validationData.effectiveness?.effectiveness_score?.toFixed(1)}%</p>
                  <p className="text-xs text-gray-600 mt-1">{validationData.effectiveness?.period_days}d period</p>
                </div>

                <div className="bg-gradient-to-br from-purple-50 to-pink-50 border-2 border-purple-300 rounded-lg p-3">
                  <p className="text-xs font-semibold text-purple-700 mb-1">🔗 Graph Edges</p>
                  <p className="text-xl font-bold text-purple-600">{validationData.graph?.total_edges}</p>
                  <p className="text-xs text-gray-600 mt-1">relationships</p>
                </div>

                <div className="bg-gradient-to-br from-orange-50 to-amber-50 border-2 border-orange-300 rounded-lg p-3">
                  <p className="text-xs font-semibold text-orange-700 mb-1">🔢 Vector Coverage</p>
                  <p className="text-xl font-bold text-orange-600">{validationData.vector?.coverage_pct?.toFixed(0)}%</p>
                  <p className="text-xs text-gray-600 mt-1">{validationData.vector?.embeddings_created} created</p>
                </div>

                <div className="bg-gradient-to-br from-indigo-50 to-blue-50 border-2 border-indigo-300 rounded-lg p-3">
                  <p className="text-xs font-semibold text-indigo-700 mb-1">🧠 Learning</p>
                  <p className="text-xl font-bold text-indigo-600">{validationData.learning?.stocks_improved}</p>
                  <p className="text-xs text-gray-600 mt-1">improved</p>
                </div>

                <div className="bg-gradient-to-br from-red-50 to-rose-50 border-2 border-red-300 rounded-lg p-3">
                  <p className="text-xs font-semibold text-red-700 mb-1">🚨 Kill Signals</p>
                  <p className="text-xl font-bold text-red-600">{validationData.system_health?.total_kills}</p>
                  <p className="text-xs text-gray-600 mt-1">{validationData.system_health?.kill_rate_pct?.toFixed(1)}% rate</p>
                </div>
              </div>

              {/* Recent Signals Table */}
              {validationData.recent_signals && validationData.recent_signals.length > 0 && (
                <div className="bg-white border rounded-lg p-6">
                  <h2 className="text-xl font-bold mb-4">📋 Recent Validation Signals</h2>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b">
                          <th className="text-left py-2">Stock</th>
                          <th className="text-left py-2">Risk Level</th>
                          <th className="text-left py-2">Conviction</th>
                          <th className="text-left py-2">Flags</th>
                          <th className="text-left py-2">Time</th>
                        </tr>
                      </thead>
                      <tbody>
                        {validationData.recent_signals.map((signal: any, i: number) => (
                          <tr key={i} className="border-b hover:bg-gray-50">
                            <td className="py-2 font-semibold">{signal.symbol}</td>
                            <td className="py-2">{signal.ownership_risk_level || 'N/A'}</td>
                            <td className="py-2">{(signal.final_conviction_validated * 100)?.toFixed(0)}%</td>
                            <td className="py-2 text-xs text-gray-600">{signal.validation_flags || '—'}</td>
                            <td className="py-2 text-xs text-gray-600">
                              {new Date(signal.validation_timestamp).toLocaleTimeString()}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Kill Signals */}
              {validationData.kill_signals && validationData.kill_signals.length > 0 && (
                <div className="bg-red-50 border border-red-300 rounded-lg p-6">
                  <h2 className="text-xl font-bold text-red-900 mb-4">🔴 Kill Signals</h2>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {validationData.kill_signals.map((kill: any, i: number) => (
                      <div key={i} className="bg-white border border-red-300 rounded-lg p-4">
                        <p className="font-bold text-red-600">{kill.symbol}</p>
                        <p className="text-sm text-gray-600">{kill.kill_count} kills</p>
                        <p className="text-sm text-gray-600">{kill.ownership_risk_level}</p>
                        <p className="text-sm text-gray-600">
                          {kill.ownership_pledge_ratio?.toFixed(1)}% pledge
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          ) : (
            <div className="bg-yellow-50 border border-yellow-300 rounded-lg p-4 text-yellow-800">
              No validation data available. Make sure the backend is running and validation batch has been executed.
            </div>
          )}
        </div>
      )}

      {/* AI Harness Monitoring Tab */}
      {activeTab === 'harness' && (
        <div className="space-y-6">
          <AIHarnessMonitoringDashboard />
        </div>
      )}

      {/* Conviction Tracking Tab */}
      {activeTab === 'conviction' && (
        <div className="space-y-6">
      {/* Stock Selector Dropdown */}
      <div className="bg-white border rounded-lg p-6">
        <label className="block text-sm font-semibold text-gray-600 mb-3">📈 Select Stock to Monitor</label>
        <select
          value={selectedSymbol}
          onChange={(e) => setSelectedSymbol(e.target.value)}
          className="w-full px-4 py-3 border-2 border-gray-300 rounded-lg focus:outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-200 text-gray-900 font-medium bg-white cursor-pointer"
        >
          {availableStocks.map((symbol) => (
            <option key={symbol} value={symbol}>
              {symbol}
            </option>
          ))}
        </select>
      </div>

      {/* Current Status Card */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Conviction Status */}
        <div className="bg-gradient-to-br from-blue-50 to-indigo-50 border-2 border-blue-200 rounded-lg p-6">
          <p className="text-sm text-gray-600 mb-2">Current Conviction</p>
          <div className="text-5xl font-bold text-blue-600">{conviction.toFixed(1)}%</div>
          <p className={`text-lg font-bold mt-2 ${status.color}`}>{status.emoji} {status.status}</p>
          <p className={`text-sm mt-2 ${convictionChange >= 0 ? 'text-green-600' : 'text-red-600'}`}>
            {convictionChange >= 0 ? '📈' : '📉'} {convictionChange >= 0 ? '+' : ''}{convictionChange.toFixed(1)}%
          </p>
        </div>

        {/* Entry Target */}
        {monitoring.targets && (
          <div className="bg-gradient-to-br from-green-50 to-emerald-50 border-2 border-green-200 rounded-lg p-6">
            <p className="text-sm text-gray-600 mb-2">Entry / Target / Stop</p>
            <div className="space-y-2">
              <p className="text-2xl font-bold text-green-600">₹{monitoring.targets.entry_price.toFixed(0)}</p>
              <p className="text-sm text-gray-600">Entry: ₹{monitoring.targets.entry_price.toFixed(0)}</p>
              <p className="text-sm text-green-600 font-bold">Target: ₹{monitoring.targets.target_price.toFixed(0)}</p>
              <p className="text-sm text-red-600">Stop: ₹{monitoring.targets.stop_loss.toFixed(0)}</p>
              <p className="text-xs text-gray-600 mt-2">
                Profit Potential: {monitoring.targets.profit_potential?.toFixed(1) || 0}%
              </p>
            </div>
          </div>
        )}

        {/* Research Breakdown */}
        {latestConviction && (
          <div className="bg-gradient-to-br from-purple-50 to-pink-50 border-2 border-purple-200 rounded-lg p-6">
            <p className="text-sm text-gray-600 mb-3">Research Scores</p>
            <div className="space-y-1 text-xs">
              <p>🔧 Technical: {latestConviction.technical_score.toFixed(0)}%</p>
              <p>📊 Screening: {latestConviction.screening_score.toFixed(0)}%</p>
              <p>💰 DCF: {latestConviction.dcf_score.toFixed(0)}%</p>
              <p>🏆 Quality: {latestConviction.quality_score.toFixed(0)}%</p>
            </div>
          </div>
        )}
      </div>

      {/* Conviction Trend Chart - Compact Widget */}
      <div className="bg-white border-2 border-blue-200 rounded-lg p-4">
        <h3 className="text-lg font-bold text-gray-900 mb-3">📈 7-Day Trend</h3>
        <div className="overflow-x-auto">
          <div className="flex items-end gap-1 h-48 min-w-full p-3 bg-gray-50 rounded">
            {monitoring.history.length > 0 ? (
              monitoring.history.map((point, i) => {
                const maxConviction = Math.max(...monitoring.history.map(h => h.conviction_score));
                const height = (point.conviction_score / maxConviction) * 100;
                return (
                  <div key={i} className="flex-1 flex flex-col items-center group">
                    <div
                      className="w-full bg-blue-500 rounded-t hover:bg-blue-600 transition"
                      style={{ height: `${height}%`, minHeight: '4px' }}
                      title={`${point.conviction_score.toFixed(1)}%`}
                    />
                    <p className="text-xs text-gray-500 mt-2 text-center hidden group-hover:block">
                      {new Date(point.timestamp).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}
                    </p>
                  </div>
                );
              })
            ) : (
              <p className="text-gray-400">No data available</p>
            )}
          </div>
        </div>
      </div>

      {/* Recent Alerts - Box Widget Grid */}
      <h2 className="text-2xl font-bold text-gray-900 mb-4">⚠️ Alerts Overview</h2>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Stock Alerts Widgets */}
        {monitoring.alerts.length > 0 ? (
          monitoring.alerts.slice(0, 4).map((alert) => {
            const alertEmoji =
              alert.alert_type === 'BUY' ? '🟢' : alert.alert_type === 'SELL' ? '🔴' : '📊';
            const bgColor =
              alert.alert_type === 'BUY'
                ? 'bg-green-50 border-green-300'
                : alert.alert_type === 'SELL'
                ? 'bg-red-50 border-red-300'
                : 'bg-yellow-50 border-yellow-300';
            return (
              <div key={alert.id} className={`${bgColor} border-2 rounded-lg p-4`}>
                <p className="text-sm text-gray-600 mb-2">{selectedSymbol}</p>
                <p className="text-2xl font-bold mb-2">{alertEmoji}</p>
                <p className="text-lg font-bold">{alert.conviction_score.toFixed(1)}%</p>
                <p className="text-xs text-gray-600 mt-2">{alert.alert_type}</p>
                <p className="text-xs text-gray-500 mt-1">
                  {new Date(alert.timestamp).toLocaleDateString()}
                </p>
              </div>
            );
          })
        ) : (
          <div className="col-span-full text-center text-gray-400 py-4">No alerts for this stock</div>
        )}

        {/* Top System Alerts Widgets */}
        {topAlerts.length > 0 ? (
          topAlerts.slice(0, 4).map((alert) => {
            const alertEmoji =
              alert.alert_type === 'BUY' ? '🟢' : alert.alert_type === 'SELL' ? '🔴' : '📊';
            const bgColor =
              alert.alert_type === 'BUY'
                ? 'bg-green-50 border-green-300'
                : alert.alert_type === 'SELL'
                ? 'bg-red-50 border-red-300'
                : 'bg-yellow-50 border-yellow-300';
            return (
              <div key={alert.id} className={`${bgColor} border-2 rounded-lg p-4`}>
                <p className="text-sm text-gray-600 mb-2">{alert.symbol}</p>
                <p className="text-2xl font-bold mb-2">{alertEmoji}</p>
                <p className="text-lg font-bold">{alert.conviction_score.toFixed(1)}%</p>
                <p className="text-xs text-gray-600 mt-2">{alert.alert_type}</p>
                <p className="text-xs text-gray-500 mt-1">
                  {new Date(alert.timestamp).toLocaleDateString()}
                </p>
              </div>
            );
          })
        ) : (
          <div className="col-span-full text-center text-gray-400 py-4">No recent system alerts</div>
        )}
      </div>

      {/* Legend */}
      <div className="bg-gray-50 border rounded-lg p-4">
        <p className="text-sm font-semibold text-gray-600 mb-3">📌 Signal Legend</p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
          <div>
            <span className="font-bold text-green-600">🟢 BUY</span>
            <p className="text-gray-600">Conviction ≥ 70%</p>
          </div>
          <div>
            <span className="font-bold text-yellow-600">🟡 HOLD</span>
            <p className="text-gray-600">Conviction 40-70%</p>
          </div>
          <div>
            <span className="font-bold text-red-600">🔴 SELL</span>
            <p className="text-gray-600">Conviction ≤ 40%</p>
          </div>
        </div>
      </div>
        </div>
      )}
    </div>
  );
}
