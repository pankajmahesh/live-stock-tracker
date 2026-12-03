import { useEffect, useRef, useState } from 'react';
import { Network } from 'vis-network';
import { DataSet } from 'vis-data';

interface Connection {
  stock: string;
  type: string;
  weight: number;
}

// Core 15 conviction stocks - updated Oct 10 2026
const CORE_15_STOCKS = [
  'TATAMOTORS', 'MARUTI', 'RELIANCE', 'WIPRO', 'HCLTECH',
  'HEROMOTOCO', 'AXISBANK', 'NESTLEIND', 'ICICIBANK', 'ASIANPAINT',
  'BAJFINANCE', 'BHARTIARTL', 'TCS', 'SBIN', 'INFY'
];

export default function StockNetworkExplorer() {
  const containerRef = useRef<HTMLDivElement>(null);
  const networkRef = useRef<Network | null>(null);
  const [selectedStock, setSelectedStock] = useState('HCLTECH');
  const [loading, setLoading] = useState(false);
  const [connections, setConnections] = useState<any>(null);
  const [stocks, setStocks] = useState<string[]>(CORE_15_STOCKS);
  const [outgoingExpanded, setOutgoingExpanded] = useState(false);
  const [incomingExpanded, setIncomingExpanded] = useState(false);

  useEffect(() => {
    const fetchStocks = async () => {
      try {
        const res = await fetch('http://localhost:8000/api/stocks/master');
        const data = await res.json();
        if (data.stocks) {
          setStocks(data.stocks.map((s: any) => s.symbol).slice(0, 35));
        }
      } catch (err) {
        console.error('Failed to fetch stocks:', err);
      }
    };
    fetchStocks();
  }, []);

  useEffect(() => {
    fetchConnections(selectedStock);
  }, [selectedStock]);

  const fetchConnections = async (symbol: string) => {
    try {
      setLoading(true);
      setOutgoingExpanded(false);
      setIncomingExpanded(false);
      const res = await fetch(`http://localhost:8000/api/graph-viz/connections/${symbol}`);
      const data = await res.json();
      setConnections(data);
      renderGraph(symbol, data);
    } catch (err) {
      console.error('Failed to fetch connections:', err);
    } finally {
      setLoading(false);
    }
  };

  const getConnectionExplanation = (type: string): string => {
    const explanations: Record<string, string> = {
      'similar_pledge': 'Share similar shareholding patterns. If one faces pledging crisis, similar patterns elsewhere cascade.',
      'pledge_similarity': 'Share similar shareholding patterns. If one faces pledging crisis, similar patterns elsewhere cascade.',
      'forensics_similarity': 'Similar accounting/financial red flags. If one fails audit/disclosure, others with same patterns at risk.',
      'loss_causation': 'Historical loss correlation. When one declines, the other tends to decline as well.',
      'sector_correlation': 'Move together with sector. Sector downturn affects both equally.',
    };
    return explanations[type] || `Connected via ${type}`;
  };

  const renderGraph = (centerSymbol: string, data: any) => {
    if (!containerRef.current) return;

    if (containerRef.current) {
      containerRef.current.innerHTML = '';
    }

    if (networkRef.current) {
      try {
        networkRef.current.destroy();
      } catch (e) {
        console.log('Network already destroyed');
      }
      networkRef.current = null;
    }

    const nodeList = [
      {
        id: centerSymbol,
        label: centerSymbol,
        color: { background: '#667eea', border: '#5568d3', highlight: { background: '#667eea' } },
        size: 40,
        font: { size: 16, bold: { color: '#fff' } },
        borderWidth: 3,
        title: `${centerSymbol} (Center)`,
      },
    ];

    const edgeList: any[] = [];
    const seenStocks = new Set<string>();

    data.outgoing_connections?.forEach((conn: Connection) => {
      if (!seenStocks.has(conn.stock)) {
        seenStocks.add(conn.stock);
        nodeList.push({
          id: conn.stock,
          label: conn.stock,
          color: { background: '#ff6b6b', border: '#ee5a52', highlight: { background: '#ff6b6b' } },
          size: 25,
          font: { size: 12 },
          borderWidth: 2,
          title: `${conn.stock} (Outgoing)`,
        });

        edgeList.push({
          from: centerSymbol,
          to: conn.stock,
          label: `${(conn.weight * 100).toFixed(0)}%`,
          color: '#ff6b6b',
          width: Math.max(1, conn.weight * 3),
          title: `${conn.type}: ${(conn.weight * 100).toFixed(1)}% similarity`,
          arrows: 'to',
          smooth: { type: 'curvedCW', roundness: 0.2 },
        });
      }
    });

    data.incoming_connections?.forEach((conn: Connection) => {
      if (!seenStocks.has(conn.stock)) {
        seenStocks.add(conn.stock);
        nodeList.push({
          id: conn.stock,
          label: conn.stock,
          color: { background: '#4ecdc4', border: '#44a89e', highlight: { background: '#4ecdc4' } },
          size: 25,
          font: { size: 12 },
          borderWidth: 2,
          title: `${conn.stock} (Incoming)`,
        });

        edgeList.push({
          from: conn.stock,
          to: centerSymbol,
          label: `${(conn.weight * 100).toFixed(0)}%`,
          color: '#4ecdc4',
          width: Math.max(1, conn.weight * 3),
          title: `${conn.type}: ${(conn.weight * 100).toFixed(1)}% similarity`,
          arrows: 'to',
          smooth: { type: 'curvedCCW', roundness: 0.2 },
        });
      }
    });

    const nodes = new DataSet(nodeList);
    const edges = new DataSet(edgeList);

    const options = {
      physics: {
        enabled: true,
        stabilization: { iterations: 100 },
        barnesHut: {
          gravitationalConstant: -15000,
          centralGravity: 0.5,
          springLength: 150,
          springConstant: 0.08,
        },
      },
      interaction: {
        hover: true,
        navigationButtons: false,
        keyboard: false,
        zoomView: true,
        dragView: true,
        selectConnectedEdges: true,
      },
    };

    try {
      const network = new Network(
        containerRef.current,
        { nodes, edges },
        options
      );

      network.once('stabilizationIterationsDone', () => {
        network.setOptions({ physics: false });
        network.fit();
      });

      network.on('click', (params) => {
        if (params.nodes && params.nodes.length > 0) {
          const clickedStock = params.nodes[0];
          if (clickedStock && clickedStock !== centerSymbol) {
            setSelectedStock(clickedStock);
          }
        }
      });

      networkRef.current = network;
    } catch (err) {
      console.error('Failed to render graph:', err);
    }
  };

  useEffect(() => {
    return () => {
      if (networkRef.current) {
        try {
          networkRef.current.destroy();
        } catch (e) {
          console.log('Cleanup: Network already destroyed');
        }
      }
    };
  }, []);

  return (
    <div className="bg-white border rounded-lg p-6">
      <h2 className="text-2xl font-bold text-gray-900 mb-4">🔗 Stock Relationship Explorer (Single Stock)</h2>

      {/* Stock Selector */}
      <div className="mb-6">
        <label className="block text-sm font-semibold text-gray-700 mb-2">Select Stock:</label>
        <select
          value={selectedStock}
          onChange={(e) => setSelectedStock(e.target.value)}
          className="w-full md:w-64 px-4 py-2 border-2 border-gray-300 rounded-lg focus:outline-none focus:border-blue-500"
        >
          {stocks.map((stock) => (
            <option key={stock} value={stock}>
              {stock}
            </option>
          ))}
        </select>
      </div>

      {/* Stats */}
      {connections && (
        <div className="grid grid-cols-4 gap-4 mb-6">
          <div className="bg-blue-50 border border-blue-300 rounded p-3">
            <p className="text-xs text-blue-700 font-semibold">Outgoing Connections</p>
            <p className="text-2xl font-bold text-blue-600">{connections.outgoing_connections?.length || 0}</p>
            <p className="text-xs text-gray-600">Stocks this affects</p>
          </div>

          <div className="bg-cyan-50 border border-cyan-300 rounded p-3">
            <p className="text-xs text-cyan-700 font-semibold">Incoming Connections</p>
            <p className="text-2xl font-bold text-cyan-600">{connections.incoming_connections?.length || 0}</p>
            <p className="text-xs text-gray-600">Stocks affecting this</p>
          </div>

          <div className="bg-purple-50 border border-purple-300 rounded p-3">
            <p className="text-xs text-purple-700 font-semibold">Total Connections</p>
            <p className="text-2xl font-bold text-purple-600">{connections.total_connections || 0}</p>
            <p className="text-xs text-gray-600">Connected stocks</p>
          </div>

          <div className="bg-gray-50 border border-gray-300 rounded p-3">
            <p className="text-xs text-gray-700 font-semibold">Risk Profile</p>
            <p className="text-lg font-bold text-gray-600">
              {connections.data?.pledge ? `${(connections.data.pledge * 100).toFixed(1)}%` : 'N/A'}
            </p>
            <p className="text-xs text-gray-600">Pledge ratio</p>
          </div>
        </div>
      )}

      {/* Legend */}
      <div className="bg-gray-50 border rounded p-3 mb-4">
        <p className="text-xs font-semibold text-gray-700 mb-2">🎨 Legend:</p>
        <div className="grid grid-cols-3 gap-3 text-xs">
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded bg-gradient-to-br from-blue-400 to-blue-600 border-2 border-blue-700"></div>
            <span>Center Stock</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded bg-gradient-to-br from-red-400 to-red-600 border-2 border-red-700"></div>
            <span>Outgoing (affects)</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded bg-gradient-to-br from-cyan-400 to-cyan-600 border-2 border-cyan-700"></div>
            <span>Incoming (affected by)</span>
          </div>
        </div>
        <p className="text-xs text-gray-600 mt-2">Arrow thickness = connection strength | Labels = similarity % | Click any node to navigate</p>
      </div>

      {/* Instructions */}
      <div className="bg-blue-50 border border-blue-200 rounded p-3 mb-4">
        <p className="text-xs text-blue-800">
          💡 <strong>Interactive Graph:</strong> <br />
          🖱️ Click any node to select that stock | 🎯 Drag to rearrange | 🔍 Scroll to zoom | ↔️ Click+drag empty to pan | ⌛ Hover for details
        </p>
      </div>

      {/* Graph */}
      <div className="border rounded-lg bg-gray-50 overflow-hidden relative">
        <div ref={containerRef} style={{ height: '480px', width: '100%' }} />
        {loading && (
          <div className="absolute inset-0 bg-white/50 flex items-center justify-center">
            <div className="bg-white px-4 py-2 rounded-lg shadow">
              <p className="text-sm text-gray-600">⏳ Loading connections...</p>
            </div>
          </div>
        )}
      </div>

      {/* Impact Analysis */}
      {connections && (
        <div className="mt-6">
          <h3 className="text-lg font-bold text-gray-900 mb-4">💥 Stock Impact Analysis: {selectedStock}</h3>

          <div className="grid grid-cols-2 gap-6">
            {/* Outgoing Impact */}
            <div className="bg-gradient-to-br from-red-50 to-orange-50 border-2 border-red-300 rounded-lg p-4">
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                  <span className="text-2xl">📤</span>
                  <div>
                    <p className="font-bold text-red-900">Impact ON Others</p>
                    <p className="text-xs text-red-700">{selectedStock} affects {connections.outgoing_connections?.length || 0} stocks</p>
                  </div>
                </div>
                {(connections.outgoing_connections?.length || 0) > 5 && (
                  <button
                    onClick={() => setOutgoingExpanded(!outgoingExpanded)}
                    className="text-xs px-2 py-1 bg-red-200 text-red-700 rounded hover:bg-red-300 whitespace-nowrap"
                  >
                    {outgoingExpanded ? 'Less' : 'More'}
                  </button>
                )}
              </div>

              <div className="space-y-2">
                {connections.outgoing_connections?.length ? (
                  connections.outgoing_connections
                    .slice(0, outgoingExpanded ? undefined : 5)
                    .map((conn: Connection, idx: number) => (
                      <div key={idx} className="bg-white rounded p-2 border-l-4 border-red-500">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-red-700">{conn.stock}</span>
                          <span className="text-xs bg-red-200 text-red-800 px-2 py-1 rounded">
                            {(conn.weight * 100).toFixed(0)}% impact
                          </span>
                        </div>
                        <p className="text-xs text-gray-700 mt-1 font-semibold">
                          HOW: {getConnectionExplanation(conn.type)}
                        </p>
                        <p className="text-xs text-red-600 mt-1">
                          💥 If {selectedStock} declines → {conn.stock} likely declines too
                        </p>
                      </div>
                    ))
                ) : (
                  <p className="text-xs text-gray-500 text-center py-4">No outgoing impact detected</p>
                )}
                {!outgoingExpanded && (connections.outgoing_connections?.length || 0) > 5 && (
                  <p className="text-xs text-gray-500 text-center py-2 font-semibold">
                    +{(connections.outgoing_connections?.length || 0) - 5} more stocks
                  </p>
                )}
              </div>
            </div>

            {/* Incoming Impact */}
            <div className="bg-gradient-to-br from-cyan-50 to-blue-50 border-2 border-cyan-300 rounded-lg p-4">
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                  <span className="text-2xl">📥</span>
                  <div>
                    <p className="font-bold text-cyan-900">Impact FROM Others</p>
                    <p className="text-xs text-cyan-700">{connections.incoming_connections?.length || 0} stocks affect {selectedStock}</p>
                  </div>
                </div>
                {(connections.incoming_connections?.length || 0) > 5 && (
                  <button
                    onClick={() => setIncomingExpanded(!incomingExpanded)}
                    className="text-xs px-2 py-1 bg-cyan-200 text-cyan-700 rounded hover:bg-cyan-300 whitespace-nowrap"
                  >
                    {incomingExpanded ? 'Less' : 'More'}
                  </button>
                )}
              </div>

              <div className="space-y-2">
                {connections.incoming_connections?.length ? (
                  connections.incoming_connections
                    .slice(0, incomingExpanded ? undefined : 5)
                    .map((conn: Connection, idx: number) => (
                      <div key={idx} className="bg-white rounded p-2 border-l-4 border-cyan-500">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-cyan-700">{conn.stock}</span>
                          <span className="text-xs bg-cyan-200 text-cyan-800 px-2 py-1 rounded">
                            {(conn.weight * 100).toFixed(0)}% impact
                          </span>
                        </div>
                        <p className="text-xs text-gray-700 mt-1 font-semibold">
                          HOW: {getConnectionExplanation(conn.type)}
                        </p>
                        <p className="text-xs text-cyan-600 mt-1">
                          💥 If {conn.stock} declines → {selectedStock} likely declines too
                        </p>
                      </div>
                    ))
                ) : (
                  <p className="text-xs text-gray-500 text-center py-4">No incoming impact detected</p>
                )}
                {!incomingExpanded && (connections.incoming_connections?.length || 0) > 5 && (
                  <p className="text-xs text-gray-500 text-center py-2 font-semibold">
                    +{(connections.incoming_connections?.length || 0) - 5} more stocks
                  </p>
                )}
              </div>
            </div>
          </div>

          {/* Risk Summary */}
          <div className="mt-4 bg-gradient-to-r from-yellow-50 to-orange-50 border-2 border-yellow-300 rounded-lg p-4">
            <p className="font-bold text-yellow-900 mb-2">⚠️ Risk Summary for {selectedStock}</p>
            <div className="text-sm text-yellow-800 space-y-1">
              <p>
                <strong>Outgoing Risk:</strong> {connections.outgoing_connections?.length || 0} stocks depend on {selectedStock}'s health
              </p>
              <p>
                <strong>Incoming Risk:</strong> {selectedStock} depends on {connections.incoming_connections?.length || 0} other stocks
              </p>
              <p>
                <strong>Pledge Ratio:</strong> {connections.data?.pledge ? `${(connections.data.pledge * 100).toFixed(1)}%` : 'Unknown'}
              </p>
              <p className="text-xs text-yellow-700 mt-2">
                💡 Tip: High outgoing connections = systemic risk if this stock fails. High incoming connections = vulnerable to ecosystem shocks.
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
