'use client';

import { useState, useEffect } from 'react';

export default function HomePage() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchPortfolio = async () => {
      try {
        const res = await fetch('http://localhost:8000/api/portfolio');
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const json = await res.json();
        setData(json);
      } catch (err) {
        console.error('Portfolio fetch error:', err);
        setData({ holdings: [] });
      } finally {
        setLoading(false);
      }
    };

    fetchPortfolio();
  }, []);

  if (loading) return <div className="text-gray-600">Loading...</div>;

  const holdings = data?.holdings || [];
  const totalStocks = holdings.length;
  const avgConviction = holdings.length > 0
    ? holdings.reduce((sum: number, s: any) => sum + (s.conviction || 0), 0) / holdings.length
    : 0;

  const topPerformers = holdings.slice(0, 5);
  const highConviction = holdings.filter((s: any) => (s.conviction || 0) > 80).length;

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-50 to-gray-100 p-8">
      <div className="max-w-6xl mx-auto">
        {/* Header */}
        <div className="mb-12">
          <h1 className="text-4xl font-bold text-gray-900">Portfolio Dashboard</h1>
          <p className="text-gray-600 mt-2">Real-time Indian equity tracking</p>
        </div>

        {/* Progress Widgets */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-12">
          {/* Total Stocks */}
          <div className="bg-white rounded-lg shadow p-6 border-l-4 border-blue-500">
            <div className="text-sm font-medium text-gray-600 mb-2">Total Holdings</div>
            <div className="text-3xl font-bold text-gray-900">{totalStocks}</div>
            <div className="text-xs text-gray-500 mt-2">Conviction + Legacy</div>
          </div>

          {/* Average Conviction */}
          <div className={`bg-white rounded-lg shadow p-6 border-l-4 ${avgConviction >= 80 ? 'border-green-500' : 'border-yellow-500'}`}>
            <div className="text-sm font-medium text-gray-600 mb-2">Avg Conviction</div>
            <div className={`text-3xl font-bold ${avgConviction >= 80 ? 'text-green-600' : 'text-yellow-600'}`}>
              {avgConviction.toFixed(1)}%
            </div>
            <div className="text-xs text-gray-500 mt-2">Portfolio confidence</div>
          </div>

          {/* High Conviction */}
          <div className="bg-white rounded-lg shadow p-6 border-l-4 border-green-500">
            <div className="text-sm font-medium text-gray-600 mb-2">High Conviction</div>
            <div className="text-3xl font-bold text-green-600">{highConviction}</div>
            <div className="text-xs text-gray-500 mt-2">Stocks >80% conviction</div>
          </div>

          {/* Latest Update */}
          <div className="bg-white rounded-lg shadow p-6 border-l-4 border-purple-500">
            <div className="text-sm font-medium text-gray-600 mb-2">Last Updated</div>
            <div className="text-3xl font-bold text-purple-600">{data?.asOf ? new Date(data.asOf).toLocaleTimeString() : 'N/A'}</div>
            <div className="text-xs text-gray-500 mt-2">Portfolio refresh time</div>
          </div>
        </div>

        {/* Top Performers */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white rounded-lg shadow p-6">
            <h3 className="text-lg font-bold text-gray-900 mb-4">Top 5 Conviction Performers</h3>
            <div className="space-y-3">
              {topPerformers.map((stock: any, i: number) => (
                <div key={stock.symbol} className="flex items-center justify-between pb-3 border-b border-gray-100 last:border-0">
                  <div>
                    <div className="font-medium text-gray-900">#{i + 1} {stock.symbol}</div>
                    <div className="text-xs text-gray-500">{stock.name}</div>
                  </div>
                  <div className={`text-lg font-bold ${
                    stock.conviction >= 80 ? 'text-green-600' : 'text-yellow-600'
                  }`}>
                    {(stock.conviction || 0).toFixed(1)}%
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Portfolio Health */}
          <div className="bg-white rounded-lg shadow p-6">
            <h3 className="text-lg font-bold text-gray-900 mb-4">Portfolio Health</h3>
            <div className="space-y-4">
              <div>
                <div className="flex justify-between mb-2">
                  <span className="text-sm font-medium text-gray-700">High Conviction Ratio</span>
                  <span className="text-sm font-bold text-gray-900">{holdings.length > 0 ? Math.round((highConviction / holdings.length) * 100) : 0}%</span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-2">
                  <div
                    className="bg-green-500 h-2 rounded-full"
                    style={{ width: `${holdings.length > 0 ? (highConviction / holdings.length) * 100 : 0}%` }}
                  ></div>
                </div>
              </div>

              <div>
                <div className="flex justify-between mb-2">
                  <span className="text-sm font-medium text-gray-700">Average Conviction</span>
                  <span className="text-sm font-bold text-gray-900">{avgConviction.toFixed(1)}%</span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-2">
                  <div
                    className="bg-blue-500 h-2 rounded-full"
                    style={{ width: `${avgConviction}%` }}
                  ></div>
                </div>
              </div>

              <div className="mt-6 p-4 bg-blue-50 rounded-lg border border-blue-200">
                <p className="text-sm text-blue-900">
                  <span className="font-semibold">Status:</span> {holdings.length} stocks monitored.
                  {holdings.filter((s: any) => (s.conviction || 0) > 80).length} high conviction picks.
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
