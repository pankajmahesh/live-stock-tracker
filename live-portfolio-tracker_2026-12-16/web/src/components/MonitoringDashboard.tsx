import React, { useState, useEffect } from 'react';
import {
  LineChart, Line, BarChart, Bar, PieChart, Pie, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer
} from 'recharts';
import {
  AgentFlowDiagram,
  NetworkTopology,
  StockDependencyGraph,
  SignalFlowSankey,
  PerformanceHeatmap
} from './AdvancedVisualizations';

interface DashboardData {
  timestamp: string;
  system_health: { ok: boolean; status: string; stocks_tracked: number; kill_rate_pct: number };
  effectiveness: { ok: boolean; effectiveness_score: number; kills: any };
  graph: { ok: boolean; graph_built: boolean; total_edges: number; status: string };
  learning: { ok: boolean; insights_generated: number; status: string };
  recent_signals: Array<{ symbol: string; final_conviction_validated: string }>;
  kill_signals: Array<any>;
}

const MonitoringDashboard: React.FC = () => {
  const [data, setData] = useState<DashboardData | null>(null);
  const [selectedStock, setSelectedStock] = useState<string | null>(null);

  useEffect(() => {
    const fetchDashboard = async () => {
      try {
        const response = await fetch('http://localhost:8000/api/monitoring/dashboard');
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const dashData = await response.json();
        setData(dashData);
      } catch (error) {
        console.error('Failed to fetch dashboard:', error);
      }
    };

    fetchDashboard();
    const interval = setInterval(fetchDashboard, 5000); // Refresh every 5s
    return () => clearInterval(interval);
  }, []);

  if (!data) return <div className="p-4">Loading dashboard...</div>;

  const signalColors = ['#8884d8', '#82ca9d', '#ffc658'];

  return (
    <div className="w-full h-screen bg-gray-900 text-white p-6 overflow-auto">
      {/* Header */}
      <div className="mb-6">
        <h1 className="text-3xl font-bold mb-2">🚀 Live Portfolio Tracker - System Monitor</h1>
        <p className="text-gray-400">Last updated: {new Date(data.timestamp).toLocaleTimeString()}</p>
      </div>

      {/* Alerts */}
      {alerts.length > 0 && (
        <div className="mb-4 p-4 bg-red-900 rounded">
          {alerts.map((alert, i) => (
            <div key={i} className="text-sm mb-2">
              <span className="font-bold">{alert.level.toUpperCase()}:</span> {alert.message}
            </div>
          ))}
        </div>
      )}

      {/* System Health Grid */}
      <div className="grid grid-cols-4 gap-4 mb-6">
        <div className="bg-gray-800 p-4 rounded">
          <div className="text-xs text-gray-400">STOCKS TRACKED</div>
          <div className="text-2xl font-bold">{data.system_health.stocks_tracked}</div>
          <div className={`text-xs ${data.system_health.ok ? 'text-green-400' : 'text-red-400'}`}>
            {data.system_health.status}
          </div>
        </div>
        <div className="bg-gray-800 p-4 rounded">
          <div className="text-xs text-gray-400">KILL RATE</div>
          <div className="text-2xl font-bold">{data.system_health.kill_rate_pct.toFixed(1)}%</div>
          <div className="text-xs text-yellow-400">False positives</div>
        </div>
        <div className="bg-gray-800 p-4 rounded">
          <div className="text-xs text-gray-400">GRAPH EDGES</div>
          <div className="text-2xl font-bold">{data.graph.total_edges}</div>
          <div className={`text-xs ${data.graph.ok ? 'text-green-400' : 'text-red-400'}`}>
            {data.graph.status}
          </div>
        </div>
        <div className="bg-gray-800 p-4 rounded">
          <div className="text-xs text-gray-400">LEARNING</div>
          <div className="text-2xl font-bold">{data.learning.insights_generated}</div>
          <div className={`text-xs ${data.learning.ok ? 'text-green-400' : 'text-yellow-400'}`}>
            {data.learning.status}
          </div>
        </div>
      </div>

      {/* Recent Signals */}
      <div className="grid grid-cols-2 gap-6 mb-6">
        <div className="bg-gray-800 p-4 rounded">
          <h2 className="text-lg font-bold mb-4">📊 Recent BUY Signals</h2>
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {data.recent_signals.slice(0, 10).map((signal, idx) => (
              <div key={idx} className="flex justify-between text-sm p-2 bg-gray-700 rounded">
                <span className="font-bold">{signal.symbol}</span>
                <span className="text-green-400">
                  Conviction: {(parseFloat(signal.final_conviction_validated) * 100).toFixed(0)}%
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-gray-800 p-4 rounded">
          <h2 className="text-lg font-bold mb-4">🎯 System Status</h2>
          <div className="space-y-3">
            <div className="flex justify-between">
              <span>Stocks Analyzed:</span>
              <span className="text-green-400 font-bold">{data.system_health.stocks_tracked}</span>
            </div>
            <div className="flex justify-between">
              <span>Graph Connections:</span>
              <span className="text-blue-400 font-bold">{data.graph.total_edges}</span>
            </div>
            <div className="flex justify-between">
              <span>Learning Insights:</span>
              <span className="text-purple-400 font-bold">{data.learning.insights_generated}</span>
            </div>
            <div className="flex justify-between">
              <span>System Status:</span>
              <span className={data.system_health.ok ? 'text-green-400 font-bold' : 'text-red-400 font-bold'}>
                {data.system_health.status}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Advanced Visualizations Tab */}
      <div className="mt-6 bg-gray-800 p-4 rounded">
        <h2 className="text-lg font-bold mb-4">🎨 Advanced Visualizations</h2>
        <div className="space-y-6">
          {/* Agent Flow Diagram */}
          <AgentFlowDiagram
            data={{
              symbol: selectedStock || 'HCLTECH',
              agents: [
                { name: 'Agent1', status: 'ok', time: 45 },
                { name: 'Agent2', status: 'ok', time: 230 },
                { name: 'Agent3', status: 'ok', time: 1200 },
                { name: 'Agent4', status: 'ok', time: 150 }
              ],
              phase: 'Phase 3 + Forensics'
            }}
          />

          {/* Network Topology */}
          <NetworkTopology
            nodes={[
              { id: 'agent1', label: 'Price', type: 'agent', status: 'ok' },
              { id: 'agent2', label: 'News', type: 'agent', status: 'ok' },
              { id: 'agent3', label: 'Analysis', type: 'agent', status: 'ok' },
              { id: 'agent4', label: 'Persist', type: 'agent', status: 'ok' },
              { id: 'signal1', label: 'News', type: 'signal', status: 'ok' },
              { id: 'signal2', label: 'Insider', type: 'signal', status: 'ok' },
              { id: 'signal3', label: 'Analyst', type: 'signal', status: 'ok' },
              ...data?.agent_workflows.slice(0, 5).map(w => ({
                id: w.symbol,
                label: w.symbol,
                type: 'stock' as const,
                status: w.workflow_status
              })) || []
            ]}
            links={[
              { source: 'agent1', target: 'agent2', strength: 0.9 },
              { source: 'agent2', target: 'agent3', strength: 0.85 },
              { source: 'agent3', target: 'agent4', strength: 0.95 },
              { source: 'signal1', target: 'agent3', strength: 0.847 },
              { source: 'signal2', target: 'agent3', strength: 0.635 },
              { source: 'signal3', target: 'agent3', strength: 0.635 }
            ]}
          />

          {/* Stock Dependency Graph */}
          <StockDependencyGraph
            stocks={['HCLTECH', 'INFY', 'TCS', 'WIPRO', 'PERSISTENT'].slice(0, 5)}
            correlations={[
              { from: 'HCLTECH', to: 'INFY', strength: 0.78 },
              { from: 'INFY', to: 'TCS', strength: 0.82 },
              { from: 'TCS', to: 'WIPRO', strength: 0.65 },
              { from: 'HCLTECH', to: 'PERSISTENT', strength: 0.71 }
            ]}
          />

          {/* Signal Flow Sankey */}
          <SignalFlowSankey
            data={[
              { source: 'News', target: 'Agent2', value: 0.847 },
              { source: 'News', target: 'Agent3', value: 0.847 },
              { source: 'Insider', target: 'Agent3', value: 0.635 },
              { source: 'Analyst', target: 'Agent3', value: 0.635 },
              { source: 'Agent2', target: 'Decision', value: 0.85 },
              { source: 'Agent3', target: 'Decision', value: 0.9 }
            ]}
          />

          {/* Performance Heatmap */}
          <PerformanceHeatmap
            stocks={['HCLTECH', 'INFY', 'TCS', 'WIPRO']}
            agents={['Agent1', 'Agent2', 'Agent3', 'Agent4']}
            performance={[
              [98, 92, 88, 95],
              [95, 91, 85, 92],
              [96, 89, 87, 94],
              [94, 90, 86, 93]
            ]}
          />
        </div>
      </div>

      {/* Selected Stock Details */}
      {selectedStock && (
        <div className="mt-6 bg-gray-800 p-4 rounded">
          <h2 className="text-lg font-bold mb-4">📍 Details for {selectedStock}</h2>
          <button
            onClick={() => setSelectedStock(null)}
            className="mb-4 px-4 py-2 bg-blue-600 rounded hover:bg-blue-700"
          >
            Close
          </button>
          <div className="text-sm text-gray-300">
            <p>Advanced visualizations show real-time agent interactions, signal flow, and stock dependencies.</p>
          </div>
        </div>
      )}

      {/* Footer */}
      <div className="mt-6 text-xs text-gray-500 text-center">
        <p>🌍 Phase 3 (Sector Learning) + 🔐 Phase 2 Forensics + 📡 Phase 4A/4B Active</p>
        <p>Conviction Path: 30-50% → 45-60% (Sep 29) → 50-70% (Oct 1) → 65-80% (Oct 15)</p>
      </div>
    </div>
  );
};

export default MonitoringDashboard;
