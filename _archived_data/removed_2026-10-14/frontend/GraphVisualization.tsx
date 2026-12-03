import { useEffect, useRef, useState } from 'react';
import { Network } from 'vis-network';
import { DataSet } from 'vis-data';

interface Node {
  id: string;
  label: string;
  color: string;
  size: number;
  title: string;
  data: any;
}

interface Edge {
  from: string;
  to: string;
  label: string;
  color: { color: string };
  width: number;
  title: string;
  type: string;
}

interface GraphData {
  nodes: Node[];
  edges: Edge[];
  node_count: number;
  edge_count: number;
}

export default function GraphVisualization() {
  const containerRef = useRef<HTMLDivElement>(null);
  const networkRef = useRef<Network | null>(null);
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [loading, setLoading] = useState(true);
  const [stats, setStats] = useState<any>(null);

  useEffect(() => {
    fetchGraphData();
  }, []);

  const fetchGraphData = async () => {
    try {
      setLoading(true);
      const res = await fetch('http://localhost:8000/api/graph-viz/network');
      const data = await res.json();
      setGraphData(data);

      // Calculate stats
      if (data.nodes && data.edges) {
        const riskNodes = data.nodes.filter((n: any) => n.color === '#ff5252' || n.color === '#ffa726').length;
        const safeNodes = data.nodes.filter((n: any) => n.color === '#66bb6a').length;

        setStats({
          total_stocks: data.node_count,
          relationships: data.edge_count,
          at_risk: riskNodes,
          safe: safeNodes,
          enrichment_pct: Math.round((data.node_count / 35) * 100),
          pledge_edges: data.edges.filter((e: any) => e.type.includes('pledge')).length,
          forensics_edges: data.edges.filter((e: any) => e.type.includes('forensics')).length,
        });
      }
    } catch (err) {
      console.error('Failed to fetch graph data:', err);
    } finally {
      setLoading(false);
    }
  };

  // Render vis-network graph
  useEffect(() => {
    if (!graphData || !containerRef.current || networkRef.current) return;

    // Prepare nodes with better styling
    const nodes = new DataSet(
      graphData.nodes.map((node) => ({
        id: node.id,
        label: node.label,
        color: {
          background: node.color,
          border: node.color,
          highlight: { background: node.color, border: '#333' },
        },
        size: (node.size || 20) * 1.5,
        title: node.title,
        font: { size: 14, face: 'Arial', bold: { color: '#000' } },
        borderWidth: 2,
        physics: true,
      }))
    );

    // Prepare edges with better styling
    const edges = new DataSet(
      graphData.edges.map((edge) => ({
        from: edge.from,
        to: edge.to,
        label: edge.label,
        color: edge.color.color,
        width: edge.width || 1,
        title: edge.title,
        smooth: { type: 'continuous' },
        font: { size: 11, align: 'middle' },
        physics: true,
      }))
    );

    // Network options for better visualization
    const options = {
      physics: {
        enabled: true,
        stabilization: {
          iterations: 200,
        },
        barnesHut: {
          gravitationalConstant: -26000,
          centralGravity: 0.3,
          springLength: 200,
          springConstant: 0.05,
        },
      },
      interaction: {
        hover: true,
        navigationButtons: true,
        keyboard: true,
        zoomView: true,
        dragView: true,
      },
      layout: {
        randomSeed: 42,
      },
    };

    try {
      const network = new Network(
        containerRef.current,
        { nodes, edges },
        options
      );

      networkRef.current = network;

      // Handle physics stabilization
      network.once('stabilizationIterationsDone', () => {
        network.setOptions({ physics: false });
      });
    } catch (err) {
      console.error('Failed to render graph:', err);
    }

    return () => {
      if (networkRef.current) {
        networkRef.current.destroy();
        networkRef.current = null;
      }
    };
  }, [graphData]);

  if (loading) {
    return <div className="text-center text-gray-600 py-8">Loading graph visualization...</div>;
  }

  return (
    <div className="bg-white border rounded-lg p-6">
      <div className="mb-4">
        <h2 className="text-2xl font-bold text-gray-900 mb-4">🔗 Stock Relationship Network (Interactive)</h2>

        {/* Stats Grid */}
        <div className="grid grid-cols-4 gap-4 mb-6">
          <div className="bg-gradient-to-br from-blue-50 to-blue-100 border border-blue-300 rounded p-3">
            <p className="text-xs text-blue-700 font-semibold">Total Stocks</p>
            <p className="text-2xl font-bold text-blue-600">{stats?.total_stocks || 0}</p>
            <p className="text-xs text-gray-600">Tracked</p>
          </div>

          <div className="bg-gradient-to-br from-green-50 to-green-100 border border-green-300 rounded p-3">
            <p className="text-xs text-green-700 font-semibold">Safe Stocks</p>
            <p className="text-2xl font-bold text-green-600">{stats?.safe || 0}</p>
            <p className="text-xs text-gray-600">Low risk</p>
          </div>

          <div className="bg-gradient-to-br from-orange-50 to-orange-100 border border-orange-300 rounded p-3">
            <p className="text-xs text-orange-700 font-semibold">At Risk</p>
            <p className="text-2xl font-bold text-orange-600">{stats?.at_risk || 0}</p>
            <p className="text-xs text-gray-600">High pledge</p>
          </div>

          <div className="bg-gradient-to-br from-purple-50 to-purple-100 border border-purple-300 rounded p-3">
            <p className="text-xs text-purple-700 font-semibold">Enrichment</p>
            <p className="text-2xl font-bold text-purple-600">{stats?.enrichment_pct || 0}%</p>
            <p className="text-xs text-gray-600">Coverage</p>
          </div>
        </div>

        {/* Graph Legend */}
        <div className="bg-gray-50 border rounded p-3 mb-4">
          <p className="text-xs font-semibold text-gray-700 mb-2">🎨 Node & Edge Legend:</p>
          <div className="grid grid-cols-5 gap-3 text-xs">
            <div className="flex items-center gap-2">
              <div className="w-4 h-4 rounded-full bg-red-600"></div>
              <span>Killed (50%+ pledge)</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="w-4 h-4 rounded-full bg-orange-400"></div>
              <span>High pledge (40%+)</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="w-4 h-4 rounded-full bg-yellow-400"></div>
              <span>Medium pledge (30%+)</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="w-4 h-4 rounded-full bg-green-500"></div>
              <span>Safe (Low risk)</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="text-xs">🧭</div>
              <span>Drag/Zoom to interact</span>
            </div>
          </div>
        </div>

        {/* Instructions */}
        <div className="bg-blue-50 border border-blue-200 rounded p-3 mb-4">
          <p className="text-xs text-blue-800">
            💡 <strong>Interactive Graph:</strong> Hover over nodes to see details | Drag to rearrange | Scroll to zoom | Click+drag empty space to pan
          </p>
        </div>
      </div>

      {/* Graph Canvas */}
      <div className="border rounded-lg bg-gray-50 overflow-hidden">
        <div
          ref={containerRef}
          className="w-full"
          style={{ minHeight: '500px', height: '500px' }}
        />
      </div>

      {/* Relationship Info */}
      <div className="mt-4 grid grid-cols-4 gap-4">
        <div className="bg-blue-50 border border-blue-200 rounded p-3">
          <p className="text-xs text-blue-700 font-semibold">Total Relationships</p>
          <p className="text-2xl font-bold text-blue-600">{stats?.relationships || 0}</p>
          <p className="text-xs text-gray-600">Stock connections</p>
        </div>

        <div className="bg-orange-50 border border-orange-200 rounded p-3">
          <p className="text-xs text-orange-700 font-semibold">Pledge Edges</p>
          <p className="text-2xl font-bold text-orange-600">{stats?.pledge_edges || 0}</p>
          <p className="text-xs text-gray-600">High pledge links</p>
        </div>

        <div className="bg-purple-50 border border-purple-200 rounded p-3">
          <p className="text-xs text-purple-700 font-semibold">Forensics Edges</p>
          <p className="text-2xl font-bold text-purple-600">{stats?.forensics_edges || 0}</p>
          <p className="text-xs text-gray-600">Account correlations</p>
        </div>

        <div className="bg-cyan-50 border border-cyan-200 rounded p-3">
          <p className="text-xs text-cyan-700 font-semibold">Avg Connections</p>
          <p className="text-2xl font-bold text-cyan-600">
            {stats?.total_stocks ? Math.round((stats.relationships * 2) / stats.total_stocks) : 0}
          </p>
          <p className="text-xs text-gray-600">Per stock</p>
        </div>
      </div>

      {/* Enrichment Status */}
      <div className="mt-4 bg-gradient-to-r from-cyan-50 to-blue-50 border border-cyan-300 rounded-lg p-4">
        <div className="flex items-center justify-between mb-2">
          <p className="font-semibold text-gray-900">📈 Enrichment Progress</p>
          <span className="text-sm font-bold text-cyan-600">{stats?.enrichment_pct || 0}% Complete</span>
        </div>
        <div className="w-full bg-gray-300 rounded-full h-4 overflow-hidden">
          <div
            className="bg-gradient-to-r from-cyan-500 to-blue-600 h-full rounded-full transition-all"
            style={{ width: `${stats?.enrichment_pct || 0}%` }}
          />
        </div>
        <p className="text-xs text-gray-600 mt-2">
          ✅ {stats?.total_stocks || 0} stocks analyzed | Next batch: 9:30 AM | Graph dynamically updates with enrichment
        </p>
      </div>
    </div>
  );
}
