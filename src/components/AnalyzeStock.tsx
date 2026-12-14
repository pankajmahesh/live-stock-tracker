import React, { useState, useEffect } from 'react';

interface Stock {
  symbol: string;
  name: string;
  yahoo: string;
}

interface WorkflowStatus {
  symbol: string;
  workflow_status: string;
  agents: {
    agent1_price: { status: string; result?: any };
    agent2_news: { status: string; result?: any };
    agent3_analysis: { status: string; result?: any };
    agent4_db?: { status: string; result?: any };
    agent5_screening?: { status: string; result?: any };
  };
  results?: any;
  timestamp?: string;
}

// All 15 Conviction Slots + 20 Nuwama Legacy Holdings
const PORTFOLIO_STOCKS = [
  // ---- Top 15 Conviction Slots ----
  { symbol: 'NAUKRI', name: 'Info Edge India', yahoo: 'NAUKRI.NS', slot: 1 },
  { symbol: 'BAJFINANCE', name: 'Bajaj Finance', yahoo: 'BAJFINANCE.NS', slot: 2 },
  { symbol: 'ICICIBANK', name: 'ICICI Bank', yahoo: 'ICICIBANK.NS', slot: 3 },
  { symbol: 'HAL', name: 'Hindustan Aeronautics', yahoo: 'HAL.NS', slot: 4 },
  { symbol: 'BEL', name: 'Bharat Electronics', yahoo: 'BEL.NS', slot: 5 },
  { symbol: 'CHOLAFIN', name: 'Cholamandalam Investment', yahoo: 'CHOLAFIN.NS', slot: 6 },
  { symbol: 'WAAREEENER', name: 'Waaree Energies', yahoo: 'WAAREEENER.NS', slot: 7 },
  { symbol: 'IEX', name: 'Indian Energy Exchange', yahoo: 'IEX.NS', slot: 8 },
  { symbol: 'POLICYBZR', name: 'PB Fintech', yahoo: 'POLICYBZR.NS', slot: 9 },
  { symbol: 'IONEXCHANG', name: 'Ion Exchange India', yahoo: 'IONEXCHANG.NS', slot: 10 },
  { symbol: 'LT', name: 'Larsen & Toubro', yahoo: 'LT.NS', slot: 11 },
  { symbol: 'LALPATHLAB', name: 'Dr Lal PathLabs', yahoo: 'LALPATHLAB.NS', slot: 12 },
  { symbol: 'DATAPATTNS', name: 'Data Patterns India', yahoo: 'DATAPATTNS.NS', slot: 13 },
  { symbol: 'NETWEB', name: 'Netweb Technologies', yahoo: 'NETWEB.NS', slot: 14 },
  { symbol: 'MCX', name: 'Multi Commodity Exchange', yahoo: 'MCX.NS', slot: 15 },

  // ---- Nuwama Legacy Holdings ----
  { symbol: 'BSE', name: 'BSE Limited', yahoo: 'BSE.NS', slot: null },
  { symbol: 'EICHERMOT', name: 'Eicher Motors', yahoo: 'EICHERMOT.NS', slot: null },
  { symbol: 'SBIN', name: 'State Bank of India', yahoo: 'SBIN.NS', slot: null },
  { symbol: 'KEI', name: 'KEI Industries', yahoo: 'KEI.NS', slot: null },
  { symbol: 'MAZDOCK', name: 'Mazagon Dock Shipbuilders', yahoo: 'MAZDOCK.NS', slot: null },
  { symbol: 'TITAN', name: 'Titan Company', yahoo: 'TITAN.NS', slot: null },
  { symbol: 'M&M', name: 'Mahindra & Mahindra', yahoo: 'M&M.NS', slot: null },
  { symbol: 'PERSISTENT', name: 'Persistent Systems', yahoo: 'PERSISTENT.NS', slot: null },
  { symbol: 'RELIANCE', name: 'Reliance Industries', yahoo: 'RELIANCE.NS', slot: null },
  { symbol: 'CDSL', name: 'Central Depository Services', yahoo: 'CDSL.NS', slot: null },
  { symbol: 'ABB', name: 'ABB India', yahoo: 'ABB.NS', slot: null },
  { symbol: 'CUMMINSIND', name: 'Cummins India', yahoo: 'CUMMINSIND.NS', slot: null },
  { symbol: 'APOLLOHOSP', name: 'Apollo Hospitals', yahoo: 'APOLLOHOSP.NS', slot: null },
  { symbol: 'HCLTECH', name: 'HCL Technologies', yahoo: 'HCLTECH.NS', slot: null },
  { symbol: 'HDFCAMC', name: 'HDFC Asset Management', yahoo: 'HDFCAMC.NS', slot: null },
  { symbol: 'BRITANNIA', name: 'Britannia Industries', yahoo: 'BRITANNIA.NS', slot: null },
  { symbol: 'BAJAJ-AUTO', name: 'Bajaj Auto', yahoo: 'BAJAJ-AUTO.NS', slot: null },
];

interface ProgressReport {
  summary: {
    total_research_executions: number;
    total_stocks: number;
    total_alerts: number;
  };
  research_models: Array<{
    model: string;
    executions: number;
    avg_score: number;
    min_score: number;
    max_score: number;
  }>;
  alerts: {
    by_type: Array<{ alert_type: string; count: number }>;
    distribution: Array<{ signal: string; count: number; avg_conviction: number }>;
  };
  top_stocks: Array<{
    symbol: string;
    avg_conviction: number;
    cycles: number;
    peak: number;
    low: number;
  }>;
}

export default function AnalyzeStock() {
  const [analyzing, setAnalyzing] = useState<string | null>(null);
  const [results, setResults] = useState<WorkflowStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [progress, setProgress] = useState<{ [key: string]: string }>({});
  const [report, setReport] = useState<ProgressReport | null>(null);
  const [loadingReport, setLoadingReport] = useState(false);

  // Fetch agent progress report on mount
  useEffect(() => {
    const fetchReport = async () => {
      setLoadingReport(true);
      try {
        const res = await fetch('http://localhost:8000/api/agents/progress-report');
        const data = await res.json();
        if (data.status === 'ok') {
          setReport(data.report);
        }
      } catch (err) {
        console.error('Failed to fetch report:', err);
      } finally {
        setLoadingReport(false);
      }
    };
    fetchReport();
    // Refresh every 5 minutes
    const interval = setInterval(fetchReport, 300000);
    return () => clearInterval(interval);
  }, []);

  const handleAnalyze = async (stock: Stock) => {
    setAnalyzing(stock.symbol);
    setResults(null);
    setError(null);
    setProgress({});

    try {
      setProgress(prev => ({ ...prev, [stock.symbol]: '⏳ Agent 1 (Price Fetcher)...' }));

      const res = await fetch(`http://localhost:8000/api/agents/run/${stock.symbol}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();

      // Parse agent results and extract LLM models
      const agent1 = data.agents?.agent1_price?.status;
      const agent2 = data.agents?.agent2_news?.status;
      const agent2Model = data.agents?.agent2_news?.result?.ranked_by || 'Unknown';
      const agent3 = data.agents?.agent3_analysis?.status;
      const agent3Model = data.agents?.agent3_analysis?.result?.analysis?.ollama_model || 'Unknown';
      const agent4 = data.agents?.agent4_db?.status;
      const agent5 = data.agents?.agent5_screening?.status;

      setProgress(prev => ({
        ...prev,
        [stock.symbol]: `✅ Agent 1 (Price): ${agent1}\n⏳ Agent 2 (News): ${agent2}\n   🤖 Model: ${agent2Model}`
      }));

      setTimeout(() => {
        setProgress(prev => ({
          ...prev,
          [stock.symbol]: `✅ Agent 1 (Price): ${agent1}\n✅ Agent 2 (News): ${agent2}\n   🤖 Model: ${agent2Model}\n⏳ Agent 3 (Analysis): ${agent3}\n   🤖 Model: ${agent3Model}`
        }));
      }, 500);

      setTimeout(() => {
        setProgress(prev => ({
          ...prev,
          [stock.symbol]: `✅ Agent 1 (Price): ${agent1}\n✅ Agent 2 (News): ${agent2}\n✅ Agent 3 (Analysis): ${agent3}\n⏳ Agent 4 (DB Persist)...`
        }));
      }, 1000);

      setTimeout(() => {
        setProgress(prev => ({
          ...prev,
          [stock.symbol]: `✅ Agent 1 (Price): ${agent1}\n✅ Agent 2 (News): ${agent2}\n✅ Agent 3 (Analysis): ${agent3}\n✅ Agent 4 (DB): ${agent4}\n⏳ Agent 5 (Screening)...`
        }));
      }, 1500);

      setTimeout(() => {
        setResults(data);
        setProgress(prev => ({
          ...prev,
          [stock.symbol]: `✅ Complete\n   Agent5: ${agent5 || 'skipped'}`
        }));
        setAnalyzing(null);
      }, 2000);

    } catch (err) {
      setError(`Failed to analyze ${stock.symbol}: ${err}`);
      setProgress(prev => ({ ...prev, [stock.symbol]: '❌ Error' }));
      setAnalyzing(null);
    }
  };

  return (
    <div className="space-y-6">
      <style>{`
        @keyframes pulse {
          0%, 100% { opacity: 1; }
          50% { opacity: 0.7; }
        }
        @keyframes spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
      `}</style>

      {/* Live Working Status - Shows when analyzing */}
      {analyzing && (
        <div style={{
          backgroundColor: 'rgb(240, 253, 250)',
          border: '2px solid rgb(16, 185, 129)',
          borderRadius: '8px',
          padding: '16px',
          display: 'flex',
          alignItems: 'center',
          gap: '12px'
        }}>
          <div style={{
            display: 'inline-block',
            width: '20px',
            height: '20px',
            border: '3px solid rgb(16, 185, 129)',
            borderTopColor: 'transparent',
            borderRadius: '50%',
            animation: 'spin 1s linear infinite'
          }} />
          <div>
            <p style={{ fontWeight: 'bold', color: 'rgb(16, 185, 129)', margin: 0 }}>
              🤖 Agents Working on {analyzing}
            </p>
            <p style={{ fontSize: '12px', color: 'rgb(75, 85, 99)', margin: '4px 0 0 0' }}>
              Agent 1 (Price) → Agent 2 (News) → Agent 3 (Analysis) → Agent 4 (DB) → Agent 5 (Research)
            </p>
          </div>
        </div>
      )}

      {/* Agent Progress Report */}
      {report && (
        <div style={{ backgroundColor: 'rgb(240, 253, 250)', border: '2px solid rgb(16, 185, 129)', borderRadius: '8px', padding: '24px' }}>
          <h2 style={{ fontSize: '24px', fontWeight: 'bold', color: 'rgb(17, 24, 39)', marginBottom: '16px' }}>
            📊 Agent Progress Report
          </h2>

          {/* Summary Cards */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '16px', marginBottom: '24px' }}>
            <div style={{ backgroundColor: 'white', padding: '16px', borderRadius: '8px', border: '1px solid rgb(229, 231, 235)' }}>
              <p style={{ color: 'rgb(75, 85, 99)', fontSize: '12px', fontWeight: 'bold', margin: 0 }}>TOTAL EXECUTIONS</p>
              <p style={{ fontSize: '28px', fontWeight: 'bold', color: 'rgb(16, 185, 129)', margin: '8px 0 0 0' }}>
                {report.summary.total_research_executions}
              </p>
              <p style={{ fontSize: '12px', color: 'rgb(107, 114, 128)', margin: '4px 0 0 0' }}>research cycles</p>
            </div>

            <div style={{ backgroundColor: 'white', padding: '16px', borderRadius: '8px', border: '1px solid rgb(229, 231, 235)' }}>
              <p style={{ color: 'rgb(75, 85, 99)', fontSize: '12px', fontWeight: 'bold', margin: 0 }}>TOTAL ALERTS</p>
              <p style={{ fontSize: '28px', fontWeight: 'bold', color: 'rgb(37, 99, 235)', margin: '8px 0 0 0' }}>
                {report.summary.total_alerts}
              </p>
              <p style={{ fontSize: '12px', color: 'rgb(107, 114, 128)', margin: '4px 0 0 0' }}>BUY/SELL signals</p>
            </div>

            <div style={{ backgroundColor: 'white', padding: '16px', borderRadius: '8px', border: '1px solid rgb(229, 231, 235)' }}>
              <p style={{ color: 'rgb(75, 85, 99)', fontSize: '12px', fontWeight: 'bold', margin: 0 }}>STOCKS ACTIVE</p>
              <p style={{ fontSize: '28px', fontWeight: 'bold', color: 'rgb(168, 85, 247)', margin: '8px 0 0 0' }}>
                {report.summary.total_stocks}
              </p>
              <p style={{ fontSize: '12px', color: 'rgb(107, 114, 128)', margin: '4px 0 0 0' }}>in portfolio</p>
            </div>
          </div>

          {/* Research Models Performance */}
          <div style={{ marginBottom: '24px' }}>
            <h3 style={{ fontSize: '16px', fontWeight: 'bold', marginBottom: '12px', color: 'rgb(17, 24, 39)' }}>
              🤖 Agent 5 Research Models
            </h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: '12px' }}>
              {report.research_models.map((model) => (
                <div key={model.model} style={{ backgroundColor: 'white', padding: '12px', borderRadius: '6px', border: '1px solid rgb(229, 231, 235)' }}>
                  <p style={{ fontWeight: 'bold', fontSize: '14px', margin: 0 }}>{model.model}</p>
                  <div style={{ fontSize: '12px', lineHeight: '1.6', color: 'rgb(75, 85, 99)' }}>
                    <p style={{ margin: '4px 0' }}>Avg: <strong style={{ color: 'rgb(37, 99, 235)' }}>{model.avg_score}%</strong></p>
                    <p style={{ margin: '4px 0' }}>Range: {model.min_score}% - {model.max_score}%</p>
                    <p style={{ margin: '4px 0' }}>Runs: {model.executions}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Top Stocks */}
          <div style={{ marginBottom: '24px' }}>
            <h3 style={{ fontSize: '16px', fontWeight: 'bold', marginBottom: '12px', color: 'rgb(17, 24, 39)' }}>
              🏆 Top 10 Stocks by Conviction
            </h3>
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', fontSize: '13px', borderCollapse: 'collapse' }}>
                <thead>
                  <tr style={{ backgroundColor: 'rgb(240, 253, 250)', borderBottom: '1px solid rgb(209, 250, 229)' }}>
                    <th style={{ padding: '8px', textAlign: 'left', fontWeight: 'bold' }}>Stock</th>
                    <th style={{ padding: '8px', textAlign: 'left', fontWeight: 'bold' }}>Avg</th>
                    <th style={{ padding: '8px', textAlign: 'left', fontWeight: 'bold' }}>Peak</th>
                    <th style={{ padding: '8px', textAlign: 'left', fontWeight: 'bold' }}>Low</th>
                    <th style={{ padding: '8px', textAlign: 'left', fontWeight: 'bold' }}>Cycles</th>
                  </tr>
                </thead>
                <tbody>
                  {report.top_stocks && Array.isArray(report.top_stocks) ? report.top_stocks.map((stock) => (
                    <tr key={stock.symbol} style={{ borderBottom: '1px solid rgb(229, 231, 235)' }}>
                      <td style={{ padding: '8px', fontWeight: 'bold' }}>{stock.symbol}</td>
                      <td style={{ padding: '8px', color: 'rgb(16, 185, 129)', fontWeight: 'bold' }}>{stock.avg_conviction}%</td>
                      <td style={{ padding: '8px' }}>{stock.peak}%</td>
                      <td style={{ padding: '8px' }}>{stock.low}%</td>
                      <td style={{ padding: '8px' }}>{stock.cycles}</td>
                    </tr>
                  )) : (
                    <tr><td colSpan={5} style={{ padding: '8px', textAlign: 'center', color: 'rgb(107, 114, 128)' }}>No data available</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Alert Distribution */}
          <div style={{ backgroundColor: 'white', padding: '12px', borderRadius: '6px' }}>
            <h3 style={{ fontSize: '14px', fontWeight: 'bold', marginBottom: '8px', margin: 0 }}>
              ⚠️ Signal Distribution
            </h3>
            {report.alerts && Array.isArray(report.alerts.distribution) ? report.alerts.distribution.map((dist) => (
              <div key={dist.signal} style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid rgb(229, 231, 235)', fontSize: '12px' }}>
                <span>{dist.signal}</span>
                <span style={{ fontWeight: 'bold', color: 'rgb(37, 99, 235)' }}>{dist.count} signals</span>
              </div>
            )) : <div style={{ padding: '6px 0', color: 'rgb(107, 114, 128)' }}>No alerts</div>}
          </div>
        </div>
      )}

      {/* Stock List */}
      <div className="bg-white border border-gray-200 rounded-lg p-6">
        <h2 className="text-2xl font-bold text-gray-900 mb-6">Analyze Stocks (35 Total)</h2>
        <p className="text-sm text-gray-500 mb-6">Click "Analyze" to run multi-agent workflow for any stock</p>

        {/* Conviction Slots Section */}
        <div className="mb-8">
          <h3 className="text-lg font-bold text-blue-600 mb-4 pb-2 border-b-2 border-blue-200">
            🎯 Top 15 Conviction Slots
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {PORTFOLIO_STOCKS.filter(s => s.slot).map((stock) => (
            <div key={stock.symbol} className="border border-gray-200 rounded p-4 hover:border-blue-300">
              <div className="flex justify-between items-start mb-3">
                <div>
                  <h3 className="font-bold text-gray-900">{stock.symbol}</h3>
                  <p className="text-sm text-gray-500">{stock.name}</p>
                </div>
                <button
                  onClick={() => handleAnalyze(stock)}
                  disabled={analyzing === stock.symbol || (results?.symbol === stock.symbol)}
                  className="px-4 py-2 bg-blue-500 hover:bg-blue-600 disabled:bg-gray-400 text-white rounded font-medium transition"
                >
                  {analyzing === stock.symbol ? 'Running...' : results?.symbol === stock.symbol ? 'View Result' : 'Analyze'}
                </button>
              </div>

              {/* Progress - Live Status */}
              {progress[stock.symbol] && (
                <div style={{
                  backgroundColor: 'rgb(240, 249, 255)',
                  border: '1px solid rgb(191, 219, 254)',
                  borderRadius: '6px',
                  padding: '12px',
                  fontSize: '13px',
                  color: 'rgb(55, 65, 81)',
                  whiteSpace: 'pre-line',
                  fontFamily: 'monospace',
                  animation: 'pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite'
                }}>
                  {progress[stock.symbol]}
                </div>
              )}
            </div>
          ))}
          </div>
        </div>

        {/* Legacy Holdings Section */}
        <div>
          <h3 className="text-lg font-bold text-purple-600 mb-4 pb-2 border-b-2 border-purple-200">
            📊 Watchlist
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {PORTFOLIO_STOCKS.filter(s => !s.slot).map((stock) => (
            <div key={stock.symbol} className="border border-gray-200 rounded p-4 hover:border-purple-300">
              <div className="flex justify-between items-start mb-3">
                <div>
                  <h3 className="font-bold text-gray-900">{stock.symbol}</h3>
                  <p className="text-sm text-gray-500">{stock.name}</p>
                </div>
                <button
                  onClick={() => handleAnalyze(stock)}
                  disabled={analyzing === stock.symbol || (results?.symbol === stock.symbol)}
                  className="px-4 py-2 bg-purple-500 hover:bg-purple-600 disabled:bg-gray-400 text-white rounded font-medium transition"
                >
                  {analyzing === stock.symbol ? 'Running...' : results?.symbol === stock.symbol ? 'View Result' : 'Analyze'}
                </button>
              </div>

              {/* Progress - Live Status */}
              {progress[stock.symbol] && (
                <div style={{
                  backgroundColor: 'rgb(250, 245, 255)',
                  border: '1px solid rgb(233, 213, 255)',
                  borderRadius: '6px',
                  padding: '12px',
                  fontSize: '13px',
                  color: 'rgb(55, 65, 81)',
                  whiteSpace: 'pre-line',
                  fontFamily: 'monospace',
                  animation: 'pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite'
                }}>
                  {progress[stock.symbol]}
                </div>
              )}
            </div>
            ))}
          </div>
        </div>
      </div>

      {/* Results Modal Popup */}
      {results && (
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
          onClick={() => setResults(null)}
        >
          <div
            style={{
              backgroundColor: 'white',
              borderRadius: '8px',
              boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.1)',
              maxWidth: '900px',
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
              backgroundColor: 'rgb(16, 185, 129)',
              padding: '24px',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'flex-start'
            }}>
              <div>
                <h3 style={{ fontSize: '28px', fontWeight: 'bold', color: 'white', margin: 0 }}>
                  ✅ {results.symbol} Analysis Complete
                </h3>
                <p style={{ color: 'rgb(167, 243, 208)', fontSize: '13px', marginTop: '8px', margin: '8px 0 0 0' }}>
                  Ollama Models Used:
                  <span style={{ fontFamily: 'monospace', backgroundColor: 'rgba(255, 255, 255, 0.2)', padding: '4px 8px', borderRadius: '4px', marginLeft: '8px' }}>
                    Agent2: {results.agents?.agent2_news?.result?.ranked_by || 'N/A'} | Agent3: {results.agents?.agent3_analysis?.result?.analysis?.ollama_model || 'N/A'}
                  </span>
                </p>
              </div>
              <button
                onClick={() => setResults(null)}
                style={{
                  color: 'white',
                  background: 'none',
                  border: 'none',
                  fontSize: '28px',
                  cursor: 'pointer',
                  fontWeight: 'bold'
                }}
              >
                ✕
              </button>
            </div>

            {/* Content */}
            <div style={{ padding: '24px', flex: 1, overflowY: 'auto' }}>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
            {/* Agent 1 Result */}
            <div className="bg-white rounded p-4">
              <p className="font-bold text-sm text-gray-600 mb-2">Agent 1: Price Fetcher</p>
              <p className="text-2xl text-green-600 font-bold">
                ✅ {results.agents?.agent1_price?.status}
              </p>
              {results.agents?.agent1_price?.result && (
                <div className="text-sm text-gray-600 mt-2">
                  <p>Price: ₹{results.agents.agent1_price.result.price}</p>
                  <p>Source: {results.agents.agent1_price.result.source}</p>
                  <div className="mt-2 flex items-center gap-2">
                    <span className="text-xs">Accuracy:</span>
                    <div className="flex-1 bg-gray-200 rounded h-2">
                      <div
                        className="bg-green-500 h-2 rounded"
                        style={{ width: `${results.agents.agent1_price.result.accuracy || 100}%` }}
                      />
                    </div>
                    <span className="text-xs font-bold">{results.agents.agent1_price.result.accuracy || 100}%</span>
                  </div>
                </div>
              )}
            </div>

            {/* Agent 2 Result */}
            <div className="bg-white rounded p-4">
              <p className="font-bold text-sm text-gray-600 mb-2">Agent 2: News Aggregator</p>
              <p className="text-2xl text-green-600 font-bold">
                ✅ {results.agents?.agent2_news?.status}
              </p>
              {results.agents?.agent2_news?.result && (
                <div className="text-sm text-gray-600 mt-2">
                  <p>Articles: {results.agents.agent2_news.result.articles?.length || 0}</p>
                  <p>Ranked by: {results.agents.agent2_news.result.ranked_by}</p>
                  <div className="mt-2 flex items-center gap-2">
                    <span className="text-xs">Accuracy:</span>
                    <div className="flex-1 bg-gray-200 rounded h-2">
                      <div
                        className="bg-blue-500 h-2 rounded"
                        style={{ width: `${results.agents.agent2_news.result.accuracy || 0}%` }}
                      />
                    </div>
                    <span className="text-xs font-bold">{Math.round(results.agents.agent2_news.result.accuracy || 0)}%</span>
                  </div>
                </div>
              )}
            </div>

            {/* Agent 3 Result */}
            <div className="bg-white rounded p-4">
              <p className="font-bold text-sm text-gray-600 mb-2">Agent 3: Analysis Engine</p>
              <p className="text-2xl text-green-600 font-bold">
                ✅ {results.agents?.agent3_analysis?.status}
              </p>
              {results.agents?.agent3_analysis?.result?.analysis && (
                <div className="text-sm text-gray-600 mt-2">
                  <p>Trend: {results.agents.agent3_analysis.result.analysis.trend}</p>
                  <p>Volatility: {results.agents.agent3_analysis.result.analysis.volatility}</p>
                  <p>Signals: {results.agents.agent3_analysis.result.analysis.signal_strength}/4</p>
                  <div className="mt-2 flex items-center gap-2">
                    <span className="text-xs">Blended Conviction:</span>
                    <div className="flex-1 bg-gray-200 rounded h-2">
                      <div
                        className="bg-purple-500 h-2 rounded"
                        style={{ width: `${results.agents.agent3_analysis.result.analysis.accuracy || 0}%` }}
                      />
                    </div>
                    <span className="text-xs font-bold">{Math.round(results.agents.agent3_analysis.result.analysis.accuracy || 0)}%</span>
                  </div>

                  {/* Research Scores Breakdown */}
                  {results.agents.agent3_analysis.result.analysis.research_scores && (
                    <div className="mt-3 text-xs bg-purple-50 p-2 rounded border border-purple-200">
                      <p className="font-bold text-purple-700 mb-2">Research Breakdown (Ollama):</p>
                      <div className="space-y-1">
                        <p>🔧 Technical: {Math.round(results.agents.agent3_analysis.result.analysis.research_scores.technical)}%</p>
                        <p>📊 Screening: {Math.round(results.agents.agent3_analysis.result.analysis.research_scores.screening)}%</p>
                        <p>💰 DCF Model: {Math.round(results.agents.agent3_analysis.result.analysis.research_scores.dcf)}%</p>
                        <p>🏆 Quality Moat: {Math.round(results.agents.agent3_analysis.result.analysis.research_scores.quality)}%</p>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Agent 4 Result */}
            <div className="bg-white rounded p-4">
              <p className="font-bold text-sm text-gray-600 mb-2">Agent 4: DB Persistence</p>
              <p className="text-2xl text-green-600 font-bold">
                ✅ {results.agents?.agent4_db?.status}
              </p>
              {results.agents?.agent4_db?.result && (
                <div className="text-sm text-gray-600 mt-2">
                  <p>Operations: {results.agents.agent4_db.result.operations_completed}/{results.agents.agent4_db.result.operations_completed + results.agents.agent4_db.result.operations_failed}</p>
                  <div className="mt-2 flex items-center gap-2">
                    <span className="text-xs">Accuracy:</span>
                    <div className="flex-1 bg-gray-200 rounded h-2">
                      <div
                        className="bg-indigo-500 h-2 rounded"
                        style={{ width: `${results.agents.agent4_db.result.accuracy || 0}%` }}
                      />
                    </div>
                    <span className="text-xs font-bold">{Math.round(results.agents.agent4_db.result.accuracy || 0)}%</span>
                  </div>
                  {results.agents.agent4_db.result.operations_failed > 0 && (
                    <div className="mt-3 text-xs bg-red-50 p-2 rounded border border-red-200">
                      <p className="font-bold text-red-700">Failed Operations:</p>
                      {results.agents.agent4_db.result.operations?.filter((op: any) => op.status === 'error').map((op: any, i: number) => (
                        <p key={i} className="text-red-600">{op.op}: {op.error}</p>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Agent 5 Result */}
            {results.agents?.agent5_screening?.status && results.agents.agent5_screening.status !== 'pending' && (
              <div className="bg-white rounded p-4">
                <p className="font-bold text-sm text-gray-600 mb-2">Agent 5: Conviction Booster</p>
                <p className="text-2xl text-green-600 font-bold">
                  ✅ {results.agents?.agent5_screening?.status}
                </p>
                {results.agents?.agent5_screening?.result && (
                  <div className="text-sm text-gray-600 mt-2">
                    <div className="mb-3 flex items-center gap-2">
                      <span className="text-xs">Screening Score:</span>
                      <div className="flex-1 bg-gray-200 rounded h-2">
                        <div
                          className="bg-cyan-500 h-2 rounded"
                          style={{ width: `${results.agents.agent5_screening.result.screening_score || 0}%` }}
                        />
                      </div>
                      <span className="text-xs font-bold">{Math.round(results.agents.agent5_screening.result.screening_score || 0)}/100</span>
                    </div>

                    {/* Screening Criteria Breakdown */}
                    <div className="mt-3 text-xs space-y-1 bg-cyan-50 p-2 rounded">
                      <p className="font-bold text-cyan-700">Screening Checks:</p>
                      {results.agents.agent5_screening.result.checks && Object.entries(results.agents.agent5_screening.result.checks).map(([key, check]: [string, any]) => (
                        <p key={key} className="text-gray-700">
                          {key.replace('_', ' ').toUpperCase()}: {check.score}/{check.max}
                          {check.value !== null && ` (${typeof check.value === 'number' ? check.value.toFixed(2) : check.value})`}
                        </p>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Full Insight */}
          {results.agents?.agent3_analysis?.result?.analysis?.ollama_insight && (
            <div className="bg-white rounded p-4 border-l-4 border-blue-500">
              <p className="font-bold text-gray-900 mb-2">Ollama Insight</p>
              <p className="text-sm text-gray-700 leading-relaxed">
                {results.agents.agent3_analysis.result.analysis.ollama_insight}
              </p>
              <p className="text-xs text-gray-500 mt-2">
                Model: {results.agents.agent3_analysis.result.analysis.ollama_model}
              </p>
            </div>
          )}

          <p className="text-xs text-gray-500 mt-4">
            Completed at: {new Date(results.timestamp || Date.now()).toLocaleString()}
          </p>
            </div>

            {/* Footer */}
            <div style={{
              backgroundColor: 'rgb(249, 250, 251)',
              padding: '16px 24px',
              borderTop: '1px solid rgb(229, 231, 235)',
              display: 'flex',
              justifyContent: 'flex-end'
            }}>
              <button
                onClick={() => setResults(null)}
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

      {error && (
        <div className="bg-red-50 border border-red-300 rounded p-4 text-red-700">
          {error}
        </div>
      )}
    </div>
  );
}
