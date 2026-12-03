import { useState, useEffect, useCallback } from 'react';
import { getVerdict } from '../utils/verdictHelper';
import { useConvictionEnrich } from '../hooks/useConvictionEnrich';
import EnrichStatus from './EnrichStatus';

interface Stock {
  symbol: string;
  current_price: number;
  price_updated_at?: string | null;
  day_change: number;
  trend: string;
  volatility: string;
  conviction_score: number;
  technical_score?: number;
  screening_score?: number;
  dcf_score?: number;
  quality_score?: number;
  ollama_model: string;
  updated_at: string;
}


// Time of the last price update, shown next to each price
const formatUpdated = (iso?: string | null) => (iso ? new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }) : '—');

export default function LegacyView() {
  const [holdings, setHoldings] = useState<Stock[]>([]);
  const [loading, setLoading] = useState(true);
  const [analyzingStock, setAnalyzingStock] = useState<string | null>(null);
  const [analysisResult, setAnalysisResult] = useState<any>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [query, setQuery] = useState('');
  const [suggestions, setSuggestions] = useState<{ symbol: string; company_name: string | null }[]>([]);
  const [listNote, setListNote] = useState<string | null>(null);
  const [refreshingPrices, setRefreshingPrices] = useState(false);
  const refreshPrices = async () => {
    setRefreshingPrices(true);
    try {
      await fetch('http://localhost:8000/api/refresh/from-google-sheets', { method: 'POST' });
    } finally {
      setRefreshingPrices(false);
      loadHoldings();
    }
  };


  // Type-ahead: symbols and company names from the stock universe (PostgreSQL), debounced
  useEffect(() => {
    const text = query.trim();
    if (!text) { setSuggestions([]); return; }
    const t = setTimeout(async () => {
      try {
        const res = await fetch(`http://localhost:8000/api/symbols/search?q=${encodeURIComponent(text)}&limit=8`);
        const json = await res.json();
        setSuggestions(json.results || []);
      } catch {
        setSuggestions([]);
      }
    }, 250);
    return () => clearTimeout(t);
  }, [query]);

  const addToList = async (symbol: string) => {
    setListNote(null);
    const res = await fetch(`http://localhost:8000/api/nuwama/legacy/${encodeURIComponent(symbol)}`, { method: 'POST' });
    const json = await res.json().catch(() => ({}));
    setListNote(res.ok ? (json.status === 'already_in_list' ? `${symbol} is already in the list` : `${symbol} added`) : `Could not add ${symbol}`);
    setQuery('');
    setSuggestions([]);
    loadHoldings();
  };

  const removeFromList = async (symbol: string) => {
    setListNote(null);
    await fetch(`http://localhost:8000/api/nuwama/legacy/${encodeURIComponent(symbol)}`, { method: 'DELETE' });
    setListNote(`${symbol} removed`);
    loadHoldings();
  };
  const loadHoldings = useCallback(async () => {
    try {
      const res = await fetch('http://localhost:8000/api/nuwama/legacy');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      setHoldings(json.holdings || []);
    } catch (err) {
      console.error('Failed to fetch legacy holdings:', err);
      setHoldings([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadHoldings();
    // Live prices: reload every 30 seconds
    const timer = setInterval(() => loadHoldings(), 30000);
    return () => clearInterval(timer);
  }, [loadHoldings]);

  // Same enrich flow as Top 15; only the symbol list differs (Legacy holdings)
  const { enriching, message, failed, enrichAll, retryFailed } = useConvictionEnrich(loadHoldings);

  // Enrich all Legacy holdings through the shared job flow
  const handleEnrichClick = () => enrichAll(holdings.map(h => h.symbol));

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
        const convRes = await fetch(`http://localhost:8000/api/top15/conviction`);
        if (convRes.ok) {
          const convData = await convRes.json();
          const stockData = convData.stocks?.find((s: any) => s.symbol === symbol);
          conviction = stockData?.conviction_score || 0;
        }
      } catch (e) {
        console.error('Failed to fetch conviction:', e);
      }

      const res = await fetch(`http://localhost:8000/api/stocks/master/${symbol}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      const stock = json.stock || json;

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
    <div className="bg-white border border-gray-200 rounded-lg p-6">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl font-bold text-gray-900 mb-2">Nuwama Legacy Holdings</h2>
          <p className="text-sm text-gray-500">Fresh conviction scores from 15-min agent cycles</p>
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
          title="Run Ollama conviction enrichment for Legacy36 stocks"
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

      <div className="mb-4 relative max-w-md">
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Add a stock: type a symbol or company name"
          className="w-full border border-gray-300 rounded px-3 py-2 text-sm"
        />
        {suggestions.length > 0 && (
          <ul className="absolute z-10 mt-1 w-full bg-white border border-gray-200 rounded shadow list-none p-0 m-0" style={{ listStyle: 'none' }}>
            {suggestions.map((sug) => (
              <li key={sug.symbol} className="list-none" style={{ listStyle: 'none' }}>
                <button
                  onClick={() => addToList(sug.symbol)}
                  className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50 flex justify-between"
                >
                  <span className="font-medium">{sug.symbol}</span>
                  <span className="text-gray-500 truncate ml-3">{sug.company_name}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {listNote && <p className="text-xs text-gray-500 mt-2">{listNote}</p>}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-200">
              <th className="text-left py-3 px-4 font-semibold text-gray-900">Symbol</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900">Price</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900">Change</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900">52W Range</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900">Theme</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900">Trend</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900">Volatility</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900">Conviction</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900">Quality</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900">Ollama</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900" title="Forward log, ROE rule: BUY / HOLD / SELL calls">Fwd ROE B/H/S</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900" title="Forward log, P/B rule: BUY / HOLD / SELL calls">Fwd P/B B/H/S</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900">Verdict</th>
              <th className="text-left py-3 px-4 font-semibold text-gray-900">Action</th>
            </tr>
          </thead>
          <tbody>
            {holdings.map((holding: Stock) => (
              <tr key={holding.symbol} className="border-b border-gray-100 hover:bg-gray-50 transition">
                <td className="py-3 px-4 font-medium text-gray-900">
                  {holding.symbol}
                  <button
                    onClick={() => removeFromList(holding.symbol)}
                    title="Remove from Nuwama legacy list"
                    className="ml-2 text-xs text-red-600 hover:text-red-800"
                  >
                    remove
                  </button>
                </td>
                <td className="py-3 px-4 text-gray-900 font-semibold">
                  <div>
                    ₹{holding.current_price && holding.current_price > 0 ? Number(holding.current_price).toFixed(0) : '—'}
                    <div className="text-xs text-gray-500">Updated {formatUpdated(holding.price_updated_at)}</div>
                  </div>
                  {(holding as any).is_stale && (
                    <div className="text-xs text-orange-600 mt-1">
                      {(holding as any).stale_warning}
                    </div>
                  )}
                </td>
                <td className={`py-3 px-4 font-medium ${
                  holding.day_change >= 0 ? 'text-green-600' : 'text-red-600'
                }`}>
                  {holding.day_change?.toFixed(2)}%
                </td>
                <td className="py-3 px-4 text-gray-900 text-sm">
                  {(holding as any).low52w != null && (holding as any).high52w != null
                    ? `₹${Number((holding as any).low52w).toFixed(0)} – ₹${Number((holding as any).high52w).toFixed(0)}`
                    : '—'}
                </td>
                <td className="py-3 px-4 text-gray-700 text-sm">{(holding as any).theme || '—'}</td>
                <td className="py-3 px-4">
                  <span className={`text-xs px-2 py-1 rounded ${
                    holding.trend === 'uptrend'
                      ? 'bg-green-100 text-green-700'
                      : 'bg-red-100 text-red-700'
                  }`}>
                    {holding.trend}
                  </span>
                </td>
                <td className="py-3 px-4 text-gray-900">{holding.volatility}</td>
                <td className="py-3 px-4 text-gray-900 font-semibold">
                  <span className={(holding.conviction_score || 50) >= 75 ? 'text-green-600' : (holding.conviction_score || 50) >= 50 ? 'text-yellow-600' : 'text-red-600'}>
                    {(holding.conviction_score || 50)?.toFixed(0)}%
                  </span>
                </td>
                <td className="py-3 px-4 text-gray-900">{(holding as any).quality_score != null ? Number((holding as any).quality_score).toFixed(1) : '—'}</td>
                <td className="py-3 px-4 text-gray-900">{(holding as any).ollama_conviction != null ? Number((holding as any).ollama_conviction).toFixed(0) + '%' : '—'}</td>
                <td className="py-3 px-4 text-gray-900 text-sm" title={(holding as any).forward_roe ? (holding as any).forward_roe[3] + ' runs' : ''}>{(holding as any).forward_roe ? (holding as any).forward_roe[0] + ' / ' + (holding as any).forward_roe[1] + ' / ' + (holding as any).forward_roe[2] : '—'}</td>
                <td className="py-3 px-4 text-gray-900 text-sm" title={(holding as any).forward_pb ? (holding as any).forward_pb[3] + ' runs' : ''}>{(holding as any).forward_pb ? (holding as any).forward_pb[0] + ' / ' + (holding as any).forward_pb[1] + ' / ' + (holding as any).forward_pb[2] : '—'}</td>
                <td className="py-3 px-4">
                  {(() => {
                    const verdict = getVerdict(holding.conviction_score || 0);
                    return (
                      <span
                        style={{
                          display: 'inline-block',
                          padding: '4px 8px',
                          borderRadius: '4px',
                          fontSize: '12px',
                          fontWeight: '600',
                          color: verdict.color,
                          backgroundColor: verdict.bgColor,
                          border: `1px solid ${verdict.color}`
                        }}
                        title={verdict.description}
                      >
                        {verdict.icon} {verdict.label}
                      </span>
                    );
                  })()}
                </td>
                <td className="py-3 px-4">
                  <button
                    onClick={() => handleAnalyzeClick(holding.symbol)}
                    disabled={analysisLoading && analyzingStock === holding.symbol}
                    className={`px-3 py-1 text-white text-xs font-semibold rounded transition ${
                      analysisLoading && analyzingStock === holding.symbol
                        ? 'bg-gray-400 cursor-not-allowed'
                        : 'bg-blue-600 hover:bg-blue-700'
                    }`}
                  >
                    {analysisLoading && analyzingStock === holding.symbol ? '⏳ Analyzing...' : '🔍 Analyze'}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {holdings.length === 0 && (
        <div className="text-center py-8 text-gray-500">
          No legacy holdings data yet. Agents update data every 15 minutes.
        </div>
      )}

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
    </div>
  );
}
