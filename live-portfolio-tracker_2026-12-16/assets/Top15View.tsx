'use client';

import { useState, useEffect } from 'react';

export default function Top15View() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetch15 = async () => {
      try {
        const res = await fetch('http://localhost:8000/api/portfolio');
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const json = await res.json();
        setData(json);
      } catch (err) {
        console.error('Top 15 fetch error:', err);
      } finally {
        setLoading(false);
      }
    };

    fetch15();
  }, []);

  if (loading) return <div className="text-gray-600">Loading...</div>;

  const top15 = data?.holdings?.slice(0, 15) || [];

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-6">
      <h2 className="text-2xl font-bold text-gray-900 mb-6">Top 15 Conviction Holdings</h2>

      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-200">
            <th className="text-left py-3 px-4 font-semibold text-gray-900">Rank</th>
            <th className="text-left py-3 px-4 font-semibold text-gray-900">Symbol</th>
            <th className="text-left py-3 px-4 font-semibold text-gray-900">Conviction</th>
            <th className="text-left py-3 px-4 font-semibold text-gray-900">Price</th>
            <th className="text-left py-3 px-4 font-semibold text-gray-900">Market Cap</th>
          </tr>
        </thead>
        <tbody>
          {top15.map((holding: any, i: number) => (
            <tr key={holding.symbol} className="border-b border-gray-100 hover:bg-gray-50">
              <td className="py-3 px-4 text-gray-600">#{i + 1}</td>
              <td className="py-3 px-4 font-medium text-gray-900">{holding.symbol}</td>
              <td className={`py-3 px-4 font-medium ${
                (holding.conviction || 0) >= 80 ? 'text-green-600' : 'text-yellow-600'
              }`}>
                {(holding.conviction || 0).toFixed(1)}%
              </td>
              <td className="py-3 px-4 text-gray-600">₹{holding.price?.toFixed(2) || 'N/A'}</td>
              <td className="py-3 px-4 text-gray-600">{holding.marketcap_cr ? `₹${holding.marketcap_cr}Cr` : 'N/A'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
