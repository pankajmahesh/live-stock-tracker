

import React, { useState, useEffect } from 'react';

interface Props {
  symbol: string;
}

export default function PriceChart({ symbol }: Props) {
  const [priceHistory, setPriceHistory] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      setLoading(true);
      try {
        const res = await fetch(`http://localhost:8000/api/stock/${symbol}/analysis`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();

        if (data.historical_data && data.historical_data.dates && data.historical_data.prices) {
          const dates = data.historical_data.dates;
          const prices = data.historical_data.prices;
          const history = dates.map((d: string, i: number) => ({
            date: new Date(d).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
            price: prices[i]
          }));
          setPriceHistory(history);
        }
      } catch (err) {
        console.error('Failed to fetch price data:', err);
        setPriceHistory([]);
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [symbol]);

  if (loading) return <div className="text-gray-600">Loading chart...</div>;
  if (!priceHistory || priceHistory.length === 0) return <div className="text-gray-600">No price history available</div>;

  const minPrice = Math.min(...priceHistory.map((p) => p.price)) * 0.98;
  const maxPrice = Math.max(...priceHistory.map((p) => p.price)) * 1.02;
  const range = maxPrice - minPrice;

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-6">
      <h3 className="font-semibold text-gray-900 mb-6">Price Chart</h3>

      {/* Simple SVG Chart */}
      <svg viewBox="0 0 800 300" className="w-full border border-gray-100 rounded">
        {/* Grid lines */}
        {[0, 1, 2, 3, 4].map((i) => (
          <line
            key={i}
            x1="50"
            y1={50 + i * 50}
            x2="750"
            y2={50 + i * 50}
            stroke="#e5e7eb"
            strokeDasharray="3,3"
          />
        ))}

        {/* Price line */}
        <polyline
          points={priceHistory
            .map((p, i) => {
              const x = 50 + (i / (priceHistory.length - 1)) * 700;
              const y = 250 - ((p.price - minPrice) / range) * 200;
              return `${x},${y}`;
            })
            .join(' ')}
          fill="none"
          stroke="#2563eb"
          strokeWidth="2"
        />

        {/* Points */}
        {priceHistory.map((p, i) => {
          const x = 50 + (i / (priceHistory.length - 1)) * 700;
          const y = 250 - ((p.price - minPrice) / range) * 200;
          return (
            <circle key={i} cx={x} cy={y} r="4" fill="#2563eb" opacity="0.7" />
          );
        })}

        {/* X-axis labels */}
        {priceHistory.map((p, i) => (
          <text key={i} x={50 + (i / (priceHistory.length - 1)) * 700} y="280" textAnchor="middle" fontSize="12" fill="#666">
            {p.date}
          </text>
        ))}

        {/* Y-axis labels */}
        {[0, 1, 2, 3, 4].map((i) => (
          <text key={i} x="30" y={60 + i * 50} textAnchor="end" fontSize="12" fill="#666">
            {Math.round(minPrice + (4 - i) * (range / 4))}
          </text>
        ))}
      </svg>

      <div className="mt-4 text-xs text-gray-500">Last 8 months of price movement</div>
    </div>
  );
}
