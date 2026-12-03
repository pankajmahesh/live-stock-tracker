import React, { useState, useEffect } from 'react';
import { useFreshData } from '../hooks/useFreshData';

interface DebateResult {
  symbol: string;
  verdict: string;
  conviction_score: number;
  consensus_confidence: number;
  bull_case: string;
  bear_case: string;
  key_risks: string[];
  key_opportunities: string[];
}

interface PriceForecast {
  symbol: string;
  predicted_prices: number[];
  trend: string;
  confidence_interval: [number, number];
  volatility_forecast: number;
}

interface ThinkingRecord {
  symbol: string;
  thinking_type: string;
  observation: string;
  reasoning: string;
  confidence_delta: number;
  new_insights: string[];
  timestamp: string;
}

interface AgentAnalysis {
  symbol: string;
  debate: DebateResult;
  forecast: PriceForecast;
  thinking: ThinkingRecord[];
  anomalies_detected: number;
  last_updated: string;
}

const AgenticDashboard: React.FC<{ symbol?: string }> = ({ symbol = 'ICICIBANK' }) => {
  const [activeTab, setActiveTab] = useState<'debate' | 'forecast' | 'thinking' | 'earnings'>('debate');
  const [selectedStock, setSelectedStock] = useState(symbol);

  // Fetch debate results
  const { data: debateData, loading: debateLoading } = useFreshData<DebateResult>(
    `http://localhost:8000/api/debate/${selectedStock}`,
    {},
    [selectedStock]
  );

  // Fetch price forecast
  const { data: forecastData, loading: forecastLoading } = useFreshData<PriceForecast>(
    `http://localhost:8000/api/forecast/${selectedStock}?days=5`,
    {},
    [selectedStock]
  );

  // Fetch continuous thinking records
  const { data: thinkingData, loading: thinkingLoading } = useFreshData<ThinkingRecord[]>(
    `http://localhost:8000/api/agent/thinking/${selectedStock}?limit=20`,
    {},
    [selectedStock]
  );

  return (
    <div className="agentic-dashboard">
      <style>{`
        .agentic-dashboard {
          display: flex;
          flex-direction: column;
          gap: 20px;
          padding: 20px;
          background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
          color: #e2e8f0;
          min-height: 100vh;
          font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        }

        .agent-header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          padding: 20px;
          background: rgba(30, 41, 59, 0.8);
          border: 2px solid #475569;
          border-radius: 12px;
          backdrop-filter: blur(10px);
        }

        .agent-title {
          font-size: 28px;
          font-weight: 700;
          background: linear-gradient(90deg, #60a5fa, #a78bfa);
          -webkit-background-clip: text;
          -webkit-text-fill-color: transparent;
          display: flex;
          align-items: center;
          gap: 10px;
        }

        .stock-selector {
          display: flex;
          gap: 10px;
          align-items: center;
        }

        .stock-input {
          padding: 10px 15px;
          background: rgba(15, 23, 42, 0.8);
          border: 2px solid #475569;
          border-radius: 8px;
          color: #e2e8f0;
          font-size: 14px;
        }

        .tabs {
          display: flex;
          gap: 10px;
          background: rgba(30, 41, 59, 0.8);
          padding: 10px;
          border-radius: 12px;
          border: 2px solid #475569;
        }

        .tab {
          padding: 10px 20px;
          background: transparent;
          border: 2px solid transparent;
          border-radius: 8px;
          color: #cbd5e1;
          cursor: pointer;
          transition: all 0.3s ease;
          font-weight: 600;
        }

        .tab.active {
          background: linear-gradient(90deg, #60a5fa, #a78bfa);
          color: #0f172a;
          border-color: #a78bfa;
        }

        .tab:hover {
          border-color: #60a5fa;
          color: #60a5fa;
        }

        .content-area {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 20px;
        }

        @media (max-width: 1400px) {
          .content-area {
            grid-template-columns: 1fr;
          }
        }

        .card {
          background: rgba(30, 41, 59, 0.8);
          border: 2px solid #475569;
          border-radius: 12px;
          padding: 20px;
          backdrop-filter: blur(10px);
          transition: all 0.3s ease;
        }

        .card:hover {
          border-color: #60a5fa;
          box-shadow: 0 0 20px rgba(96, 165, 250, 0.2);
        }

        .card-title {
          font-size: 18px;
          font-weight: 700;
          margin-bottom: 15px;
          color: #60a5fa;
          display: flex;
          align-items: center;
          gap: 10px;
        }

        .verdict-badge {
          display: inline-block;
          padding: 8px 16px;
          border-radius: 20px;
          font-weight: 700;
          font-size: 14px;
        }

        .verdict-buy {
          background: rgba(34, 197, 94, 0.2);
          color: #4ade80;
          border: 2px solid #4ade80;
        }

        .verdict-sell {
          background: rgba(239, 68, 68, 0.2);
          color: #f87171;
          border: 2px solid #f87171;
        }

        .verdict-hold {
          background: rgba(251, 146, 60, 0.2);
          color: #fb923c;
          border: 2px solid #fb923c;
        }

        .debate-section {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 15px;
        }

        .case-box {
          background: rgba(15, 23, 42, 0.8);
          border: 2px solid #475569;
          border-radius: 8px;
          padding: 15px;
          font-size: 13px;
          line-height: 1.6;
        }

        .bull-case {
          border-left: 4px solid #4ade80;
        }

        .bear-case {
          border-left: 4px solid #f87171;
        }

        .case-header {
          font-weight: 700;
          margin-bottom: 10px;
          font-size: 14px;
        }

        .forecast-chart {
          display: flex;
          align-items: flex-end;
          gap: 5px;
          height: 150px;
          margin-top: 15px;
        }

        .forecast-bar {
          flex: 1;
          background: linear-gradient(180deg, #60a5fa, #3b82f6);
          border-radius: 4px 4px 0 0;
          display: flex;
          align-items: flex-end;
          justify-content: center;
          color: #0f172a;
          font-size: 11px;
          font-weight: 700;
          padding: 5px 0;
        }

        .thinking-item {
          background: rgba(15, 23, 42, 0.8);
          border-left: 4px solid #a78bfa;
          padding: 12px;
          border-radius: 4px;
          margin-bottom: 10px;
          font-size: 12px;
        }

        .thinking-type {
          font-weight: 700;
          color: #a78bfa;
          font-size: 11px;
          text-transform: uppercase;
          margin-bottom: 5px;
        }

        .thinking-observation {
          color: #cbd5e1;
          margin-bottom: 5px;
        }

        .thinking-insight {
          color: #60a5fa;
          font-style: italic;
          font-size: 11px;
        }

        .confidence-bar {
          display: flex;
          gap: 5px;
          margin-top: 10px;
        }

        .confidence-fill {
          height: 6px;
          border-radius: 3px;
          background: linear-gradient(90deg, #60a5fa, #a78bfa);
        }

        .metrics {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
          gap: 10px;
          margin-top: 15px;
        }

        .metric {
          background: rgba(15, 23, 42, 0.8);
          border: 2px solid #475569;
          border-radius: 8px;
          padding: 12px;
          text-align: center;
        }

        .metric-label {
          font-size: 11px;
          color: #94a3b8;
          text-transform: uppercase;
          font-weight: 600;
          margin-bottom: 5px;
        }

        .metric-value {
          font-size: 20px;
          font-weight: 700;
          color: #60a5fa;
        }

        .loading {
          text-align: center;
          padding: 20px;
          color: #94a3b8;
        }

        .opportunity-risk-list {
          list-style: none;
          margin-top: 10px;
        }

        .opportunity-risk-item {
          padding: 8px;
          margin-bottom: 8px;
          background: rgba(15, 23, 42, 0.8);
          border-radius: 4px;
          font-size: 12px;
          border-left: 3px solid;
        }

        .opportunity {
          border-left-color: #4ade80;
          color: #86efac;
        }

        .risk {
          border-left-color: #f87171;
          color: #fca5a5;
        }
      `}</style>

      {/* Header */}
      <div className="agent-header">
        <div className="agent-title">
          🤖 Agentic Research Dashboard
        </div>
        <div className="stock-selector">
          <input
            className="stock-input"
            type="text"
            value={selectedStock}
            onChange={(e) => setSelectedStock(e.target.value.toUpperCase())}
            placeholder="Enter symbol..."
          />
        </div>
      </div>

      {/* Tabs */}
      <div className="tabs">
        <button
          className={`tab ${activeTab === 'debate' ? 'active' : ''}`}
          onClick={() => setActiveTab('debate')}
        >
          ⚖️ Debate & Verdict
        </button>
        <button
          className={`tab ${activeTab === 'forecast' ? 'active' : ''}`}
          onClick={() => setActiveTab('forecast')}
        >
          📊 Price Forecast
        </button>
        <button
          className={`tab ${activeTab === 'thinking' ? 'active' : ''}`}
          onClick={() => setActiveTab('thinking')}
        >
          🧠 Agent Thinking
        </button>
        <button
          className={`tab ${activeTab === 'earnings' ? 'active' : ''}`}
          onClick={() => setActiveTab('earnings')}
        >
          📞 Earnings Calls
        </button>
      </div>

      {/* Content Area */}
      <div className="content-area">
        {/* Debate Tab */}
        {activeTab === 'debate' && (
          <>
            <div className="card">
              <div className="card-title">🎯 Agent Consensus Verdict</div>
              {debateLoading ? (
                <div className="loading">Loading debate analysis...</div>
              ) : debateData ? (
                <>
                  <div>
                    <span className={`verdict-badge verdict-${debateData.verdict.toLowerCase()}`}>
                      {debateData.verdict}
                    </span>
                    <div style={{ marginTop: '15px', fontSize: '14px' }}>
                      <strong>Conviction:</strong> {debateData.conviction_score.toFixed(1)}%
                    </div>
                    <div style={{ fontSize: '14px', marginTop: '5px' }}>
                      <strong>Consensus Confidence:</strong> {debateData.consensus_confidence.toFixed(0)}%
                    </div>
                    <div className="confidence-bar" style={{ marginTop: '10px' }}>
                      <div
                        className="confidence-fill"
                        style={{
                          width: `${debateData.consensus_confidence}%`,
                          minWidth: '2px',
                        }}
                      />
                    </div>
                  </div>
                </>
              ) : (
                <div className="loading">No data available</div>
              )}
            </div>

            <div className="card">
              <div className="card-title">📈 Key Opportunities & Risks</div>
              {debateData ? (
                <>
                  <div style={{ marginBottom: '15px' }}>
                    <strong style={{ color: '#4ade80' }}>Opportunities:</strong>
                    <ul className="opportunity-risk-list">
                      {debateData.key_opportunities.map((opp, idx) => (
                        <li key={idx} className="opportunity-risk-item opportunity">
                          ✅ {opp}
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <strong style={{ color: '#f87171' }}>Risks:</strong>
                    <ul className="opportunity-risk-list">
                      {debateData.key_risks.map((risk, idx) => (
                        <li key={idx} className="opportunity-risk-item risk">
                          ⚠️ {risk}
                        </li>
                      ))}
                    </ul>
                  </div>
                </>
              ) : (
                <div className="loading">No opportunities/risks identified</div>
              )}
            </div>

            {debateData && (
              <>
                <div className="card">
                  <div className="card-title">🟢 Bull Researcher Case</div>
                  <div className="case-box bull-case">
                    <div className="case-header">Why Buy This Stock</div>
                    {debateData.bull_case}
                  </div>
                </div>

                <div className="card">
                  <div className="card-title">🔴 Bear Researcher Case</div>
                  <div className="case-box bear-case">
                    <div className="case-header">Why Avoid This Stock</div>
                    {debateData.bear_case}
                  </div>
                </div>
              </>
            )}
          </>
        )}

        {/* Forecast Tab */}
        {activeTab === 'forecast' && (
          <>
            <div className="card">
              <div className="card-title">📊 5-Day Price Forecast</div>
              {forecastLoading ? (
                <div className="loading">Loading forecast...</div>
              ) : forecastData ? (
                <>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '15px' }}>
                    <div>
                      <div style={{ fontSize: '12px', color: '#94a3b8' }}>Trend</div>
                      <div style={{ fontSize: '18px', fontWeight: '700', color: '#60a5fa', marginTop: '5px' }}>
                        {forecastData.trend.toUpperCase()}
                      </div>
                    </div>
                    <div>
                      <div style={{ fontSize: '12px', color: '#94a3b8' }}>Volatility</div>
                      <div style={{ fontSize: '18px', fontWeight: '700', color: '#a78bfa', marginTop: '5px' }}>
                        {forecastData.volatility_forecast.toFixed(2)}%
                      </div>
                    </div>
                  </div>

                  <div className="forecast-chart">
                    {forecastData.predicted_prices.slice(0, 5).map((price, idx) => {
                      const minPrice = Math.min(...forecastData.predicted_prices);
                      const maxPrice = Math.max(...forecastData.predicted_prices);
                      const height = ((price - minPrice) / (maxPrice - minPrice)) * 100;
                      return (
                        <div
                          key={idx}
                          className="forecast-bar"
                          style={{ height: `${Math.max(20, height)}%` }}
                          title={`Day ${idx + 1}: ${price.toFixed(2)}`}
                        >
                          {price.toFixed(0)}
                        </div>
                      );
                    })}
                  </div>

                  <div style={{ marginTop: '15px', fontSize: '12px' }}>
                    <strong>Confidence Interval:</strong> ${forecastData.confidence_interval[0].toFixed(2)} - ${forecastData.confidence_interval[1].toFixed(2)}
                  </div>
                </>
              ) : (
                <div className="loading">No forecast available</div>
              )}
            </div>
          </>
        )}

        {/* Thinking Tab */}
        {activeTab === 'thinking' && (
          <div className="card" style={{ gridColumn: '1 / -1' }}>
            <div className="card-title">🧠 Agent Autonomous Thinking</div>
            {thinkingLoading ? (
              <div className="loading">Loading agent thoughts...</div>
            ) : thinkingData && thinkingData.length > 0 ? (
              <div>
                {thinkingData.map((thought, idx) => (
                  <div key={idx} className="thinking-item">
                    <div className="thinking-type">{thought.thinking_type}</div>
                    <div className="thinking-observation">{thought.observation}</div>
                    <div className="thinking-insight">
                      💡 {thought.new_insights.join(' • ')}
                    </div>
                    <div style={{ marginTop: '8px', fontSize: '11px', color: '#64748b' }}>
                      Confidence Δ: {thought.confidence_delta > 0 ? '+' : ''}{thought.confidence_delta}%
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="loading">No thinking records available</div>
            )}
          </div>
        )}

        {/* Earnings Tab */}
        {activeTab === 'earnings' && (
          <div className="card" style={{ gridColumn: '1 / -1' }}>
            <div className="card-title">📞 Latest Earnings Call Information</div>
            <div style={{ padding: '20px', textAlign: 'center', color: '#94a3b8' }}>
              <div style={{ fontSize: '14px', marginBottom: '10px' }}>
                🔄 Fetching latest earnings call data...
              </div>
              <div style={{ fontSize: '12px' }}>
                Coming soon: Automatic earnings call transcripts, key metrics, and agent analysis
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default AgenticDashboard;
