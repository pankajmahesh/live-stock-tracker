-- 0002_domains.sql
-- Remaining tables from the SQLite database and the archived root copy, typed.
--
-- Mapping (old table -> where it lives now)
--   stocks, stocks_master ........ securities, price_quotes, fundamental_snapshots,
--                                  stock_analysis, validation fields on securities
--   price_history ................ prices_daily (archive copy: close only, open/high/low NULL)
--   nse_52w_analysis ............. price_ranges_52w, view v_52w_analysis
--   indicators ................... indicators_daily
--   earnings_data ................ earnings_events
--   nse_insider_trades ........... ownership_snapshots
--   block_deals .................. block_deals
--   analyst_ratings .............. analyst_ratings
--   conviction_history ........... conviction_snapshots (legacy component history)
--   stock_news ................... stock_news
--   workflow_health .............. workflow_runs
--   alerts ....................... alerts
--   data_quarantine .............. data_quarantine
--   agent_results ................ agent_results
--   agent_thoughts ............... agent_thoughts
--   continuous_thinking .......... continuous_thinking
--   debate_results ............... debate_results
--   entry_targets ................ entry_targets
--   surprise_candidates .......... surprise_candidates
--   sector_stats, sector_valuation sector_stats, sector_valuations
--   synthetic_insider_signals .... synthetic_insider_signals
--   tier2_activation ............. tier2_activations
--   tier2_monitoring_log ......... tier2_monitoring_checks
--   agent_predictions, agent_outcomes, feature_signals, feature_importance_log,
--   model_accuracy_log ........... 0001 (predictions, prediction_outcomes, feature_signals,
--                                  feature_importance_log, model_accuracy)
--
-- Units follow 0001: money in NUMERIC, _cr = INR crore, ratios as decimals,
-- *_pct columns hold 0-100.

-- =============================================================================
-- Market and technical
-- =============================================================================

CREATE VIEW v_latest_quote AS
SELECT DISTINCT ON (security_id) security_id, quoted_at, price, day_change_pct, source
FROM price_quotes
ORDER BY security_id, quoted_at DESC;

CREATE VIEW v_52w_analysis AS
SELECT
    r.security_id,
    s.symbol,
    s.company_name,
    q.price                                                    AS current_price,
    r.high_52w,
    r.low_52w,
    ROUND((r.high_52w - q.price) / r.high_52w * 100, 2)        AS pct_below_52w,
    ROUND((q.price - r.low_52w) / r.low_52w * 100, 2)          AS pct_from_low
FROM price_ranges_52w r
JOIN securities s ON s.id = r.security_id
JOIN v_latest_quote q ON q.security_id = r.security_id;

CREATE TABLE indicators_daily (
    security_id  BIGINT NOT NULL REFERENCES securities(id),
    trade_date   DATE NOT NULL,
    rsi          NUMERIC(8,4) CHECK (rsi BETWEEN 0 AND 100),
    macd_line    NUMERIC(14,4),
    macd_signal  NUMERIC(14,4),
    bb_upper     NUMERIC(14,4),
    bb_middle    NUMERIC(14,4),
    bb_lower     NUMERIC(14,4),
    sma20        NUMERIC(14,4),
    sma50        NUMERIC(14,4),
    ema12        NUMERIC(14,4),
    PRIMARY KEY (security_id, trade_date),
    CHECK (bb_upper IS NULL OR bb_lower IS NULL OR bb_upper >= bb_lower)
);

-- =============================================================================
-- Fundamentals, ownership, earnings, analysts, deals
-- =============================================================================

CREATE TABLE earnings_events (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id         BIGINT NOT NULL REFERENCES securities(id),
    earnings_date       DATE NOT NULL,
    eps_actual          NUMERIC(12,4),
    eps_forecast        NUMERIC(12,4),
    revenue_growth_yoy  NUMERIC(8,4) CHECK (revenue_growth_yoy BETWEEN -5 AND 5),
    source              TEXT NOT NULL,
    raw_payload_id      BIGINT REFERENCES raw_payloads(id),
    recorded_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (security_id, earnings_date, source)
);

CREATE TABLE ownership_snapshots (
    security_id          BIGINT NOT NULL REFERENCES securities(id),
    observed_at          TIMESTAMPTZ NOT NULL,
    promoter_holding_pct NUMERIC(6,3) CHECK (promoter_holding_pct BETWEEN 0 AND 100),
    pledge_pct           NUMERIC(6,3) CHECK (pledge_pct BETWEEN 0 AND 100),
    source               TEXT NOT NULL,
    PRIMARY KEY (security_id, observed_at)
);

CREATE TABLE block_deals (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id  BIGINT NOT NULL REFERENCES securities(id),
    deal_date    DATE NOT NULL,
    deal_type    TEXT NOT NULL,
    quantity     BIGINT CHECK (quantity > 0),
    price        NUMERIC(14,4) CHECK (price > 0),
    buyer_seller TEXT,
    source       TEXT,
    recorded_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE NULLS NOT DISTINCT (security_id, deal_date, deal_type, quantity, price, buyer_seller)
);

CREATE INDEX block_deals_security_date ON block_deals (security_id, deal_date DESC);

CREATE TABLE analyst_ratings (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id    BIGINT NOT NULL REFERENCES securities(id),
    analyst_firm   TEXT NOT NULL,
    rating         TEXT NOT NULL,
    target_price   NUMERIC(14,4) CHECK (target_price > 0),
    current_price  NUMERIC(14,4) CHECK (current_price > 0),
    upside_pct     NUMERIC(8,4),
    rated_on       DATE NOT NULL,
    recorded_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (security_id, analyst_firm, rated_on)
);

-- =============================================================================
-- News and agent output
-- =============================================================================

CREATE TABLE stock_news (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id      BIGINT NOT NULL REFERENCES securities(id),
    cycle_id         TEXT,
    title            TEXT NOT NULL,
    publisher        TEXT,
    relevance_score  NUMERIC(6,4),
    ranked_by        TEXT,
    article_date     DATE,
    observed_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX stock_news_security_time ON stock_news (security_id, observed_at DESC);

CREATE TABLE agent_results (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cycle_id     TEXT NOT NULL,
    security_id  BIGINT NOT NULL REFERENCES securities(id),
    agent_id     INTEGER,
    agent_name   TEXT NOT NULL,
    status       TEXT NOT NULL,
    result       JSONB NOT NULL,
    observed_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX agent_results_cycle ON agent_results (cycle_id, security_id);

CREATE TABLE agent_thoughts (
    id                     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id            BIGINT NOT NULL REFERENCES securities(id),
    observed_at            TIMESTAMPTZ NOT NULL,
    thinking_category      TEXT,
    observation            TEXT,
    reasoning              TEXT,
    action_taken           TEXT,
    impact_on_conviction   NUMERIC(8,4),
    confidence_in_thought  NUMERIC(4,3) CHECK (confidence_in_thought BETWEEN 0 AND 1),
    score_adjusted         BOOLEAN NOT NULL DEFAULT FALSE,
    adjustment_amount      NUMERIC(8,4),
    health_status          TEXT,
    anomaly_verified       BOOLEAN,
    verification_score     NUMERIC(4,3) CHECK (verification_score BETWEEN 0 AND 1)
);

CREATE INDEX agent_thoughts_security_time ON agent_thoughts (security_id, observed_at DESC);

CREATE TABLE continuous_thinking (
    id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id        BIGINT NOT NULL REFERENCES securities(id),
    observed_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    thinking_type      TEXT,
    observation        TEXT,
    reasoning          TEXT,
    confidence_delta   NUMERIC(8,4),
    insights           TEXT
);

CREATE TABLE debate_results (
    id                    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id           BIGINT NOT NULL REFERENCES securities(id),
    conviction_run_id     BIGINT REFERENCES conviction_runs(id),
    run_at                TIMESTAMPTZ NOT NULL DEFAULT now(),
    verdict               TEXT NOT NULL,
    conviction_score      NUMERIC(5,2) CHECK (conviction_score BETWEEN 0 AND 100),
    consensus_confidence  NUMERIC(5,2) CHECK (consensus_confidence BETWEEN 0 AND 100),
    bull_case             TEXT,
    bear_case             TEXT,
    key_risks             TEXT,
    key_opportunities     TEXT,
    full_debate           TEXT
);

CREATE INDEX debate_results_security_time ON debate_results (security_id, run_at DESC);

-- =============================================================================
-- Conviction history (legacy component scores, before conviction_runs)
-- =============================================================================

CREATE TABLE conviction_snapshots (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id     BIGINT NOT NULL REFERENCES securities(id),
    observed_at     TIMESTAMPTZ NOT NULL,
    conviction_score NUMERIC(5,2) CHECK (conviction_score BETWEEN 0 AND 100),
    technical_score NUMERIC(5,2),
    screening_score NUMERIC(5,2),
    dcf_score       NUMERIC(5,2),
    quality_score   NUMERIC(5,2),
    trend           TEXT CHECK (trend IN ('uptrend', 'downtrend', 'sideways')),
    source          TEXT NOT NULL DEFAULT 'legacy',
    UNIQUE (security_id, observed_at, source)
);

CREATE INDEX conviction_snapshots_security_time ON conviction_snapshots (security_id, observed_at DESC);

CREATE TABLE entry_targets (
    id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id        BIGINT NOT NULL REFERENCES securities(id),
    computed_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    entry_price        NUMERIC(14,4) CHECK (entry_price > 0),
    target_price       NUMERIC(14,4) CHECK (target_price > 0),
    stop_loss          NUMERIC(14,4) CHECK (stop_loss > 0),
    conviction_score   NUMERIC(5,2) CHECK (conviction_score BETWEEN 0 AND 100),
    volatility         NUMERIC(8,4) CHECK (volatility >= 0)
);

CREATE INDEX entry_targets_security_time ON entry_targets (security_id, computed_at DESC);

CREATE TABLE surprise_candidates (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id             BIGINT NOT NULL REFERENCES securities(id),
    observed_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    cmp                     NUMERIC(14,4) CHECK (cmp > 0),
    volume                  BIGINT CHECK (volume >= 0),
    surprise_score          NUMERIC(6,2),
    fundamentals_score      NUMERIC(6,2),
    growth_score            NUMERIC(6,2),
    diversification_score   NUMERIC(6,2),
    momentum_score          NUMERIC(6,2),
    market_cap_cr           NUMERIC(16,2),
    pe_ratio                NUMERIC(10,2),
    roe_pct                 NUMERIC(8,4),
    de_ratio                NUMERIC(10,4),
    research_insights       TEXT,
    bull_case               TEXT,
    bear_case               TEXT,
    entry_target            NUMERIC(14,4),
    exit_target             NUMERIC(14,4),
    stop_loss               NUMERIC(14,4),
    research_status         TEXT
);

-- =============================================================================
-- Sectors
-- =============================================================================

CREATE TABLE sector_stats (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sector          TEXT NOT NULL,
    computed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    median_pe       NUMERIC(10,2),
    median_pb       NUMERIC(10,2),
    median_roe_pct  NUMERIC(8,4),
    stock_count     INTEGER CHECK (stock_count >= 0)
);

CREATE TABLE sector_valuations (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id    BIGINT NOT NULL REFERENCES securities(id),
    sector         TEXT NOT NULL,
    computed_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    pe_ratio       NUMERIC(10,2),
    pb_ratio       NUMERIC(10,2),
    roe_pct        NUMERIC(8,4),
    market_cap_cr  NUMERIC(16,2)
);

-- =============================================================================
-- Operations, alerts, quarantine, monitoring
-- =============================================================================

CREATE TABLE workflow_runs (
    id                    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cycle_id              TEXT NOT NULL,
    security_id           BIGINT NOT NULL REFERENCES securities(id),
    status                TEXT NOT NULL,
    error                 TEXT,
    consecutive_failures  INTEGER NOT NULL DEFAULT 0 CHECK (consecutive_failures >= 0),
    observed_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (cycle_id, security_id)
);

CREATE INDEX workflow_runs_observed ON workflow_runs (observed_at DESC);

CREATE TABLE alerts (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id      BIGINT REFERENCES securities(id),
    alert_type       TEXT NOT NULL,
    conviction_score NUMERIC(5,2) CHECK (conviction_score BETWEEN 0 AND 100),
    threshold        NUMERIC(5,2) CHECK (threshold BETWEEN 0 AND 100),
    message          TEXT,
    telegram_sent    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX alerts_security_time ON alerts (security_id, created_at DESC);

-- Rejected payloads. Symbol kept as text: rejected rows may not match a known security.
CREATE TABLE data_quarantine (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol        TEXT NOT NULL,
    security_id   BIGINT REFERENCES securities(id),
    source        TEXT NOT NULL,
    reason        TEXT NOT NULL,
    payload       JSONB NOT NULL,
    fetched_at    TIMESTAMPTZ,
    quarantined_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE NULLS NOT DISTINCT (symbol, source, reason, fetched_at)
);

CREATE TABLE tier2_activations (
    id                          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    activated_at                TIMESTAMPTZ NOT NULL DEFAULT now(),
    phase                       TEXT NOT NULL,
    conviction_at_activation    NUMERIC(5,2),
    target_conviction           NUMERIC(5,2),
    monitoring_duration_hours   INTEGER CHECK (monitoring_duration_hours >= 0),
    alert_threshold             NUMERIC(5,2),
    enabled                     BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE tier2_monitoring_checks (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    checked_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    conviction_score NUMERIC(5,2),
    sample_count     INTEGER CHECK (sample_count >= 0),
    status           TEXT NOT NULL,
    alert_triggered  BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE synthetic_insider_signals (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id  BIGINT NOT NULL REFERENCES securities(id),
    adjustment   NUMERIC(8,4) NOT NULL,
    reason       TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
