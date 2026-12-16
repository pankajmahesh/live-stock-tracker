import { useState, useEffect } from 'react';

export default function AgentStatusWidget() {
  const [status, setStatus] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  const fetchStatus = async () => {
    setLoading(true);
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
      if (response.ok) {
        const data = await response.json();
        setStatus(data);
      }
    } catch (err) {
      console.error('Failed to fetch agent status');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchStatus();
    const interval = setInterval(fetchStatus, 30000); // Refresh every 30s
    return () => clearInterval(interval);
  }, []);

  const getHealthStatus = () => {
    const now = new Date();
    const lastUpdate = status?.timestamp ? new Date(status.timestamp) : null;
    const minutesAgo = lastUpdate ? Math.floor((now.getTime() - lastUpdate.getTime()) / 60000) : null;

    if (!minutesAgo || minutesAgo < 3) return { status: '🟢 Fresh', color: 'text-green-600 bg-green-50' };
    if (minutesAgo < 10) return { status: '🟡 Recent', color: 'text-yellow-600 bg-yellow-50' };
    return { status: '🔴 Stale', color: 'text-red-600 bg-red-50' };
  };

  const health = getHealthStatus();

  return (
    <div className="bg-white border rounded-lg p-6">
      <h3 className="text-xl font-bold text-gray-900 mb-4">🤖 Agent Status Dashboard</h3>

      {loading ? (
        <div className="text-center text-gray-500 py-6">Checking agent status...</div>
      ) : (
        <div className="space-y-4">
          {/* Health Status */}
          <div className={`p-4 rounded-lg border ${health.color}`}>
            <div className="flex items-center justify-between">
              <div>
                <p className="text-xs font-semibold text-gray-600 mb-1">AGENT HEALTH</p>
                <p className="text-lg font-bold">{health.status}</p>
              </div>
              {status?.timestamp && (
                <p className="text-xs text-gray-500">
                  {new Date(status.timestamp).toLocaleTimeString()}
                </p>
              )}
            </div>
          </div>

          {/* Stats Grid */}
          <div className="grid grid-cols-3 gap-3">
            <div className="bg-blue-50 p-3 rounded-lg border border-blue-200">
              <p className="text-xs text-gray-600 font-semibold">Stocks Analyzed</p>
              <p className="text-2xl font-bold text-blue-600">
                {status?.total_stocks || 0}
              </p>
            </div>
            <div className="bg-green-50 p-3 rounded-lg border border-green-200">
              <p className="text-xs text-gray-600 font-semibold">Buy Signals</p>
              <p className="text-2xl font-bold text-green-600">
                {Object.keys(status?.debates || {}).filter(
                  (k) => status.debates?.[k]?.verdict === 'BUY'
                ).length || 0}
              </p>
            </div>
            <div className="bg-orange-50 p-3 rounded-lg border border-orange-200">
              <p className="text-xs text-gray-600 font-semibold">Anomalies Found</p>
              <p className="text-2xl font-bold text-orange-600">
                {(Object.values(status?.anomalies_by_stock || {}) as number[]).reduce(
                  (a: number, b: number) => a + b,
                  0
                ) || 0}
              </p>
            </div>
          </div>

          {/* Top Debates */}
          {status?.debates && Object.keys(status.debates).length > 0 && (
            <div className="border-t pt-4">
              <p className="text-sm font-semibold text-gray-700 mb-2">Latest Debate Verdicts</p>
              <div className="space-y-2 max-h-32 overflow-y-auto">
                {Object.entries(status.debates)
                  .slice(0, 5)
                  .map(([symbol, debate]: [string, any]) => (
                    <div
                      key={symbol}
                      className="flex items-center justify-between p-2 bg-gray-50 rounded"
                    >
                      <span className="font-medium text-sm">{symbol}</span>
                      <span
                        className={`px-2 py-1 text-xs font-bold rounded ${
                          debate.verdict === 'BUY'
                            ? 'bg-green-100 text-green-700'
                            : debate.verdict === 'SELL'
                            ? 'bg-red-100 text-red-700'
                            : 'bg-yellow-100 text-yellow-700'
                        }`}
                      >
                        {debate.verdict}
                      </span>
                      <span className="text-xs text-gray-500">
                        {debate.confidence}%
                      </span>
                    </div>
                  ))}
              </div>
            </div>
          )}

          {/* Agent Activity Info */}
          <div className="bg-gray-50 p-3 rounded-lg text-xs text-gray-600">
            <p>
              ✨ <strong>Autonomous Thinking Agent</strong> runs every 2 minutes
            </p>
            <p className="mt-1">
              🔄 Last data refresh:{' '}
              {status?.timestamp
                ? new Date(status.timestamp).toLocaleTimeString()
                : 'Unknown'}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
