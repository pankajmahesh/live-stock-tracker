'use client';

import React, { useState, useEffect } from 'react';
import StatisticsPanel from './StatisticsPanel';
import PriceChart from './PriceChart';
import TradingIdeas from './TradingIdeas';

interface Stock {
  symbol: string;
  name: string;
  price: number;
  indicators: any;
  patterns: any[];
  target: any;
  returns: any;
  sentiment: any;
}

interface Props {
  symbol: string;
  onSymbolChange: (symbol: string) => void;
}

const SYMBOLS = [
  'SBIN', 'HCLTECH', 'HDFCAMC', 'ICICIBANK', 'M&M', 'WAAREEENER', 'MAZDOCK',
  'EICHERMOT', 'RELIANCE', 'PERSISTENT', 'BAJAJ-AUTO', 'BAJFINANCE', 'HAL',
  'CHOLAFIN', 'BHARTIARTL'
];

export default function PerStockDetail({ symbol, onSymbolChange }: Props) {
  const [data, setData] = useState<Stock | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      setLoading(true);
      try {
        const res = await fetch(`http://localhost:8000/api/stock/${symbol}/analysis`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const json = await res.json();
        setData(json);
      } catch (err) {
        console.error('Failed to fetch stock analysis:', err);
        setData(null);
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [symbol]);

  if (loading) return <div className="text-gray-600">Loading stock analysis...</div>;
  if (!data) return <div className="text-red-600">Failed to load analysis for {symbol}</div>;
  if (data.error) return <div className="text-yellow-600">{data.error}</div>;

  return (
    <div>
      {/* Stock Selector */}
      <div className="mb-8">
        <label className="block text-sm font-medium text-gray-700 mb-2">Select Stock</label>
        <select
          value={symbol}
          onChange={(e) => onSymbolChange(e.target.value)}
          className="block w-full px-4 py-2 border border-gray-300 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          {SYMBOLS.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </div>

      {/* Main Layout */}
      <div className="grid grid-cols-3 gap-8">
        {/* Left: Statistics */}
        <div>
          <StatisticsPanel data={data} />
        </div>

        {/* Center: Chart */}
        <div className="col-span-2">
          <PriceChart symbol={symbol} />
        </div>
      </div>

      {/* Bottom: Trading Ideas */}
      <div className="mt-8">
        <TradingIdeas symbol={symbol} data={data} />
      </div>
    </div>
  );
}
