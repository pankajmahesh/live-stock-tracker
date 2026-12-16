import { useState, useEffect } from 'react';

export default function PortfolioResearchWidget() {
  const [research, setResearch] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const fetchResearch = async () => {
    setLoading(true);
    setError('');
    try {
      const response = await fetch(
        `http://localhost:8000/api/agent/research-summary?_t=${Date.now()}`,
        {
          headers: {
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache',
          },
        }
      );
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      setResearch(data);
    } catch (err: any) {
      setError(err.message || 'Failed to fetch research summary');
      setResearch(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchResearch();
    const interval = setInterval(fetchResearch, 60000); // Refresh every minute
    return () => clearInterval(interval);
  }, []);

  if (loading) {
    return (
      <div className="bg-white border rounded-lg p-6 mb-8">
        <h3 className="text-xl font-bold text-gray-900 mb-4">🎯 Portfolio Research Summary</h3>
        <div className="text-center text-gray-500 py-8">Loading research data...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-white border rounded-lg p-6 mb-8">
        <h3 className="text-xl font-bold text-gray-900 mb-4">🎯 Portfolio Research Summary</h3>
        <div className="bg-red-50 border border-red-200 rounded p-4 text-red-700 text-sm">
          {error}
        </div>
      </div>
    );
  }

  if (!research) {
    return (
      <div className="bg-white border rounded-lg p-6 mb-8">
        <h3 className="text-xl font-bold text-gray-900 mb-4">🎯 Portfolio Research Summary</h3>
        <div className="text-center text-gray-500 py-8">No research data available</div>
      </div>
    );
  }

  const debates = research.debates || {};
  const buySignals = Object.entries(debates)
    .filter(([, verdict]: [string, any]) => verdict.verdict === 'BUY')
    .sort(([, a]: [string, any], [, b]: [string, any]) => (b.conviction || 0) - (a.conviction || 0));

  const topSignals = buySignals.slice(0, 10);

  return (
    <div className="bg-white border rounded-lg p-6 mb-8">
      <div className="flex justify-between items-center mb-4">
        <h3 className="text-xl font-bold text-gray-900">🎯 Portfolio Research Summary</h3>
        <span className="text-sm font-semibold text-green-600 bg-green-50 px-3 py-1 rounded-full">
          {buySignals.length} BUY Signals
        </span>
      </div>

      {topSignals.length === 0 ? (
        <div className="text-center text-gray-500 py-8">No BUY signals detected currently</div>
      ) : (
        <div className="space-y-2">
          <p className="text-sm text-gray-600 mb-4">
            Top 10 stocks with strongest BUY consensus:
          </p>
          <div className="space-y-3">
            {topSignals.map(([symbol, debate]: [string, any], idx: number) => (
              <div
                key={symbol}
                className="border border-green-200 rounded-lg p-4 bg-green-50 hover:shadow-md transition"
              >
                <div className="flex items-start justify-between mb-2">
                  <div className="flex items-center gap-3">
                    <span className="text-lg font-bold text-green-600">#{idx + 1}</span>
                    <div>
                      <p className="font-bold text-gray-900">{symbol}</p>
                      <p className="text-xs text-gray-600">
                        Conviction: {debate.conviction?.toFixed(1) || 'N/A'}%
                      </p>
                    </div>
                  </div>
                  <div className="text-right">
                    <span className="px-3 py-1 bg-green-600 text-white text-sm font-bold rounded">
                      BUY
                    </span>
                    <p className="text-xs text-gray-600 mt-1">
                      Confidence: {debate.confidence || 'N/A'}%
                    </p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Portfolio Stats */}
      <div className="border-t mt-6 pt-4 grid grid-cols-3 gap-4">
        <div className="text-center">
          <p className="text-2xl font-bold text-green-600">{buySignals.length}</p>
          <p className="text-xs text-gray-600">BUY Signals</p>
        </div>
        <div className="text-center">
          <p className="text-2xl font-bold text-gray-600">{research.total_stocks || 0}</p>
          <p className="text-xs text-gray-600">Total Stocks</p>
        </div>
        <div className="text-center">
          <p className="text-2xl font-bold text-blue-600">
            {research.total_stocks ? ((buySignals.length / research.total_stocks) * 100).toFixed(0) : 0}%
          </p>
          <p className="text-xs text-gray-600">BUY Rate</p>
        </div>
      </div>
    </div>
  );
}
