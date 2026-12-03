import { useState, useEffect } from 'react';

interface ThinkingRecord {
  thinking_type: string;
  observation: string;
  reasoning: string;
  confidence_delta: number;
  new_insights: string[];
  timestamp: string;
  simplified?: string;
}

export default function AgentThinkingWidget({ selectedStock }: { selectedStock: string }) {
  const [thinkingData, setThinkingData] = useState<ThinkingRecord[]>([]);
  const [debateData, setDebateData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [simplifying, setSimplifying] = useState(false);
  const [error, setError] = useState('');
  const [activeTab, setActiveTab] = useState<'thinking' | 'risks'>('thinking');

  const simplifyText = async (text: string): Promise<string> => {
    try {
      const response = await fetch('http://localhost:11434/api/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model: 'qwen2.5:7b',
          prompt: `Simplify this technical stock analysis into plain, easy-to-understand English for a regular investor. Be concise (1-2 sentences). Remove jargon.\n\nText: ${text}\n\nSimplified:`,
          stream: false,
        }),
      });
      if (!response.ok) return text;
      const data = await response.json();
      return data.response?.trim() || text;
    } catch {
      return text;
    }
  };

  const fetchThinkingData = async (stock: string) => {
    setLoading(true);
    setSimplifying(true);
    setError('');
    try {
      const [thinkingRes, debateRes] = await Promise.all([
        fetch(`http://localhost:8000/api/agent/thinking/${stock}?limit=10&_t=${Date.now()}`, {
          headers: { 'Cache-Control': 'no-cache', 'Pragma': 'no-cache' },
        }),
        fetch(`http://localhost:8000/api/debate/${stock}?_t=${Date.now()}`, {
          headers: { 'Cache-Control': 'no-cache', 'Pragma': 'no-cache' },
        }),
      ]);

      if (!thinkingRes.ok || !debateRes.ok) throw new Error(`HTTP error`);

      const thinkingJson = await thinkingRes.json();
      const debateJson = await debateRes.json();

      // Simplify each thinking record
      const simplifiedRecords = await Promise.all(
        (thinkingJson.thinking_records || []).map(async (record: ThinkingRecord) => {
          const combined = `${record.observation}. ${record.reasoning}`;
          const simplified = await simplifyText(combined);
          return { ...record, simplified };
        })
      );

      setThinkingData(simplifiedRecords);
      setDebateData(debateJson);
    } catch (err: any) {
      setError(err.message || 'Failed to fetch data');
      setThinkingData([]);
      setDebateData(null);
    } finally {
      setLoading(false);
      setSimplifying(false);
    }
  };

  useEffect(() => {
    fetchThinkingData(selectedStock);
  }, [selectedStock]);

  const getThinkingIcon = (type: string) => {
    const icons: Record<string, string> = {
      anomaly_verification: '🔍',
      pattern_learning: '📊',
      prediction: '🎯',
      relationship_analysis: '🔗',
      sector_context: '🌍',
      regime_detection: '📈',
      confidence_refinement: '⚙️',
    };
    return icons[type] || '💭';
  };

  const getConfidenceColor = (delta: number) => {
    if (delta > 0) return 'text-green-600 bg-green-50';
    if (delta < 0) return 'text-red-600 bg-red-50';
    return 'text-gray-600 bg-gray-50';
  };

  return (
    <div className="bg-white border rounded-lg p-6">
      <div className="flex justify-between items-center mb-4">
        <h3 className="text-xl font-bold text-gray-900">🧠 Agent Thinking Summary</h3>
        <div className="flex gap-2 border-b">
          <button
            onClick={() => setActiveTab('thinking')}
            className={`py-1 px-3 text-sm font-medium transition ${
              activeTab === 'thinking'
                ? 'text-blue-600 border-b-2 border-blue-600'
                : 'text-gray-600 hover:text-gray-900'
            }`}
          >
            💭 Thinking
          </button>
          <button
            onClick={() => setActiveTab('risks')}
            className={`py-1 px-3 text-sm font-medium transition ${
              activeTab === 'risks'
                ? 'text-blue-600 border-b-2 border-blue-600'
                : 'text-gray-600 hover:text-gray-900'
            }`}
          >
            ⚡ Risks & Opportunities
          </button>
        </div>
      </div>

      {(loading || simplifying) && (
        <div className="text-center text-gray-500 py-8">
          {simplifying ? '✨ Simplifying agent insights...' : 'Loading agent thinking...'}
        </div>
      )}

      {error && (
        <div className="bg-red-50 border border-red-200 rounded p-4 text-red-700 text-sm">
          {error}
        </div>
      )}

      {!loading && activeTab === 'thinking' && thinkingData.length === 0 && !error && (
        <div className="text-center text-gray-500 py-8">No thinking data available yet</div>
      )}

      {/* Thinking Tab */}
      {activeTab === 'thinking' && thinkingData.length > 0 && (
        <div className="space-y-4">
          {thinkingData.map((record, idx) => (
            <div key={idx} className="border border-gray-200 rounded-lg p-4 hover:shadow-md transition">
              <div className="flex items-start justify-between mb-2">
                <div className="flex items-center gap-2">
                  <span className="text-xl">{getThinkingIcon(record.thinking_type)}</span>
                  <div>
                    <h4 className="font-semibold text-gray-900 capitalize">
                      {record.thinking_type.replace(/_/g, ' ')}
                    </h4>
                    <p className="text-xs text-gray-500">
                      {new Date(record.timestamp).toLocaleString()}
                    </p>
                  </div>
                </div>
                <span className={`px-3 py-1 text-sm font-bold rounded ${getConfidenceColor(record.confidence_delta)}`}>
                  {record.confidence_delta > 0 ? '+' : ''}{record.confidence_delta.toFixed(1)}%
                </span>
              </div>

              <div className="bg-blue-50 border-l-4 border-blue-400 p-3 mb-3 rounded">
                <p className="text-sm text-gray-800 leading-relaxed">
                  {record.simplified || `${record.observation}. ${record.reasoning}`}
                </p>
              </div>

              {record.new_insights && record.new_insights.length > 0 && (
                <div className="bg-blue-50 rounded p-2">
                  <p className="text-xs font-semibold text-blue-900 mb-1">💡 New Insights:</p>
                  <ul className="space-y-1">
                    {record.new_insights.map((insight, i) => (
                      <li key={i} className="text-xs text-blue-800 flex items-start gap-1">
                        <span>•</span> {insight}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Risks & Opportunities Tab */}
      {activeTab === 'risks' && debateData && (
        <div className="space-y-4">
          {/* Opportunities */}
          {debateData.key_opportunities && debateData.key_opportunities.length > 0 && (
            <div className="bg-green-50 border border-green-200 rounded-lg p-4">
              <h4 className="font-bold text-green-700 mb-3">✅ Key Opportunities</h4>
              <ul className="space-y-2">
                {debateData.key_opportunities.map((opp: string, idx: number) => (
                  <li key={idx} className="flex items-start gap-2 text-sm text-green-800">
                    <span className="text-green-600 font-bold mt-0.5">•</span>
                    <span>{opp}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Risks */}
          {debateData.key_risks && debateData.key_risks.length > 0 && (
            <div className="bg-red-50 border border-red-200 rounded-lg p-4">
              <h4 className="font-bold text-red-700 mb-3">⚠️ Key Risks</h4>
              <ul className="space-y-2">
                {debateData.key_risks.map((risk: string, idx: number) => (
                  <li key={idx} className="flex items-start gap-2 text-sm text-red-800">
                    <span className="text-red-600 font-bold mt-0.5">•</span>
                    <span>{risk}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Bull & Bear Cases */}
          <div className="space-y-3">
            {debateData.bull_case && (
              <div className="bg-gradient-to-r from-green-50 to-blue-50 border border-green-200 rounded-lg p-4">
                <h4 className="font-bold text-green-700 mb-2">🐂 Bull Case</h4>
                <p className="text-sm text-gray-700 leading-relaxed">{debateData.bull_case}</p>
              </div>
            )}
            {debateData.bear_case && (
              <div className="bg-gradient-to-r from-red-50 to-orange-50 border border-red-200 rounded-lg p-4">
                <h4 className="font-bold text-red-700 mb-2">🐻 Bear Case</h4>
                <p className="text-sm text-gray-700 leading-relaxed">{debateData.bear_case}</p>
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === 'risks' && !debateData && !loading && (
        <div className="text-center text-gray-500 py-8">No risks & opportunities data available</div>
      )}
    </div>
  );
}
