import { useState } from 'react';

const ALL_SYMBOLS = [
  // Conviction slots (15)
  'NAUKRI', 'BAJFINANCE', 'ICICIBANK', 'HAL', 'BEL', 'CHOLAFIN', 'WAAREEENER', 'IEX', 'POLICYBZR',
  'IONEXCHANG', 'LT', 'LALPATHLAB', 'DATAPATTNS', 'NETWEB', 'MCX',
  // Legacy holdings (20)
  'BSE', 'EICHERMOT', 'SBIN', 'KEI', 'MAZDOCK', 'TITAN', 'M&M', 'PERSISTENT', 'RELIANCE', 'CDSL',
  'ABB', 'CUMMINSIND', 'APOLLOHOSP', 'HCLTECH', 'HDFCAMC', 'BRITANNIA', 'BAJAJ-AUTO', 'GRSE', 'BHARTIARTL', 'EMMVEE'
];

interface AgentStatus {
  status: string;
  result?: any;
}

interface WorkflowStatus {
  symbol: string;
  workflow_status: string;
  agents: {
    agent1_price: AgentStatus;
    agent2_news: AgentStatus;
    agent3_analysis: AgentStatus;
  };
  results: any;
  start_time: string;
  end_time?: string;
}

export default function AgentWorkflow() {
  const [selectedSymbol, setSelectedSymbol] = useState('NAUKRI');
  const [running, setRunning] = useState(false);
  const [status, setStatus] = useState<WorkflowStatus | null>(null);

  const runWorkflow = async () => {
    setRunning(true);
    try {
      const res = await fetch(`http://localhost:8000/api/agents/run/${selectedSymbol}`);
      if (res.ok) {
        const data = await res.json();
        setStatus(data);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setRunning(false);
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'success': return 'bg-green-100 text-green-700 border-green-200';
      case 'error': return 'bg-red-100 text-red-700 border-red-200';
      case 'running': return 'bg-yellow-100 text-yellow-700 border-yellow-200';
      default: return 'bg-gray-100 text-gray-700 border-gray-200';
    }
  };

  const getStatusEmoji = (status: string) => {
    switch (status) {
      case 'success': return '✅';
      case 'error': return '❌';
      case 'running': return '⏳';
      default: return '⏸';
    }
  };

  return (
    <div className="p-8 max-w-6xl">
      <h1 className="text-4xl font-bold text-gray-900 mb-8">Multi-Agent Workflow</h1>

      {/* Controls */}
      <div className="bg-white border rounded-lg p-6 mb-8">
        <label className="block text-sm font-medium text-gray-900 mb-2">Select Stock</label>
        <div className="flex gap-4">
          <select
            value={selectedSymbol}
            onChange={(e) => setSelectedSymbol(e.target.value)}
            disabled={running}
            className="flex-1 px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {ALL_SYMBOLS.map(s => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <button
            onClick={runWorkflow}
            disabled={running}
            className={`px-6 py-2 rounded-lg font-medium transition-colors ${
              running
                ? 'bg-gray-300 text-gray-600 cursor-not-allowed'
                : 'bg-blue-600 text-white hover:bg-blue-700'
            }`}
          >
            {running ? 'Running...' : 'Run Workflow'}
          </button>
        </div>
      </div>

      {status && (
        <div>
          {/* Workflow Status */}
          <div className={`border rounded-lg p-6 mb-8 ${getStatusColor(status.workflow_status)}`}>
            <h2 className="text-2xl font-bold mb-2">
              {getStatusEmoji(status.workflow_status)} Workflow: {status.workflow_status.toUpperCase()}
            </h2>
            <p className="text-sm">Started: {new Date(status.start_time).toLocaleTimeString()}</p>
            {status.end_time && (
              <p className="text-sm">Ended: {new Date(status.end_time).toLocaleTimeString()}</p>
            )}
          </div>

          {/* Agent Status Cards */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
            {/* Agent 1: Price Fetcher */}
            <div className={`border rounded-lg p-6 ${getStatusColor(status.agents.agent1_price.status)}`}>
              <h3 className="text-lg font-bold mb-3">
                {getStatusEmoji(status.agents.agent1_price.status)} Agent 1: Price Fetcher
              </h3>
              <div className="text-sm space-y-1">
                <p><span className="font-medium">Status:</span> {status.agents.agent1_price.status}</p>
                {status.agents.agent1_price.result?.price && (
                  <>
                    <p><span className="font-medium">Price:</span> ₹{status.agents.agent1_price.result.price.toFixed(2)}</p>
                    <p><span className="font-medium">Day Change:</span> {status.agents.agent1_price.result.dayChange.toFixed(2)}%</p>
                    <p><span className="font-medium">52W High:</span> ₹{status.agents.agent1_price.result.high52w.toFixed(2)}</p>
                  </>
                )}
              </div>
            </div>

            {/* Agent 2: News Aggregator */}
            <div className={`border rounded-lg p-6 ${getStatusColor(status.agents.agent2_news.status)}`}>
              <h3 className="text-lg font-bold mb-3">
                {getStatusEmoji(status.agents.agent2_news.status)} Agent 2: News Aggregator
              </h3>
              <div className="text-sm space-y-1">
                <p><span className="font-medium">Status:</span> {status.agents.agent2_news.status}</p>
                {status.agents.agent2_news.result?.articles && (
                  <p><span className="font-medium">Articles:</span> {status.agents.agent2_news.result.articles.length} found</p>
                )}
              </div>
            </div>

            {/* Agent 3: Analysis Engine */}
            <div className={`border rounded-lg p-6 ${getStatusColor(status.agents.agent3_analysis.status)}`}>
              <h3 className="text-lg font-bold mb-3">
                {getStatusEmoji(status.agents.agent3_analysis.status)} Agent 3: Analysis Engine
              </h3>
              <div className="text-sm space-y-1">
                <p><span className="font-medium">Status:</span> {status.agents.agent3_analysis.status}</p>
                {status.agents.agent3_analysis.result?.error && (
                  <p className="text-red-700 font-medium">Error: {status.agents.agent3_analysis.result.error}</p>
                )}
                {status.agents.agent3_analysis.result?.analysis && (
                  <>
                    <p><span className="font-medium">Trend:</span> {status.agents.agent3_analysis.result.analysis.trend}</p>
                    <p><span className="font-medium">Volatility:</span> {status.agents.agent3_analysis.result.analysis.volatility}</p>
                    <p><span className="font-medium">Recommendation:</span> {status.agents.agent3_analysis.result.recommendation}</p>
                  </>
                )}
              </div>
            </div>
          </div>

          {/* Raw Data */}
          <details className="bg-white border rounded-lg p-6">
            <summary className="cursor-pointer font-semibold text-gray-900">Full Workflow Data (JSON)</summary>
            <pre className="mt-4 text-xs overflow-auto bg-gray-100 p-4 rounded">
              {JSON.stringify(status, null, 2)}
            </pre>
          </details>
        </div>
      )}
    </div>
  );
}
