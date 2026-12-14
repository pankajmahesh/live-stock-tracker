

import React, { useState, useEffect } from 'react';
import StatisticsPanel from './StatisticsPanel';
import PriceChart from './PriceChart';
import TradingIdeas from './TradingIdeas';
import ErrorDisplay from './ErrorDisplay';

interface Stock {
  error?: string;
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
  // Top 15 Conviction Portfolio (Multi-factor optimized)
  'SBIN', 'HCLTECH', 'HDFCAMC', 'ICICIBANK', 'M&M', 'WAAREEENER', 'MAZDOCK',
  'EICHERMOT', 'RELIANCE', 'PERSISTENT', 'BAJAJ-AUTO', 'BAJFINANCE', 'HAL',
  'CHOLAFIN', 'BHARTIARTL'
];

export default function PerStockDetail({ symbol, onSymbolChange }: Props) {
  const [data, setData] = useState<Stock | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const fetchData = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetch(`http://localhost:8000/api/stock/${symbol}/analysis`);
      if (!res.ok) throw new Error(`HTTP ${res.status}: Backend error`);
      const json = await res.json();
      if (json.error) throw new Error(json.error);
      setData(json);
      setError('');
    } catch (err: any) {
      console.error('Fetch failed:', err);
      setError(err.message || 'Failed to load stock data');
      setData({
        symbol,
        name: 'Sample Company',
        price: 2850.50,
        indicators: {
          rsi: 62.3,
          macd: { line: 25.4, signal: 23.1 },
          bb: { upper: 2945, middle: 2800, lower: 2655 },
          sma20: 2780,
          sma50: 2720,
          ema12: 2795
        },
        patterns: [
          { name: 'bullish_engulfing', strength: 0.87, candlesAgo: 2 },
          { name: 'golden_cross', strength: 0.92, candlesAgo: 5 }
        ],
        target: { price: 3200, confidence: 75.9, distancePct: 10.25 },
        returns: { gainPct: 12.3, annualizedRoi: 3.08, correctPredictionsPct: 55.92 },
        sentiment: { bullish: 7, bearish: 2, neutral: 1, overallSignal: 'strong_bullish' }
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, [symbol]);

  if (loading) return <div className="p-8 text-center text-gray-600">Loading stock data...</div>;
  if (error) return <ErrorDisplay error={error} details={`Failed to load ${symbol} data`} onRetry={fetchData} />;
  if (!data || data.error) return <ErrorDisplay error="No data" details={data?.error || "Stock data not available"} onRetry={fetchData} />;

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
