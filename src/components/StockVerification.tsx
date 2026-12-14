import { useState, useEffect } from 'react';

const ALL_STOCKS = [
  // Top 15 Conviction Portfolio (Multi-factor optimized)
  'SBIN', 'HCLTECH', 'HDFCAMC', 'ICICIBANK', 'M&M', 'WAAREEENER', 'MAZDOCK',
  'EICHERMOT', 'RELIANCE', 'PERSISTENT', 'BAJAJ-AUTO', 'BAJFINANCE', 'HAL',
  'CHOLAFIN', 'BHARTIARTL'
];

const OLLAMA_MODELS = ['qwen2.5:7b', 'mistral:latest', 'llama2:latest', 'neural-chat:7b'];

interface StockStatus {
  symbol: string;
  status: 'loading' | 'success' | 'error' | 'pending';
  error?: string;
}

interface OllamaStatus {
  status: 'ok' | 'error';
  models: string[];
  error?: string;
}

export default function StockVerification() {
  const [stocks, setStocks] = useState<StockStatus[]>(
    ALL_STOCKS.map(s => ({ symbol: s, status: 'pending' }))
  );
  const [summary, setSummary] = useState({ success: 0, error: 0, total: ALL_STOCKS.length });
  const [ollama, setOllama] = useState<OllamaStatus>({ status: 'error', models: [] });
  const [backend, setBackend] = useState<{ status: 'ok' | 'error'; version?: string }>({ status: 'error' });

  useEffect(() => {
    // Test Backend Health
    const testBackend = async () => {
      try {
        const res = await fetch('http://localhost:8000/api/health');
        if (res.ok) {
          setBackend({ status: 'ok' });
        }
      } catch (err) {
        setBackend({ status: 'error' });
      }
    };

    // Test Ollama
    const testOllama = async () => {
      try {
        const res = await fetch('http://localhost:11434/api/tags');
        if (res.ok) {
          const data = await res.json();
          const models = data.models?.map((m: any) => m.name) || [];
          const available = OLLAMA_MODELS.filter(model =>
            models.some((m: string) => m.includes(model.split(':')[0]))
          );
          setOllama({ status: 'ok', models: available });
        }
      } catch (err) {
        setOllama({ status: 'error', models: [], error: 'Ollama not running on :11434' });
      }
    };

    testBackend();
    testOllama();
  }, []);

  useEffect(() => {
    const testStocks = async () => {
      const results = [...stocks];

      for (let i = 0; i < ALL_STOCKS.length; i++) {
        const symbol = ALL_STOCKS[i];
        results[i] = { symbol, status: 'loading' };
        setStocks([...results]);

        try {
          const res = await fetch(`http://localhost:8000/api/stock/${symbol}/analysis`);
          if (res.ok) {
            const data = await res.json();
            results[i] = { symbol, status: 'success' };
          } else {
            results[i] = { symbol, status: 'error', error: `HTTP ${res.status}` };
          }
        } catch (err: any) {
          results[i] = { symbol, status: 'error', error: err.message };
        }

        setStocks([...results]);
      }

      const success = results.filter(s => s.status === 'success').length;
      const error = results.filter(s => s.status === 'error').length;
      setSummary({ success, error, total: ALL_STOCKS.length });
    };

    testStocks();
  }, []);

  const success = stocks.filter(s => s.status === 'success').length;
  const error = stocks.filter(s => s.status === 'error').length;
  const loading = stocks.filter(s => s.status === 'loading').length;

  return (
    <div className="p-8 max-w-6xl">
      <h1 className="text-4xl font-bold text-gray-900 mb-8">System Verification Test</h1>

      {/* Backend & Ollama Status */}
      <div className="grid grid-cols-2 gap-6 mb-8">
        <div className={`border rounded-lg p-6 ${backend.status === 'ok' ? 'bg-green-50 border-green-200' : 'bg-red-50 border-red-200'}`}>
          <div className="text-lg font-semibold mb-2 text-gray-900">
            {backend.status === 'ok' ? '✅ Backend' : '❌ Backend'}
          </div>
          <div className="text-sm text-gray-600">Port 8000</div>
          <div className={`text-sm font-medium mt-2 ${backend.status === 'ok' ? 'text-green-700' : 'text-red-700'}`}>
            {backend.status === 'ok' ? 'Running' : 'Not responding'}
          </div>
        </div>

        <div className={`border rounded-lg p-6 ${ollama.status === 'ok' ? 'bg-green-50 border-green-200' : 'bg-red-50 border-red-200'}`}>
          <div className="text-lg font-semibold mb-2 text-gray-900">
            {ollama.status === 'ok' ? '✅ Ollama' : '❌ Ollama'}
          </div>
          <div className="text-sm text-gray-600">Port 11434</div>
          <div className={`text-sm font-medium mt-2 ${ollama.status === 'ok' ? 'text-green-700' : 'text-red-700'}`}>
            {ollama.status === 'ok' ? `${ollama.models.length} models ready` : ollama.error}
          </div>
          {ollama.models.length > 0 && (
            <div className="text-xs text-gray-600 mt-2">
              {ollama.models.join(', ')}
            </div>
          )}
        </div>
      </div>

      {/* Stock Summary */}
      <div className="grid grid-cols-4 gap-6 mb-8">
        <div className="bg-white border rounded-lg p-6">
          <div className="text-sm text-gray-600 mb-2">Total Stocks</div>
          <div className="text-3xl font-bold text-gray-900">{summary.total}</div>
        </div>
        <div className="bg-white border rounded-lg p-6">
          <div className="text-sm text-gray-600 mb-2">✅ Loaded</div>
          <div className="text-3xl font-bold text-green-600">{success}</div>
        </div>
        <div className="bg-white border rounded-lg p-6">
          <div className="text-sm text-gray-600 mb-2">❌ Failed</div>
          <div className="text-3xl font-bold text-red-600">{error}</div>
        </div>
        <div className="bg-white border rounded-lg p-6">
          <div className="text-sm text-gray-600 mb-2">⏳ Loading</div>
          <div className="text-3xl font-bold text-yellow-600">{loading}</div>
        </div>
      </div>

      {/* Progress Bar */}
      <div className="bg-white border rounded-lg p-6 mb-8">
        <div className="text-sm font-semibold text-gray-900 mb-2">
          Progress: {success}/{summary.total} ({Math.round((success / summary.total) * 100)}%)
        </div>
        <div className="w-full bg-gray-200 rounded-full h-2">
          <div
            className="bg-green-500 h-2 rounded-full transition-all"
            style={{ width: `${(success / summary.total) * 100}%` }}
          ></div>
        </div>
      </div>

      {/* Stock List */}
      <div className="bg-white border rounded-lg p-6">
        <h2 className="text-2xl font-bold text-gray-900 mb-4">Stock Details</h2>
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b">
              <th className="text-left py-3 px-4 font-semibold">Symbol</th>
              <th className="text-left py-3 px-4 font-semibold">Status</th>
              <th className="text-left py-3 px-4 font-semibold">Error</th>
            </tr>
          </thead>
          <tbody>
            {stocks.map(stock => (
              <tr key={stock.symbol} className="border-b hover:bg-gray-50">
                <td className="py-3 px-4 font-medium text-gray-900">{stock.symbol}</td>
                <td className="py-3 px-4">
                  <span className={`px-2 py-1 text-xs rounded font-medium ${
                    stock.status === 'success' ? 'bg-green-100 text-green-700' :
                    stock.status === 'error' ? 'bg-red-100 text-red-700' :
                    stock.status === 'loading' ? 'bg-yellow-100 text-yellow-700' :
                    'bg-gray-100 text-gray-700'
                  }`}>
                    {stock.status === 'loading' ? '⏳ Loading' :
                     stock.status === 'success' ? '✅ OK' :
                     stock.status === 'error' ? '❌ Failed' :
                     '⏸ Pending'}
                  </span>
                </td>
                <td className="py-3 px-4 text-red-600 text-xs">{stock.error || ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Summary */}
      <div className="mt-8 p-4 bg-blue-50 border border-blue-200 rounded-lg">
        <h3 className="font-semibold text-blue-900 mb-2">Test Result</h3>
        {success === summary.total ? (
          <p className="text-blue-800">✅ All {summary.total} stocks loaded successfully!</p>
        ) : (
          <p className="text-blue-800">❌ {error} stocks failed to load. Check backend logs.</p>
        )}
      </div>
    </div>
  );
}
