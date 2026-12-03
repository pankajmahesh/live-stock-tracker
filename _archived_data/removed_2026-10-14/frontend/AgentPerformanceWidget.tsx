import { useState, useEffect } from 'react';

export default function AgentPerformanceWidget({ selectedStock }: { selectedStock: string }) {
  const [performance, setPerformance] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const fetchPerformance = async (stock: string) => {
    setLoading(true);
    setError('');
    try {
      const response = await fetch(
        `http://localhost:8000/api/agent/performance/${stock}?_t=${Date.now()}`,
        {
          headers: {
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache',
          },
        }
      );
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      setPerformance(data);
    } catch (err: any) {
      setError(err.message || 'Failed to fetch performance data');
      setPerformance(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPerformance(selectedStock);
  }, [selectedStock]);

  if (loading) {
    return (
      <div className="bg-white border rounded-lg p-6">
        <h3 className="text-xl font-bold text-gray-900 mb-4">📊 Agent Performance</h3>
        <div className="text-center text-gray-500 py-8">Loading performance metrics...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-white border rounded-lg p-6">
        <h3 className="text-xl font-bold text-gray-900 mb-4">📊 Agent Performance</h3>
        <div className="bg-red-50 border border-red-200 rounded p-4 text-red-700 text-sm">
          {error}
        </div>
      </div>
    );
  }

  if (!performance) {
    return (
      <div className="bg-white border rounded-lg p-6">
        <h3 className="text-xl font-bold text-gray-900 mb-4">📊 Agent Performance</h3>
        <div className="text-center text-gray-500 py-8">No performance data available yet</div>
      </div>
    );
  }

  const categories = performance.thinking_categories || {};
  const totalThoughts = performance.total_thoughts || 0;

  return (
    <div className="bg-white border rounded-lg p-6">
      <h3 className="text-xl font-bold text-gray-900 mb-4">📊 Agent Performance - {selectedStock}</h3>

      {/* Key Metrics */}
      <div className="grid grid-cols-3 gap-4 mb-6">
        <div className="bg-purple-50 p-4 rounded-lg border border-purple-200">
          <p className="text-xs font-semibold text-gray-600 mb-1">Total Thoughts</p>
          <p className="text-3xl font-bold text-purple-600">{totalThoughts}</p>
          <p className="text-xs text-gray-500 mt-1">thinking cycles</p>
        </div>
        <div className="bg-orange-50 p-4 rounded-lg border border-orange-200">
          <p className="text-xs font-semibold text-gray-600 mb-1">Adjustments Made</p>
          <p className="text-3xl font-bold text-orange-600">
            {performance.total_adjustments || 0}
          </p>
          <p className="text-xs text-gray-500 mt-1">score refinements</p>
        </div>
        <div className="bg-indigo-50 p-4 rounded-lg border border-indigo-200">
          <p className="text-xs font-semibold text-gray-600 mb-1">Avg Confidence</p>
          <p className="text-3xl font-bold text-indigo-600">
            {(performance.average_confidence || 0).toFixed(0)}%
          </p>
          <p className="text-xs text-gray-500 mt-1">thinking confidence</p>
        </div>
      </div>

      {/* Thinking Categories Breakdown */}
      {Object.keys(categories).length > 0 && (
        <div className="border-t pt-4">
          <p className="text-sm font-semibold text-gray-700 mb-3">Thinking Activity Breakdown</p>
          <div className="space-y-2">
            {Object.entries(categories)
              .sort(([, a], [, b]) => (b as number) - (a as number))
              .map(([category, count]) => {
                const percentage = totalThoughts > 0 ? ((count as number) / totalThoughts) * 100 : 0;
                const icons: Record<string, string> = {
                  anomaly_verification: '🔍',
                  pattern_learning: '📊',
                  prediction: '🎯',
                  relationship_analysis: '🔗',
                  sector_context: '🌍',
                  regime_detection: '📈',
                  confidence_refinement: '⚙️',
                };
                const icon = icons[category] || '💭';

                return (
                  <div key={category}>
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-sm font-medium text-gray-700">
                        {icon} {category.replace(/_/g, ' ')}
                      </span>
                      <span className="text-sm font-bold text-gray-600">
                        {count} ({percentage.toFixed(0)}%)
                      </span>
                    </div>
                    <div className="w-full bg-gray-200 rounded-full h-2">
                      <div
                        className="bg-gradient-to-r from-blue-500 to-purple-500 h-2 rounded-full transition-all"
                        style={{ width: `${percentage}%` }}
                      />
                    </div>
                  </div>
                );
              })}
          </div>
        </div>
      )}

      {/* Insights */}
      <div className="bg-blue-50 border-l-4 border-blue-400 p-3 rounded mt-4">
        <p className="text-xs font-semibold text-blue-900 mb-1">💡 Agent Insight</p>
        <p className="text-sm text-blue-800">
          {totalThoughts > 10
            ? `Agent has performed ${totalThoughts} deep analysis cycles for ${selectedStock}. `
            : 'Agent is still gathering data. '}
          {performance.total_adjustments > 0
            ? `Made ${performance.total_adjustments} conviction adjustments based on analysis.`
            : 'Awaiting enough data for confidence refinements.'}
        </p>
      </div>
    </div>
  );
}
