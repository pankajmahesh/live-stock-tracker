import React, { useState, useEffect } from 'react';
import axios from 'axios';
import './SurpriseMeWidget.css';

interface SurpriseStock {
  symbol: string;
  cmp: number;
  surprise_score: number;
  components: {
    fundamentals: number;
    growth: number;
    diversification: number;
    momentum: number;
  };
  insights: string;
  last_updated: string;
}

interface SurpriseMeResponse {
  stocks: SurpriseStock[];
  count: number;
  timestamp: string;
  filter_applied?: {
    excluded_portfolio: string[];
    min_score: number;
  };
}

export const SurpriseMeWidget: React.FC = () => {
  const [stocks, setStocks] = useState<SurpriseStock[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filterParams, setFilterParams] = useState({
    limit: 5,
    min_score: 65.0
  });

  const fetchSurpriseStocks = async () => {
    setLoading(true);
    setError(null);

    try {
      const response = await axios.get<SurpriseMeResponse>('/api/surprise-stocks', {
        params: filterParams,
        headers: {
          'Cache-Control': 'no-cache',
          'Pragma': 'no-cache',
          'If-Modified-Since': new Date(0).toUTCString()
        }
      });

      if (response.data.stocks.length === 0) {
        setError('No surprise stocks found matching current criteria. Try lowering min_score.');
        setStocks([]);
      } else {
        setStocks(response.data.stocks);
        setError(null);
      }
    } catch (err) {
      const errorMsg = err instanceof Error ? err.message : 'Failed to fetch surprise stocks';
      setError(errorMsg);
      setStocks([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    // Auto-fetch on component mount
    fetchSurpriseStocks();

    // Refresh every 5 minutes
    const interval = setInterval(fetchSurpriseStocks, 5 * 60 * 1000);
    return () => clearInterval(interval);
  }, [filterParams]);

  const getScoreColor = (score: number) => {
    if (score >= 75) return '#4caf50'; // Green - Strong
    if (score >= 65) return '#ff9800'; // Orange - Good
    if (score >= 50) return '#ff6f00'; // Dark Orange - Fair
    return '#f44336'; // Red - Weak
  };

  const getScoreLabel = (score: number) => {
    if (score >= 75) return 'STRONG';
    if (score >= 65) return 'GOOD';
    if (score >= 50) return 'FAIR';
    return 'WEAK';
  };

  return (
    <div className="surprise-me-widget">
      <div className="widget-header">
        <h2>🎯 Surprise Me</h2>
        <p>Hidden gems outside your current portfolio with strong fundamentals</p>
      </div>

      <div className="controls">
        <div className="control-group">
          <label>Limit (Top N):</label>
          <input
            type="number"
            min="1"
            max="20"
            value={filterParams.limit}
            onChange={(e) => setFilterParams({ ...filterParams, limit: parseInt(e.target.value) })}
          />
        </div>
        <div className="control-group">
          <label>Min Score:</label>
          <input
            type="number"
            min="0"
            max="100"
            step="5"
            value={filterParams.min_score}
            onChange={(e) => setFilterParams({ ...filterParams, min_score: parseFloat(e.target.value) })}
          />
        </div>
        <button onClick={fetchSurpriseStocks} disabled={loading} className="refresh-btn">
          {loading ? '🔄 Loading...' : '🔄 Refresh'}
        </button>
      </div>

      {error && (
        <div className="error-message">
          ⚠️ {error}
        </div>
      )}

      {stocks.length === 0 && !loading && !error && (
        <div className="empty-state">
          <p>🤔 No stocks match your criteria yet</p>
          <p>Research in progress. Check back in a few minutes.</p>
        </div>
      )}

      <div className="stocks-grid">
        {stocks.map((stock) => (
          <div key={stock.symbol} className="stock-card">
            <div className="card-header">
              <div className="symbol-section">
                <h3>{stock.symbol}</h3>
                <p className="cmp">₹{stock.cmp}</p>
              </div>
              <div className="score-badge" style={{ backgroundColor: getScoreColor(stock.surprise_score) }}>
                <span className="score-value">{stock.surprise_score.toFixed(1)}</span>
                <span className="score-label">{getScoreLabel(stock.surprise_score)}</span>
              </div>
            </div>

            <div className="components">
              <div className="component-item">
                <span className="label">Fundamentals</span>
                <div className="score-bar">
                  <div
                    className="score-fill"
                    style={{
                      width: `${stock.components.fundamentals}%`,
                      backgroundColor: '#2196f3'
                    }}
                  />
                </div>
                <span className="value">{stock.components.fundamentals.toFixed(1)}</span>
              </div>

              <div className="component-item">
                <span className="label">Growth</span>
                <div className="score-bar">
                  <div
                    className="score-fill"
                    style={{
                      width: `${stock.components.growth}%`,
                      backgroundColor: '#4caf50'
                    }}
                  />
                </div>
                <span className="value">{stock.components.growth.toFixed(1)}</span>
              </div>

              <div className="component-item">
                <span className="label">Diversification</span>
                <div className="score-bar">
                  <div
                    className="score-fill"
                    style={{
                      width: `${stock.components.diversification}%`,
                      backgroundColor: '#ff9800'
                    }}
                  />
                </div>
                <span className="value">{stock.components.diversification.toFixed(1)}</span>
              </div>

              <div className="component-item">
                <span className="label">Momentum</span>
                <div className="score-bar">
                  <div
                    className="score-fill"
                    style={{
                      width: `${stock.components.momentum}%`,
                      backgroundColor: '#f44336'
                    }}
                  />
                </div>
                <span className="value">{stock.components.momentum.toFixed(1)}</span>
              </div>
            </div>

            <div className="insights">
              <p>{stock.insights || 'Research in progress...'}</p>
            </div>

            <div className="card-footer">
              <small>Updated: {new Date(stock.last_updated).toLocaleString()}</small>
            </div>
          </div>
        ))}
      </div>

      <div className="info-section">
        <h4>💡 How It Works</h4>
        <ul>
          <li>Scans all 893 stocks in the universe</li>
          <li>Filters by volume ≥ 500,000 shares</li>
          <li>Scores using: Fundamentals (40%) + Growth (30%) + Diversification (20%) + Momentum (10%)</li>
          <li>Top candidates get Ollama research for deeper insights</li>
          <li>No stock shown if research incomplete (empty array)</li>
        </ul>
      </div>
    </div>
  );
};

export default SurpriseMeWidget;
