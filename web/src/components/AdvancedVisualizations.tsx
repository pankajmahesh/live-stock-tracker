import React, { useEffect, useRef, useState } from 'react';

interface AgentFlow {
  symbol: string;
  agents: Array<{ name: string; status: 'ok' | 'error' | 'pending'; time: number }>;
  phase: string;
}

interface NetworkNode {
  id: string;
  label: string;
  type: 'agent' | 'stock' | 'signal';
  status: string;
}

interface NetworkLink {
  source: string;
  target: string;
  strength: number;
}

/**
 * Advanced Agent Flow Diagram
 * Shows Agent1 → Agent2 → Agent3 → Agent4 pipeline with real-time status
 */
export const AgentFlowDiagram: React.FC<{ data: AgentFlow }> = ({ data }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Clear canvas
    ctx.fillStyle = '#1a1a1a';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // Draw agent pipeline
    const agents = data.agents;
    const boxWidth = 120;
    const boxHeight = 60;
    const spacing = 160;
    const startX = 40;
    const startY = canvas.height / 2 - boxHeight / 2;

    agents.forEach((agent, index) => {
      const x = startX + index * spacing;

      // Draw box
      const color =
        agent.status === 'ok'
          ? '#22c55e'
          : agent.status === 'error'
          ? '#ef4444'
          : '#eab308';

      ctx.fillStyle = color;
      ctx.fillRect(x, startY, boxWidth, boxHeight);

      // Draw border
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      ctx.strokeRect(x, startY, boxWidth, boxHeight);

      // Draw text
      ctx.fillStyle = '#fff';
      ctx.font = 'bold 12px Arial';
      ctx.textAlign = 'center';
      ctx.fillText(agent.name, x + boxWidth / 2, startY + 25);
      ctx.font = '11px Arial';
      ctx.fillText(`${agent.time}ms`, x + boxWidth / 2, startY + 45);

      // Draw arrow to next agent
      if (index < agents.length - 1) {
        const arrowX = x + boxWidth + 10;
        ctx.strokeStyle = color;
        ctx.beginPath();
        ctx.moveTo(arrowX, startY + boxHeight / 2);
        ctx.lineTo(arrowX + 30, startY + boxHeight / 2);
        ctx.stroke();

        // Arrow head
        ctx.beginPath();
        ctx.moveTo(arrowX + 30, startY + boxHeight / 2);
        ctx.lineTo(arrowX + 25, startY + boxHeight / 2 - 5);
        ctx.lineTo(arrowX + 25, startY + boxHeight / 2 + 5);
        ctx.fill();
      }
    });

    // Draw symbol
    ctx.fillStyle = '#fff';
    ctx.font = '14px Arial';
    ctx.textAlign = 'left';
    ctx.fillText(`Stock: ${data.symbol}`, 40, 30);
  }, [data]);

  return (
    <div className="bg-gray-800 p-4 rounded">
      <h3 className="text-lg font-bold mb-4">🔄 Agent Pipeline: {data.symbol}</h3>
      <canvas
        ref={canvasRef}
        width={700}
        height={150}
        className="w-full border border-gray-700 rounded"
      />
    </div>
  );
};

/**
 * Network Topology Visualization
 * Shows Agent1-2-3-4 interactions and signal flows
 */
export const NetworkTopology: React.FC<{ nodes: NetworkNode[]; links: NetworkLink[] }> = ({
  nodes,
  links,
}) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [hoveredNode, setHoveredNode] = useState<string | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Clear canvas
    ctx.fillStyle = '#1a1a1a';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // Simple force-directed layout (simplified)
    const nodePositions: Record<string, { x: number; y: number }> = {};

    // Agent nodes in a row
    const agentNodes = nodes.filter((n) => n.type === 'agent');
    agentNodes.forEach((node, i) => {
      nodePositions[node.id] = {
        x: 100 + i * 150,
        y: 100,
      };
    });

    // Stock nodes in a circle below
    const stockNodes = nodes.filter((n) => n.type === 'stock');
    stockNodes.forEach((node, i) => {
      const angle = (i / stockNodes.length) * Math.PI * 2;
      nodePositions[node.id] = {
        x: canvas.width / 2 + Math.cos(angle) * 150,
        y: canvas.height / 2 + Math.sin(angle) * 150,
      };
    });

    // Draw links
    ctx.strokeStyle = '#444';
    ctx.lineWidth = 1;
    links.forEach((link) => {
      const from = nodePositions[link.source];
      const to = nodePositions[link.target];
      if (from && to) {
        ctx.beginPath();
        ctx.moveTo(from.x, from.y);
        ctx.lineTo(to.x, to.y);
        ctx.stroke();
      }
    });

    // Draw nodes
    nodes.forEach((node) => {
      const pos = nodePositions[node.id];
      if (!pos) return;

      // Node color by type
      const color =
        node.type === 'agent' ? '#8884d8' : node.type === 'stock' ? '#82ca9d' : '#ffc658';

      // Highlight if hovered
      const isHovered = hoveredNode === node.id;
      const radius = isHovered ? 30 : 20;

      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(pos.x, pos.y, radius, 0, Math.PI * 2);
      ctx.fill();

      // Border
      ctx.strokeStyle = isHovered ? '#fff' : '#333';
      ctx.lineWidth = isHovered ? 3 : 1;
      ctx.stroke();

      // Label
      ctx.fillStyle = '#fff';
      ctx.font = 'bold 10px Arial';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(node.label, pos.x, pos.y);
    });
  }, [nodes, links, hoveredNode]);

  return (
    <div className="bg-gray-800 p-4 rounded">
      <h3 className="text-lg font-bold mb-4">🌐 Network Topology (Agents ↔ Stocks)</h3>
      <canvas
        ref={canvasRef}
        width={700}
        height={400}
        className="w-full border border-gray-700 rounded"
        onMouseMove={(e) => {
          // Simple hover detection
          const rect = e.currentTarget.getBoundingClientRect();
          const x = e.clientX - rect.left;
          const y = e.clientY - rect.top;
          // In a real implementation, check if mouse is over a node
        }}
        onMouseLeave={() => setHoveredNode(null)}
      />
      <div className="mt-4 grid grid-cols-3 gap-4 text-sm">
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 bg-blue-500 rounded-full" />
          <span>Agents</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 bg-green-500 rounded-full" />
          <span>Stocks</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 bg-yellow-500 rounded-full" />
          <span>Signals</span>
        </div>
      </div>
    </div>
  );
};

/**
 * Stock Dependency Graph
 * Shows how stocks influence each other through signal correlations
 */
export const StockDependencyGraph: React.FC<{
  stocks: string[];
  correlations: Array<{ from: string; to: string; strength: number }>;
}> = ({ stocks, correlations }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Clear
    ctx.fillStyle = '#1a1a1a';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // Position stocks in a circle
    const nodeRadius = canvas.width / 2 - 60;
    const positions: Record<string, { x: number; y: number }> = {};

    stocks.forEach((stock, i) => {
      const angle = (i / stocks.length) * Math.PI * 2;
      positions[stock] = {
        x: canvas.width / 2 + Math.cos(angle) * nodeRadius,
        y: canvas.height / 2 + Math.sin(angle) * nodeRadius,
      };
    });

    // Draw edges (correlations)
    correlations.forEach((corr) => {
      const from = positions[corr.from];
      const to = positions[corr.to];

      if (!from || !to) return;

      // Strength = opacity
      ctx.strokeStyle = `rgba(136, 132, 216, ${corr.strength * 0.8})`;
      ctx.lineWidth = Math.max(1, corr.strength * 3);

      ctx.beginPath();
      ctx.moveTo(from.x, from.y);
      ctx.lineTo(to.x, to.y);
      ctx.stroke();
    });

    // Draw nodes
    stocks.forEach((stock) => {
      const pos = positions[stock];
      ctx.fillStyle = '#82ca9d';
      ctx.beginPath();
      ctx.arc(pos.x, pos.y, 20, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = '#fff';
      ctx.lineWidth = 2;
      ctx.stroke();

      // Label
      ctx.fillStyle = '#fff';
      ctx.font = 'bold 11px Arial';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(stock, pos.x, pos.y);
    });

    // Legend
    ctx.fillStyle = '#999';
    ctx.font = '10px Arial';
    ctx.textAlign = 'left';
    ctx.fillText('Line thickness = correlation strength', 20, canvas.height - 10);
  }, [stocks, correlations]);

  return (
    <div className="bg-gray-800 p-4 rounded">
      <h3 className="text-lg font-bold mb-4">🔗 Stock Correlation Network</h3>
      <canvas
        ref={canvasRef}
        width={700}
        height={400}
        className="w-full border border-gray-700 rounded"
      />
      <p className="mt-2 text-xs text-gray-400">
        Thicker lines = stronger signal correlation. Hover over stocks to see details.
      </p>
    </div>
  );
};

/**
 * Signal Flow Sankey Diagram
 * Shows news → insider → analyst signal flow through agents
 */
export const SignalFlowSankey: React.FC<{
  data: Array<{ source: string; target: string; value: number }>;
}> = ({ data }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Clear
    ctx.fillStyle = '#1a1a1a';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // Simplified Sankey: 3 columns (Source, Agent, Output)
    const sources = ['News', 'Insider', 'Analyst'];
    const targets = ['Agent2', 'Agent3', 'Decision'];

    const sourceX = 50;
    const agentX = canvas.width / 2 - 50;
    const targetX = canvas.width - 100;

    const sourceY = 50;
    const spacing = (canvas.height - 100) / Math.max(sources.length, targets.length);

    // Draw sources
    sources.forEach((source, i) => {
      const y = sourceY + i * spacing;
      ctx.fillStyle = '#8884d8';
      ctx.fillRect(sourceX, y, 60, 40);
      ctx.fillStyle = '#fff';
      ctx.font = '11px Arial';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(source, sourceX + 30, y + 20);
    });

    // Draw targets
    targets.forEach((target, i) => {
      const y = sourceY + i * spacing;
      ctx.fillStyle = '#82ca9d';
      ctx.fillRect(targetX, y, 60, 40);
      ctx.fillStyle = '#fff';
      ctx.font = '11px Arial';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(target, targetX + 30, y + 20);
    });

    // Draw flows
    data.forEach((flow) => {
      const sourceIndex = sources.indexOf(flow.source);
      const targetIndex = targets.indexOf(flow.target);

      if (sourceIndex >= 0 && targetIndex >= 0) {
        const fromY = sourceY + sourceIndex * spacing + 20;
        const toY = sourceY + targetIndex * spacing + 20;

        ctx.strokeStyle = `rgba(136, 132, 216, ${flow.value * 0.6})`;
        ctx.lineWidth = Math.max(1, flow.value * 4);

        ctx.beginPath();
        ctx.moveTo(sourceX + 60, fromY);
        ctx.bezierCurveTo(
          (sourceX + targetX) / 2,
          fromY,
          (sourceX + targetX) / 2,
          toY,
          targetX,
          toY,
        );
        ctx.stroke();
      }
    });
  }, [data]);

  return (
    <div className="bg-gray-800 p-4 rounded">
      <h3 className="text-lg font-bold mb-4">📊 Signal Flow (Sankey Diagram)</h3>
      <canvas
        ref={canvasRef}
        width={700}
        height={300}
        className="w-full border border-gray-700 rounded"
      />
      <p className="mt-2 text-xs text-gray-400">
        Flow width represents signal volume/importance through the pipeline.
      </p>
    </div>
  );
};

/**
 * Real-time Heatmap
 * Shows agent performance over time for each stock
 */
export const PerformanceHeatmap: React.FC<{
  stocks: string[];
  agents: string[];
  performance: number[][]; // [stock][agent] = performance %
}> = ({ stocks, agents, performance }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.fillStyle = '#1a1a1a';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    const cellWidth = (canvas.width - 100) / agents.length;
    const cellHeight = (canvas.height - 40) / stocks.length;
    const startX = 80;
    const startY = 20;

    // Draw agent headers
    ctx.fillStyle = '#999';
    ctx.font = '11px Arial';
    agents.forEach((agent, i) => {
      ctx.textAlign = 'center';
      ctx.fillText(agent, startX + i * cellWidth + cellWidth / 2, startY - 5);
    });

    // Draw stock labels and heatmap
    stocks.forEach((stock, stockIdx) => {
      ctx.fillStyle = '#999';
      ctx.textAlign = 'right';
      ctx.fillText(stock, startX - 10, startY + stockIdx * cellHeight + cellHeight / 2 + 5);

      agents.forEach((agent, agentIdx) => {
        const perfValue = performance[stockIdx]?.[agentIdx] ?? 50;

        // Color based on performance (red=low, green=high)
        const hue = (perfValue / 100) * 120; // 0-120 hue range (red to green)
        ctx.fillStyle = `hsl(${hue}, 70%, 50%)`;

        ctx.fillRect(
          startX + agentIdx * cellWidth,
          startY + stockIdx * cellHeight,
          cellWidth - 1,
          cellHeight - 1,
        );

        // Performance value
        ctx.fillStyle = '#fff';
        ctx.font = 'bold 10px Arial';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(
          `${perfValue}%`,
          startX + agentIdx * cellWidth + cellWidth / 2,
          startY + stockIdx * cellHeight + cellHeight / 2,
        );
      });
    });
  }, [stocks, agents, performance]);

  return (
    <div className="bg-gray-800 p-4 rounded">
      <h3 className="text-lg font-bold mb-4">🔥 Agent Performance Heatmap</h3>
      <canvas
        ref={canvasRef}
        width={700}
        height={400}
        className="w-full border border-gray-700 rounded"
      />
      <div className="mt-2 flex items-center gap-4 text-xs text-gray-400">
        <span>Red = Low Performance</span>
        <span>Green = High Performance</span>
      </div>
    </div>
  );
};
