import { useState, useEffect } from 'react';

export default function DebateVerdictWidget({ selectedStock }: { selectedStock: string }) {
  const [debateData, setDebateData] = useState<any>(null);
  const [forecastData, setForecastData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [activeTab, setActiveTab] = useState<'verdict' | 'forecast'>('verdict');

  const fetchData = async (stock: string) => {
    setLoading(true);
    setError('');
    try {
      const [debateRes, forecastRes] = await Promise.all([
        fetch(`http://localhost:8000/api/debate/${stock}?_t=${Date.now()}`, {
          headers: { 'Cache-Control': 'no-cache', 'Pragma': 'no-cache' },
        }),
        fetch(`http://localhost:8000/api/forecast/${stock}?days=5&_t=${Date.now()}`, {
          headers: { 'Cache-Control': 'no-cache', 'Pragma': 'no-cache' },
        }),
      ]);

      if (!debateRes.ok || !forecastRes.ok) {
        throw new Error(`HTTP error`);
      }

      const [debate, forecast] = await Promise.all([
        debateRes.json(),
        forecastRes.json(),
      ]);

      setDebateData(debate);
      setForecastData(forecast);
    } catch (err: any) {
      setError(err.message || 'Failed to fetch data');
      setDebateData(null);
      setForecastData(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData(selectedStock);
  }, [selectedStock]);

  const getVerdictColor = (verdict: string) => {
    switch (verdict?.toUpperCase()) {
      case 'STRONG_BUY':
      case 'BUY':
        return 'bg-green-100 text-green-800 border-green-300';
      case 'STRONG_SELL':
      case 'SELL':
        return 'bg-red-100 text-red-800 border-red-300';
      case 'HOLD':
        return 'bg-yellow-100 text-yellow-800 border-yellow-300';
      default:
        return 'bg-gray-100 text-gray-800 border-gray-300';
    }
  };

  return (
    <div className="bg-white border rounded-lg p-6">
      {/* Tabs */}
      <div className="flex gap-4 mb-6 border-b">
        <button
          onClick={() => setActiveTab('verdict')}
          className={`py-2 px-4 font-semibold transition ${
            activeTab === 'verdict'
              ? 'text-blue-600 border-b-2 border-blue-600'
              : 'text-gray-600 hover:text-gray-900'
          }`}
        >
          🎯 Verdict
        </button>
        <button
          onClick={() => setActiveTab('forecast')}
          className={`py-2 px-4 font-semibold transition ${
            activeTab === 'forecast'
              ? 'text-blue-600 border-b-2 border-blue-600'
              : 'text-gray-600 hover:text-gray-900'
          }`}
        >
          📈 Forecast
        </button>
      </div>

      {loading && (
        <div className="text-center text-gray-500 py-8">Loading data...</div>
      )}

      {error && (
        <div className="bg-red-50 border border-red-200 rounded p-4 text-red-700 text-sm">
          {error}
        </div>
      )}

      {/* Verdict Tab */}
      {activeTab === 'verdict' && debateData && !loading && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold text-gray-900">Agent Consensus Verdict</h3>
            <span className={`px-4 py-2 rounded-full font-bold border ${getVerdictColor(debateData.verdict)}`}>
              {debateData.verdict}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div className="bg-blue-50 p-4 rounded-lg">
              <div className="text-sm text-gray-600 mb-1">Conviction Score</div>
              <div className="text-2xl font-bold text-blue-600">
                {debateData.conviction_score?.toFixed(1)}%
              </div>
            </div>
            <div className="bg-purple-50 p-4 rounded-lg">
              <div className="text-sm text-gray-600 mb-1">Consensus Confidence</div>
              <div className="text-2xl font-bold text-purple-600">
                {debateData.consensus_confidence?.toFixed(0)}%
              </div>
            </div>
          </div>

          <div className="mt-4 space-y-3">
            <div>
              <h4 className="font-semibold text-green-700 mb-2">🐂 Bull Case</h4>
              <p className="text-sm text-gray-700 bg-green-50 p-3 rounded">
                {debateData.bull_case}
              </p>
            </div>
            <div>
              <h4 className="font-semibold text-red-700 mb-2">🐻 Bear Case</h4>
              <p className="text-sm text-gray-700 bg-red-50 p-3 rounded">
                {debateData.bear_case}
              </p>
            </div>
          </div>

          {debateData.key_opportunities?.length > 0 && (
            <div>
              <h4 className="font-semibold text-green-700 mb-2">✅ Opportunities</h4>
              <ul className="space-y-1">
                {debateData.key_opportunities.map((opp: string, idx: number) => (
                  <li key={idx} className="text-sm text-gray-700 flex items-start gap-2">
                    <span className="text-green-600">•</span> {opp}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {debateData.key_risks?.length > 0 && (
            <div>
              <h4 className="font-semibold text-red-700 mb-2">⚠️ Risks</h4>
              <ul className="space-y-1">
                {debateData.key_risks.map((risk: string, idx: number) => (
                  <li key={idx} className="text-sm text-gray-700 flex items-start gap-2">
                    <span className="text-red-600">•</span> {risk}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Forecast Tab */}
      {activeTab === 'forecast' && forecastData && !loading && (
        <div className="space-y-4">
          <div className="mb-4">
            <h3 className="text-lg font-semibold text-gray-900 mb-3">5-Day Price Forecast</h3>
            <div className="grid grid-cols-3 gap-4">
              <div className="bg-blue-50 p-3 rounded-lg">
                <p className="text-xs text-gray-600 mb-1">Trend</p>
                <p className="text-lg font-bold text-blue-600 capitalize">
                  {forecastData.trend}
                </p>
              </div>
              <div className="bg-purple-50 p-3 rounded-lg">
                <p className="text-xs text-gray-600 mb-1">Volatility</p>
                <p className="text-lg font-bold text-purple-600">
                  {forecastData.volatility_forecast?.toFixed(2)}%
                </p>
              </div>
              <div className="bg-green-50 p-3 rounded-lg">
                <p className="text-xs text-gray-600 mb-1">Days Ahead</p>
                <p className="text-lg font-bold text-green-600">
                  {forecastData.forecast_days}
                </p>
              </div>
            </div>
          </div>

          {/* Confidence Interval */}
          <div className="bg-gray-50 p-4 rounded-lg">
            <p className="text-sm font-semibold text-gray-700 mb-2">Confidence Interval</p>
            <div className="flex justify-between items-center mb-2">
              <span className="text-xs text-gray-600">Lower Bound</span>
              <span className="text-xs text-gray-600">Upper Bound</span>
            </div>
            <div className="flex gap-2">
              <div className="text-center flex-1 bg-red-50 p-2 rounded border border-red-200">
                <p className="text-xs text-gray-600">₹</p>
                <p className="font-bold text-red-600">{forecastData.confidence_interval?.[0]?.toFixed(2)}</p>
              </div>
              <div className="flex-1 flex items-center justify-center text-gray-400">↔</div>
              <div className="text-center flex-1 bg-green-50 p-2 rounded border border-green-200">
                <p className="text-xs text-gray-600">₹</p>
                <p className="font-bold text-green-600">{forecastData.confidence_interval?.[1]?.toFixed(2)}</p>
              </div>
            </div>
          </div>

          {/* Predicted Prices */}
          {forecastData.predicted_prices && (
            <div className="bg-gray-50 p-4 rounded-lg">
              <p className="text-sm font-semibold text-gray-700 mb-3">Predicted Daily Prices</p>
              <div className="space-y-2">
                {forecastData.predicted_prices.map((price: number, idx: number) => (
                  <div key={idx} className="flex items-center justify-between">
                    <span className="text-sm text-gray-600">Day {idx + 1}</span>
                    <div className="flex items-center gap-2 flex-1 mx-3">
                      <div className="flex-1 bg-gray-200 h-1 rounded-full relative">
                        <div
                          className="bg-blue-500 h-1 rounded-full"
                          style={{
                            width: `${((price - (forecastData.confidence_interval?.[0] || 0)) /
                              ((forecastData.confidence_interval?.[1] || 1) - (forecastData.confidence_interval?.[0] || 0))) * 100}%`,
                          }}
                        />
                      </div>
                    </div>
                    <span className="text-sm font-bold text-blue-600 min-w-fit">₹{price.toFixed(2)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
