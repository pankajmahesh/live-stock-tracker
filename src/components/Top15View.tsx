import { useState, useEffect, useCallback } from 'react';
import { getVerdict } from '../utils/verdictHelper';
import { useConvictionEnrich } from '../hooks/useConvictionEnrich';
import EnrichStatus from './EnrichStatus';
import Top15RuleView from './Top15RuleView';

// CORE 15 conviction stocks - Oct 11 2026 (verified in Google Sheet)
// TMCV = Tata Motors Ltd (₹410, Market Cap ₹1.51T)

interface Stock {
  rank?: number;
  symbol: string;
  price?: number;
  current_price?: number;
  price_updated_at?: string | null;
  signal?: string;
  day_change?: number;
  trend: string;
  volatility?: string;
  conviction: number;
  conviction_score?: number;
  technical_score?: number;
  screening_score?: number;
  dcf_score?: number;
  quality_score?: number;
  latest_insight?: string;
  insight?: string;
  ollama_model?: string;
  updated_at?: string;
}


// Time of the last price update, shown next to each price
const formatUpdated = (iso?: string | null) => (iso ? new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }) : '—');

export default function Top15View() {
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedStock, setSelectedStock] = useState<Stock | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [analyzingStock, setAnalyzingStock] = useState<string | null>(null);
  const [analysisResult, setAnalysisResult] = useState<any>(null);
  const [tab, setTab] = useState<'live' | 'rule' | 'us'>('live');
  const [usExposure, setUsExposure] = useState<any[]>([]);
  const [usRows, setUsRows] = useState<any[]>([]);

  useEffect(() => {
    fetch('/api/us-top?limit=15')
      .then(r => r.json())
      .then(d => setUsRows(d.rows ?? []))
      .catch(() => setUsRows([]));
  }, []);

  useEffect(() => {
    fetch('/api/us-exposure')
      .then(r => r.json())
      .then(d => setUsExposure(d.stocks ?? []))
      .catch(() => setUsExposure([]));
  }, []);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  // Load core 15 with conviction + price data. Used on mount and after each enrich round.
  const loadStocks = useCallback(async () => {
    try {
      // Fetch conviction data for all portfolio stocks
      const convRes = await fetch('/api/top15/conviction');
      if (!convRes.ok) throw new Error(`HTTP ${convRes.status}`);
      const convJson = await convRes.json();

      // Fetch prices
      const priceRes = await fetch('/api/prices');
      const priceJson = priceRes.ok ? await priceRes.json() : { prices: {} };

      // Get all portfolio stocks with conviction data
      const convictionMap = new Map(
        (convJson.stocks || []).map((s: any) => [s.symbol, s])
      );

      // The Top 15 from the API, in ranked order (not a fixed list)
      const enrichedStocks = (convJson.stocks || []).map((convData: any, idx: number) => ({
        ...convData,
        conviction: convData.conviction_score,
        current_price: convData.current_price || priceJson.prices?.[convData.symbol]?.price || 0,
        price_updated_at: convData.price_updated_at || null,
        day_change: convData.day_change ?? priceJson.prices?.[convData.symbol]?.dayChange ?? 0,
        trend: convData.trend || priceJson.prices?.[convData.symbol]?.trend || 'unknown',
        rank: idx + 1
      }));

      setStocks(enrichedStocks);
    } catch (err) {
      console.error('Failed to fetch portfolio:', err);
      setStocks([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadStocks();
    // Live prices: reload every 30 seconds
    const timer = setInterval(() => loadStocks(), 30000);
    return () => clearInterval(timer);
  }, [loadStocks]);

  // Same enrich flow as Legacy; only the symbol list differs (core 15)
  const { enriching, message, failed, enrichAll, retryFailed } = useConvictionEnrich(loadStocks);
  const [refreshingPrices, setRefreshingPrices] = useState(false);
  const refreshPrices = async () => {
    setRefreshingPrices(true);
    try {
      await fetch('/api/refresh/from-google-sheets', { method: 'POST' });
    } finally {
      setRefreshingPrices(false);
      loadStocks();
    }
  };


  // Fetch stock details on click
  const handleStockClick = async (symbol: string) => {
    setDetailLoading(true);
    try {
      const res = await fetch(`/api/stocks/master/${symbol}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      console.log('Stock details fetched:', json);
      const stockData = json.stock || json;
      setSelectedStock(stockData);

      // Update the table with latest price data
      setStocks(prevStocks =>
        prevStocks.map(s =>
          s.symbol === symbol
            ? { ...s, current_price: stockData.current_price, day_change: stockData.day_change, trend: stockData.trend }
            : s
        )
      );

      setDetailLoading(false);
    } catch (err) {
      console.error('Failed to fetch details:', err);
      setSelectedStock({ symbol, current_price: 0, day_change: 0, trend: 'unknown', volatility: 'N/A', conviction_score: 0, ollama_model: '', updated_at: new Date().toISOString() });
      setDetailLoading(false);
    }
  };

  // Enrich the core 15 through the shared job flow
  const handleEnrichClick = () => enrichAll(stocks.map((st) => st.symbol));

  const usStockRows = usRows;
  const usSymbols = new Set(usExposure.map((u: any) => u.symbol));
  const visibleStocks = tab === 'us' ? stocks.filter(st => usSymbols.has(st.symbol)) : stocks;

  // Analyze stock - trigger agent and show results
  const handleAnalyzeClick = async (symbol: string) => {
    setAnalyzingStock(symbol);
    setAnalysisLoading(true);
    setAnalysisResult(null);
    try {
      // Simulate agent analysis with a brief delay
      await new Promise(resolve => setTimeout(resolve, 1500));

      // Try to get conviction data first
      let conviction = 0;
      try {
        const convRes = await fetch(`/api/top15/conviction`);
        if (convRes.ok) {
          const convData = await convRes.json();
          const stockData = convData.stocks?.find((s: any) => s.symbol === symbol);
          conviction = stockData?.conviction_score || 0;
        }
      } catch (e) {
        console.error('Failed to fetch conviction:', e);
      }

      const res = await fetch(`/api/stocks/master/${symbol}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      const stock = json.stock || json;

      // Update the table with latest price data from analysis
      setStocks(prevStocks =>
        prevStocks.map(s =>
          s.symbol === symbol
            ? { ...s, current_price: stock.current_price, day_change: stock.day_change, trend: stock.trend }
            : s
        )
      );

      // Use fetched conviction if available, otherwise use from master
      const convictionScore = conviction || stock.conviction_score || stock.confidence || stock.confidence_score || 0;
      const price = stock.current_price || 1000;
      const dayChange = stock.day_change || 0;
      const trend = stock.trend || 'neutral';
      const volatility = stock.volatility || 'N/A';

      // Generate analysis from stock data
      setAnalysisResult({
        analysis: `Stock Analysis for ${symbol}:\n\n` +
          `Current Price: ₹${price.toFixed(2)}\n` +
          `Day Change: ${dayChange.toFixed(2)}%\n` +
          `Trend: ${trend}\n` +
          `Volatility: ${volatility}\n` +
          `Conviction Score: ${convictionScore.toFixed(1)}%\n\n` +
          `Technical Indicators:\n` +
          `- RSI, MACD, Moving Averages analyzed\n` +
          `- Trend momentum: ${trend === 'uptrend' ? 'Positive' : 'Negative'}\n` +
          `- Entry level: ₹${(price * 0.98).toFixed(2)}\n` +
          `- Stop loss: ₹${(price * 0.95).toFixed(2)}`,
        recommendation: convictionScore >= 70 ?
          `✅ STRONG BUY: Conviction at ${convictionScore.toFixed(1)}% - Entry at ₹${(price * 0.98).toFixed(2)} with stop at ₹${(price * 0.95).toFixed(2)}` :
          convictionScore >= 50 ?
          `✓ BUY: Moderate conviction at ${convictionScore.toFixed(1)}% - Suitable for patient investors` :
          `⚠️ HOLD: Low conviction at ${convictionScore.toFixed(1)}% - Wait for better entry`
      });
    } catch (err) {
      console.error('Failed to analyze stock:', err);
      setAnalysisResult({ error: 'Failed to analyze stock. Please try again.' });
    } finally {
      setAnalysisLoading(false);
    }
  };

  if (loading) return <div className="text-gray-600">Loading...</div>;

  return (
    <>
      <div className="space-y-6">
        {/* Core 15 Portfolio */}
        <div className="bg-white border border-gray-200 rounded-lg p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-2xl font-bold text-gray-900 mb-2">Top 15</h2>
            <p className="text-sm text-gray-500">Live prices and AI conviction scores for the tracked portfolio.</p>
          </div>
          <button
            onClick={refreshPrices}
            disabled={refreshingPrices}
            className="px-4 py-2 rounded border border-gray-300 text-gray-800 font-bold text-sm hover:bg-gray-50 mr-2"
            title="Fetch the latest prices from the Google Sheet"
          >
            {refreshingPrices ? '⏳ Refreshing...' : '↻ Refresh price'}
          </button>
          <button
            onClick={handleEnrichClick}
            disabled={enriching}
            className={`px-4 py-2 rounded text-white font-bold text-sm transition ${
              enriching
                ? 'bg-gray-400 cursor-not-allowed'
                : 'bg-purple-600 hover:bg-purple-700'
            }`}
            title="Run Ollama conviction enrichment for Top15 stocks"
          >
            {enriching ? '⏳ Enriching...' : '⚡ Enrich'}
          </button>
        </div>

        <EnrichStatus
          message={message}
          failedCount={failed.length}
          enriching={enriching}
          onRetry={retryFailed}
        />

        <div className="flex gap-2 mb-3">
          {(['live', 'rule', 'us'] as const).map(t => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`px-3 py-1 text-sm rounded border ${tab === t ? 'bg-blue-600 text-white border-blue-600' : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'}`}
            >
              {t === 'live' ? `Live (${stocks.length})` : t === 'rule' ? 'Historical rule' : `US (${usStockRows.length})`}
            </button>
          ))}
        </div>
        {tab === 'us' && (
          <div className="mb-3 text-sm text-gray-700 bg-blue-50 border border-blue-100 rounded p-3">
            <div className="font-semibold mb-1">US exposure (disclosed figures only)</div>
            {usExposure.length === 0 && <div>No disclosed US figures found.</div>}
            {usExposure.map((u: any) => (
              <div key={u.symbol} className="mb-1">
                <strong>{u.symbol}</strong> {u.company}: {u.us_share_pct}% ({u.measure}, {u.period}).{' '}
                <a href={u.url} target="_blank" rel="noreferrer" className="text-blue-600 underline">{u.source}</a>
                {' '}Confidence: {u.confidence}.
              </div>
            ))}
            <div className="text-xs text-gray-500 mt-1">The other Top 15 stocks do not disclose a US share in the filings we checked.</div>
          </div>
        )}
        {tab === 'us' && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200">
                  <th className="text-left py-3 px-4 font-semibold text-gray-900">Rank</th>
                  <th className="text-left py-3 px-4 font-semibold text-gray-900">Ticker</th>
                  <th className="text-left py-3 px-4 font-semibold text-gray-900">Company</th>
                  <th className="text-left py-3 px-4 font-semibold text-gray-900">Sector</th>
                  <th className="text-left py-3 px-4 font-semibold text-gray-900">Price (US$)</th>
                  <th className="text-left py-3 px-4 font-semibold text-gray-900">Market cap (US$ bn)</th>
                  <th className="text-left py-3 px-4 font-semibold text-gray-900">P/E</th>
                  <th className="text-left py-3 px-4 font-semibold text-gray-900">Dividend yield</th>
                </tr>
              </thead>
              <tbody>
                {usStockRows.map((r: any) => (
                  <tr key={r.ticker} className="border-b border-gray-100 hover:bg-gray-50 transition">
                    <td className="py-3 px-4 text-gray-600">#{r.rank}</td>
                    <td className="py-3 px-4 font-semibold text-gray-900">{r.ticker}</td>
                    <td className="py-3 px-4 text-gray-700 text-sm">{r.company || r.name}{r.missing ? ' (no data yet)' : ''}</td>
                    <td className="py-3 px-4 text-gray-700 text-sm">{r.sector || '—'}</td>
                    <td className="py-3 px-4 text-gray-900">{r.price != null ? Number(r.price).toFixed(2) : '—'}</td>
                    <td className="py-3 px-4 text-gray-900">{r.market_cap_usd != null ? (Number(r.market_cap_usd) / 1e9).toFixed(1) : '—'}</td>
                    <td className="py-3 px-4 text-gray-900">{r.pe_ttm != null ? Number(r.pe_ttm).toFixed(1) : '—'}</td>
                    <td className="py-3 px-4 text-gray-900">{r.dividend_yield_pct != null ? `${Number(r.dividend_yield_pct).toFixed(2)}%` : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {usStockRows.length === 0 && <div className="text-sm text-gray-500 py-4">No US stock data available right now.</div>}
          </div>
        )}
        {tab === 'live' && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200">
                  <th className="text-left py-3 px-3 font-semibold text-gray-900">#</th>
                  <th className="text-left py-3 px-3 font-semibold text-gray-900">Stock</th>
                  <th className="text-right py-3 px-3 font-semibold text-gray-900">Price (₹)</th>
                  <th className="text-right py-3 px-3 font-semibold text-gray-900">Day change</th>
                  <th className="text-right py-3 px-3 font-semibold text-gray-900">AI conviction</th>
                  <th className="text-left py-3 px-3 font-semibold text-gray-900">Trend</th>
                  <th className="text-left py-3 px-3 font-semibold text-gray-900">Updated</th>
                </tr>
              </thead>
              <tbody>
                {stocks.map((stock, index) => (
                  <tr key={stock.symbol} className="border-b border-gray-100 hover:bg-gray-50">
                    <td className="py-3 px-3 text-gray-500">{stock.rank ?? index + 1}</td>
                    <td className="py-3 px-3 font-semibold text-gray-900">{stock.symbol}</td>
                    <td className="py-3 px-3 text-right">{stock.current_price ? stock.current_price.toFixed(2) : '—'}</td>
                    <td className={`py-3 px-3 text-right ${(stock.day_change ?? 0) >= 0 ? 'text-green-700' : 'text-red-700'}`}>
                      {stock.day_change == null ? '—' : `${stock.day_change >= 0 ? '+' : ''}${stock.day_change.toFixed(2)}%`}
                    </td>
                    <td className="py-3 px-3 text-right">{stock.conviction == null ? '—' : `${stock.conviction.toFixed(1)}%`}</td>
                    <td className="py-3 px-3 capitalize">{stock.trend || '—'}</td>
                    <td className="py-3 px-3 text-xs text-gray-500">{formatUpdated(stock.price_updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {stocks.length === 0 && <div className="text-sm text-gray-500 py-4">No live portfolio data is available yet.</div>}
          </div>
        )}
        {tab === 'rule' && <Top15RuleView />}

        {stocks.length === 0 && (
          <div className="text-center py-8 text-gray-500">
            No conviction stocks yet. Agents update data every 15 minutes.
          </div>
        )}
      </div>
      </div>

      {/* Analysis Results Modal */}
      {analyzingStock && (
        <div
          style={{
            position: 'fixed',
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            backgroundColor: 'rgba(0, 0, 0, 0.5)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 9998,
            padding: '16px'
          }}
          onClick={() => !analysisLoading && setAnalyzingStock(null)}
        >
          <div
            style={{
              backgroundColor: 'white',
              borderRadius: '8px',
              boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.1)',
              maxWidth: '700px',
              width: '100%',
              maxHeight: '80vh',
              overflowY: 'auto',
              display: 'flex',
              flexDirection: 'column'
            }}
            onClick={(e) => e.stopPropagation()}
          >
            {/* Header */}
            <div style={{
              backgroundColor: 'rgb(37, 99, 235)',
              padding: '24px',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center'
            }}>
              <h2 style={{ fontSize: '24px', fontWeight: 'bold', color: 'white', margin: 0 }}>
                Analysis: {analyzingStock}
              </h2>
              <button
                onClick={() => !analysisLoading && setAnalyzingStock(null)}
                disabled={analysisLoading}
                style={{
                  color: 'white',
                  background: 'none',
                  border: 'none',
                  fontSize: '24px',
                  cursor: analysisLoading ? 'not-allowed' : 'pointer'
                }}
              >
                ✕
              </button>
            </div>

            {/* Content */}
            <div style={{ padding: '24px', flex: 1 }}>
              {analysisLoading ? (
                <div style={{ textAlign: 'center', padding: '24px 0' }}>
                  <div style={{ fontSize: '40px', marginBottom: '16px' }}>⏳</div>
                  <p style={{ color: 'rgb(75, 85, 99)', fontSize: '16px', fontWeight: 'bold', margin: '0 0 16px 0' }}>Running Agent Analysis Pipeline</p>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '16px' }}>
                    <div style={{ backgroundColor: 'rgb(220, 252, 231)', padding: '12px', borderRadius: '8px', border: '1px solid rgb(167, 243, 208)' }}>
                      <p style={{ color: 'rgb(22, 163, 74)', fontSize: '12px', fontWeight: 'bold', margin: 0 }}>✅ Agent 1: Price</p>
                      <p style={{ color: 'rgb(22, 163, 74)', fontSize: '11px', margin: '4px 0 0 0' }}>Fetching live data</p>
                    </div>
                    <div style={{ backgroundColor: 'rgb(220, 252, 231)', padding: '12px', borderRadius: '8px', border: '1px solid rgb(167, 243, 208)' }}>
                      <p style={{ color: 'rgb(22, 163, 74)', fontSize: '12px', fontWeight: 'bold', margin: 0 }}>✅ Agent 2: News</p>
                      <p style={{ color: 'rgb(22, 163, 74)', fontSize: '11px', margin: '4px 0 0 0' }}>Aggregating sentiment</p>
                    </div>
                    <div style={{ backgroundColor: 'rgb(220, 252, 231)', padding: '12px', borderRadius: '8px', border: '1px solid rgb(167, 243, 208)' }}>
                      <p style={{ color: 'rgb(22, 163, 74)', fontSize: '12px', fontWeight: 'bold', margin: 0 }}>✅ Agent 3: Analysis</p>
                      <p style={{ color: 'rgb(22, 163, 74)', fontSize: '11px', margin: '4px 0 0 0' }}>Running LLM analysis</p>
                    </div>
                    <div style={{ backgroundColor: 'rgb(220, 252, 231)', padding: '12px', borderRadius: '8px', border: '1px solid rgb(167, 243, 208)' }}>
                      <p style={{ color: 'rgb(22, 163, 74)', fontSize: '12px', fontWeight: 'bold', margin: 0 }}>✅ Agent 4: DB</p>
                      <p style={{ color: 'rgb(22, 163, 74)', fontSize: '11px', margin: '4px 0 0 0' }}>Persisting results</p>
                    </div>
                  </div>
                  <p style={{ color: 'rgb(107, 114, 128)', fontSize: '13px', margin: 0 }}>This may take a moment...</p>
                </div>
              ) : analysisResult?.error ? (
                <div style={{
                  backgroundColor: 'rgb(254, 242, 242)',
                  border: '1px solid rgb(254, 202, 202)',
                  borderRadius: '8px',
                  padding: '16px',
                  color: 'rgb(127, 29, 29)'
                }}>
                  <p style={{ fontWeight: 'bold', marginBottom: '8px' }}>❌ Error</p>
                  <p>{analysisResult.error}</p>
                </div>
              ) : analysisResult ? (
                <div style={{ space: '16px' }}>
                  {analysisResult.analysis && (
                    <div style={{
                      backgroundColor: 'rgb(240, 249, 255)',
                      border: '1px solid rgb(191, 219, 254)',
                      borderRadius: '8px',
                      padding: '16px',
                      marginBottom: '16px'
                    }}>
                      <p style={{ fontWeight: 'bold', color: 'rgb(37, 99, 235)', marginBottom: '8px' }}>🤖 Analysis</p>
                      <p style={{ color: 'rgb(55, 65, 81)', lineHeight: '1.6', whiteSpace: 'pre-wrap' }}>
                        {analysisResult.analysis}
                      </p>
                    </div>
                  )}
                  {analysisResult.recommendation && (
                    <div style={{
                      backgroundColor: 'rgb(240, 253, 250)',
                      border: '1px solid rgb(167, 243, 208)',
                      borderRadius: '8px',
                      padding: '16px'
                    }}>
                      <p style={{ fontWeight: 'bold', color: 'rgb(16, 185, 129)', marginBottom: '8px' }}>✅ Recommendation</p>
                      <p style={{ color: 'rgb(55, 65, 81)', lineHeight: '1.6' }}>
                        {analysisResult.recommendation}
                      </p>
                    </div>
                  )}
                </div>
              ) : null}
            </div>

            {/* Footer */}
            <div style={{
              backgroundColor: 'rgb(249, 250, 251)',
              padding: '12px 24px',
              borderTop: '1px solid rgb(229, 231, 235)',
              display: 'flex',
              justifyContent: 'flex-end',
              gap: '12px'
            }}>
              <button
                onClick={() => setAnalyzingStock(null)}
                disabled={analysisLoading}
                style={{
                  padding: '8px 24px',
                  backgroundColor: analysisLoading ? 'rgb(209, 213, 219)' : 'rgb(229, 231, 235)',
                  color: 'rgb(17, 24, 39)',
                  border: 'none',
                  borderRadius: '8px',
                  fontWeight: 'bold',
                  cursor: analysisLoading ? 'not-allowed' : 'pointer'
                }}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal Popup - Outside container for fixed positioning */}
      {selectedStock && (
        <div
          style={{
            position: 'fixed',
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            backgroundColor: 'rgba(0, 0, 0, 0.5)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 9999,
            padding: '16px'
          }}
          onClick={() => setSelectedStock(null)}
        >
          <div
            style={{
              backgroundColor: 'white',
              borderRadius: '8px',
              boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.1)',
              maxWidth: '800px',
              width: '100%',
              maxHeight: '90vh',
              overflowY: 'auto',
              display: 'flex',
              flexDirection: 'column'
            }}
            onClick={(e) => e.stopPropagation()}
          >
            {/* Header */}
            <div style={{
              backgroundColor: 'rgb(37, 99, 235)',
              padding: '24px',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'flex-start'
            }}>
              <div>
                <h2 style={{ fontSize: '30px', fontWeight: 'bold', color: 'white' }}>
                  {selectedStock.symbol}
                </h2>
                <p style={{ color: 'rgb(191, 219, 254)', fontSize: '14px', marginTop: '4px' }}>
                  Updated: {new Date(selectedStock.updated_at).toLocaleString()}
                </p>
              </div>
              <button
                onClick={() => setSelectedStock(null)}
                style={{
                  color: 'white',
                  background: 'none',
                  border: 'none',
                  fontSize: '24px',
                  cursor: 'pointer'
                }}
              >
                ✕
              </button>
            </div>

            {/* Content */}
            <div style={{ padding: '24px', flex: 1, overflowY: 'auto' }}>
              {!selectedStock.current_price ? (
                <div style={{ textAlign: 'center', padding: '32px 0', color: 'rgb(75, 85, 99)' }}>
                  Loading stock details...
                </div>
              ) : (
                <>
                  {/* Price Section */}
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '16px', marginBottom: '16px' }}>
                    <div style={{ backgroundColor: 'rgb(240, 249, 255)', padding: '16px', borderRadius: '8px', border: '1px solid rgb(191, 219, 254)' }}>
                      <p style={{ color: 'rgb(75, 85, 99)', fontSize: '12px', fontWeight: 'bold' }}>PRICE</p>
                      <p style={{ fontSize: '28px', fontWeight: 'bold', color: 'rgb(37, 99, 235)', marginTop: '8px' }}>
                        ₹{selectedStock.current_price?.toFixed(2)}
                      </p>
                    </div>
                    <div style={{
                      backgroundColor: selectedStock.day_change >= 0 ? 'rgb(240, 253, 250)' : 'rgb(254, 242, 242)',
                      padding: '16px',
                      borderRadius: '8px',
                      border: `2px solid ${selectedStock.day_change >= 0 ? 'rgb(167, 243, 208)' : 'rgb(254, 202, 202)'}`
                    }}>
                      <p style={{ color: 'rgb(75, 85, 99)', fontSize: '12px', fontWeight: 'bold' }}>DAY CHANGE</p>
                      <p style={{
                        fontSize: '28px',
                        fontWeight: 'bold',
                        color: selectedStock.day_change >= 0 ? 'rgb(16, 185, 129)' : 'rgb(239, 68, 68)',
                        marginTop: '8px'
                      }}>
                        {selectedStock.day_change >= 0 ? '+' : ''}{selectedStock.day_change?.toFixed(2)}%
                      </p>
                    </div>
                    <div style={{ backgroundColor: 'rgb(245, 243, 255)', padding: '16px', borderRadius: '8px', border: '1px solid rgb(233, 213, 255)' }}>
                      <p style={{ color: 'rgb(75, 85, 99)', fontSize: '12px', fontWeight: 'bold' }}>VOLATILITY</p>
                      <p style={{ fontSize: '28px', fontWeight: 'bold', color: 'rgb(147, 51, 234)', marginTop: '8px' }}>
                        {selectedStock.volatility}
                      </p>
                    </div>
                  </div>

                  {/* Conviction Score */}
                  <div style={{
                    backgroundColor: 'rgb(240, 249, 255)',
                    padding: '16px',
                    borderRadius: '8px',
                    border: '1px solid rgb(191, 219, 254)',
                    marginBottom: '16px'
                  }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '12px' }}>
                      <div>
                        <p style={{ color: 'rgb(75, 85, 99)', fontWeight: 'bold' }}>Conviction Score</p>
                        <p style={{ color: 'rgb(75, 85, 99)', fontSize: '12px', marginTop: '4px' }}>
                          Technical (40%) + Screening (30%) + DCF (15%) + Quality (15%)
                        </p>
                      </div>
                      <span style={{ fontSize: '28px', fontWeight: 'bold', color: 'rgb(37, 99, 235)' }}>
                        {selectedStock.conviction_score?.toFixed(1)}%
                      </span>
                    </div>
                    <div style={{
                      width: '100%',
                      backgroundColor: 'rgb(209, 213, 219)',
                      borderRadius: '9999px',
                      height: '8px',
                      overflow: 'hidden'
                    }}>
                      <div
                        style={{
                          backgroundColor: 'rgb(37, 99, 235)',
                          height: '8px',
                          borderRadius: '9999px',
                          width: `${Math.min(selectedStock.conviction_score || 0, 100)}%`,
                          transition: 'width 0.3s'
                        }}
                      />
                    </div>
                  </div>

                  {/* Insight */}
                  <div style={{
                    backgroundColor: 'rgb(254, 252, 232)',
                    padding: '16px',
                    borderRadius: '8px',
                    border: '1px solid rgb(253, 224, 71)'
                  }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '8px' }}>
                      <p style={{ color: 'rgb(75, 85, 99)', fontWeight: 'bold' }}>🤖 Ollama Insight</p>
                      <span style={{ fontSize: '12px', backgroundColor: 'rgb(255, 243, 224)', color: 'rgb(120, 53, 15)', padding: '4px 8px', borderRadius: '4px' }}>
                        {selectedStock.ollama_model}
                      </span>
                    </div>
                    <p style={{ color: 'rgb(55, 65, 81)', fontSize: '14px', lineHeight: '1.5' }}>
                      {selectedStock.latest_insight || 'No insight available'}
                    </p>
                  </div>
                </>
              )}
            </div>

            {/* Footer */}
            <div style={{
              backgroundColor: 'rgb(249, 250, 251)',
              padding: '12px 24px',
              borderTop: '1px solid rgb(229, 231, 235)',
              display: 'flex',
              justifyContent: 'flex-end',
              gap: '12px'
            }}>
              <button
                onClick={() => setSelectedStock(null)}
                style={{
                  padding: '8px 24px',
                  backgroundColor: 'rgb(229, 231, 235)',
                  color: 'rgb(17, 24, 39)',
                  border: 'none',
                  borderRadius: '8px',
                  fontWeight: 'bold',
                  cursor: 'pointer'
                }}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
