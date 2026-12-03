-- Portfolio Tracker PostgreSQL Schema
CREATE TABLE conviction_history (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    conviction_score FLOAT,
    technical_score FLOAT,
    screening_score FLOAT,
    dcf_score FLOAT,
    quality_score FLOAT,
    trend VARCHAR(50),
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_conviction_symbol ON conviction_history(symbol);
CREATE INDEX idx_conviction_timestamp ON conviction_history(timestamp);

CREATE TABLE stocks_master (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) UNIQUE NOT NULL,
    company_name TEXT,
    current_price FLOAT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE nse_52w_analysis (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) UNIQUE NOT NULL,
    name TEXT,
    current_price FLOAT,
    high_52w FLOAT,
    low_52w FLOAT,
    pct_below_52w FLOAT,
    pct_from_low FLOAT,
    pe FLOAT,
    market_cap FLOAT,
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_nse_52w_symbol ON nse_52w_analysis(symbol);
CREATE INDEX idx_nse_52w_pct ON nse_52w_analysis(pct_below_52w DESC);

CREATE TABLE agent_predictions (
    id SERIAL PRIMARY KEY,
    cycle_id VARCHAR(50),
    symbol VARCHAR(20),
    predicted_direction VARCHAR(20),
    conviction_score FLOAT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE agent_outcomes (
    id SERIAL PRIMARY KEY,
    prediction_id INTEGER REFERENCES agent_predictions(id),
    symbol VARCHAR(20),
    price_at_close FLOAT,
    price_change_pct FLOAT
);

CREATE TABLE model_accuracy_log (
    id SERIAL PRIMARY KEY,
    model_name VARCHAR(50),
    symbol VARCHAR(20),
    directional_accuracy FLOAT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE feature_signals (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20),
    date DATE,
    news_sentiment FLOAT,
    price_change_pct FLOAT
);

CREATE TABLE feature_importance_log (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20),
    news_importance_score FLOAT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
