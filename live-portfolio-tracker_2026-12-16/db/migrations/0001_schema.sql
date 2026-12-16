-- 0001_schema.sql
-- Portfolio tracker, PostgreSQL 16. Initial platinum schema.
--
-- Conventions
--   * Keys: BIGINT identity. Natural keys (symbol) are UNIQUE.
--   * Time: TIMESTAMPTZ, stored in UTC. Dates for market/as-of values.
--   * Money: NUMERIC, never FLOAT. _cr suffix = INR crore (10^7 INR).
--   * Ratios: stored as decimal fractions. 0.15 means 15%. Percent columns
--     are named *_pct and hold 0-100. Debt to equity is a ratio, not a percent.
--   * Missing data is NULL, never a default. A failed or missing input is
--     recorded (status / missing_inputs / error), not filled with a neutral 50.
--   * Every value the app shows is traceable to a raw payload or a run.

-- =============================================================================
-- 1. Reference data
-- =============================================================================

CREATE TABLE securities (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol        TEXT NOT NULL UNIQUE CHECK (symbol = upper(symbol)),
    yahoo_ticker  TEXT UNIQUE,
    company_name  TEXT,
    sector        TEXT,
    industry      TEXT,
    -- Banks and NBFCs use different quality metrics (ROE, P/B, not FCF or D/E)
    segment       TEXT NOT NULL DEFAULT 'corporate'
                  CHECK (segment IN ('corporate', 'bank_nbfc', 'other')),
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    validation_status TEXT CHECK (validation_status IN ('accepted', 'quarantined', 'pending')),
    validated_at  TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Named watchlists. Replaces the hardcoded lists in backend.py and the UI.
CREATE TABLE universe_lists (
    list_code    TEXT PRIMARY KEY,
    description  TEXT NOT NULL
);

CREATE TABLE universe_members (
    list_code      TEXT NOT NULL REFERENCES universe_lists(list_code),
    security_id    BIGINT NOT NULL REFERENCES securities(id),
    effective_from DATE NOT NULL DEFAULT CURRENT_DATE,
    effective_to   DATE,
    PRIMARY KEY (list_code, security_id, effective_from),
    CHECK (effective_to IS NULL OR effective_to > effective_from)
);

-- At most one open membership per stock per list
CREATE UNIQUE INDEX universe_members_one_open
    ON universe_members (list_code, security_id)
    WHERE effective_to IS NULL;

-- =============================================================================
-- 2. Ingestion lineage (every external value traces back here)
-- =============================================================================

CREATE TABLE ingest_runs (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source         TEXT NOT NULL,
    started_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at    TIMESTAMPTZ,
    status         TEXT NOT NULL DEFAULT 'running'
                   CHECK (status IN ('running', 'ok', 'partial', 'failed')),
    rows_received  INTEGER NOT NULL DEFAULT 0 CHECK (rows_received >= 0),
    rows_accepted  INTEGER NOT NULL DEFAULT 0 CHECK (rows_accepted >= 0),
    error          TEXT,
    CHECK (rows_accepted <= rows_received),
    CHECK (finished_at IS NULL OR finished_at >= started_at)
);

-- The exact payload each value came from. Immutable once written.
CREATE TABLE raw_payloads (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ingest_run_id   BIGINT NOT NULL REFERENCES ingest_runs(id),
    security_id     BIGINT REFERENCES securities(id),
    source          TEXT NOT NULL,
    fetched_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    payload         JSONB NOT NULL,
    payload_sha256  CHAR(64) NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$')
);

CREATE INDEX raw_payloads_security_fetched
    ON raw_payloads (security_id, source, fetched_at DESC);

-- =============================================================================
-- 3. Market data
-- =============================================================================

-- End-of-day bars. Partition by trade_date year once history is large.
CREATE TABLE prices_daily (
    security_id  BIGINT NOT NULL REFERENCES securities(id),
    trade_date   DATE NOT NULL,
    open_price   NUMERIC(14,4) CHECK (open_price > 0),
    high_price   NUMERIC(14,4) CHECK (high_price > 0),
    low_price    NUMERIC(14,4) CHECK (low_price > 0),
    close_price  NUMERIC(14,4) NOT NULL CHECK (close_price > 0),
    volume       BIGINT CHECK (volume >= 0),
    source       TEXT NOT NULL,
    PRIMARY KEY (security_id, trade_date),
    CHECK (high_price IS NULL OR low_price IS NULL OR high_price >= low_price)
);

-- Intraday / latest quotes. Keep the history; the "current" price is the latest row.
CREATE TABLE price_quotes (
    security_id     BIGINT NOT NULL REFERENCES securities(id),
    quoted_at       TIMESTAMPTZ NOT NULL,
    price           NUMERIC(14,4) NOT NULL CHECK (price > 0),
    day_change_pct  NUMERIC(8,4),
    volume          BIGINT CHECK (volume >= 0),
    source          TEXT NOT NULL,
    PRIMARY KEY (security_id, quoted_at)
);

-- 52-week range, one row per stock, overwritten on each refresh
CREATE TABLE price_ranges_52w (
    security_id  BIGINT PRIMARY KEY REFERENCES securities(id),
    high_52w     NUMERIC(14,4) NOT NULL CHECK (high_52w > 0),
    low_52w      NUMERIC(14,4) NOT NULL CHECK (low_52w > 0),
    as_of        DATE NOT NULL,
    source       TEXT NOT NULL,
    CHECK (high_52w >= low_52w)
);

-- =============================================================================
-- 4. Fundamentals (one row per stock, source and as-of date)
-- =============================================================================

CREATE TABLE fundamental_snapshots (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id         BIGINT NOT NULL REFERENCES securities(id),
    as_of_date          DATE NOT NULL,
    source              TEXT NOT NULL,
    raw_payload_id      BIGINT REFERENCES raw_payloads(id),
    market_cap_cr       NUMERIC(16,2) CHECK (market_cap_cr > 0),
    pe_ratio            NUMERIC(10,2),
    pb_ratio            NUMERIC(10,2),
    eps_inr             NUMERIC(12,4),
    revenue_cr          NUMERIC(16,2),
    operating_cf_cr     NUMERIC(16,2),
    fcf_cr              NUMERIC(16,2),
    total_debt_cr       NUMERIC(16,2) CHECK (total_debt_cr >= 0),
    total_cash_cr       NUMERIC(16,2) CHECK (total_cash_cr >= 0),
    -- Ratios as decimals (0.15 = 15%). Range is wide on purpose: some companies
    -- legitimately report ROE above 100%.
    roe                 NUMERIC(8,4) CHECK (roe BETWEEN -5 AND 5),
    roa                 NUMERIC(8,4) CHECK (roa BETWEEN -5 AND 5),
    operating_margin    NUMERIC(8,4) CHECK (operating_margin BETWEEN -5 AND 5),
    profit_margin       NUMERIC(8,4) CHECK (profit_margin BETWEEN -5 AND 5),
    revenue_growth      NUMERIC(8,4) CHECK (revenue_growth BETWEEN -5 AND 5),
    earnings_growth     NUMERIC(8,4) CHECK (earnings_growth BETWEEN -5 AND 5),
    debt_to_equity      NUMERIC(10,4) CHECK (debt_to_equity >= 0),
    insider_holding_pct NUMERIC(6,3) CHECK (insider_holding_pct BETWEEN 0 AND 100),
    avg_volume          BIGINT CHECK (avg_volume >= 0),
    UNIQUE (security_id, as_of_date, source)
);

CREATE INDEX fundamental_snapshots_latest
    ON fundamental_snapshots (security_id, as_of_date DESC);

-- =============================================================================
-- 5. Analysis and scores
-- =============================================================================

-- Trend, volatility and narrative insight (was stocks_master.trend / latest_insight)
CREATE TABLE stock_analysis (
    security_id  BIGINT NOT NULL REFERENCES securities(id),
    analyzed_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    cycle_id     TEXT,
    trend        TEXT CHECK (trend IN ('uptrend', 'downtrend', 'sideways')),
    volatility   NUMERIC(8,4) CHECK (volatility >= 0),
    insight      TEXT,
    model        TEXT,
    recommendation TEXT CHECK (recommendation IN ('BUY', 'HOLD', 'SELL')),
    PRIMARY KEY (security_id, analyzed_at)
);

-- Quantitative quality score, built only from stored fundamentals and prices.
-- Stocks with missing inputs are marked insufficient_data, never scored with defaults.
CREATE TABLE quality_scores (
    id                        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id               BIGINT NOT NULL REFERENCES securities(id),
    computed_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
    model_version             TEXT NOT NULL,
    fundamental_snapshot_id   BIGINT REFERENCES fundamental_snapshots(id),
    status                    TEXT NOT NULL
                              CHECK (status IN ('scored', 'insufficient_data', 'not_applicable')),
    score                     NUMERIC(5,2) CHECK (score BETWEEN 0 AND 100),
    components                JSONB NOT NULL DEFAULT '{}'::jsonb,
    missing_inputs            TEXT[] NOT NULL DEFAULT '{}',
    CHECK ((status = 'scored') = (score IS NOT NULL))
);

CREATE INDEX quality_scores_latest ON quality_scores (security_id, computed_at DESC);

-- =============================================================================
-- 6. Conviction (LLM analysis runs, including failed ones)
-- =============================================================================

CREATE TABLE conviction_runs (
    id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id        BIGINT NOT NULL REFERENCES securities(id),
    run_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    model              TEXT NOT NULL,
    prompt_version     TEXT NOT NULL,
    quality_score_id   BIGINT REFERENCES quality_scores(id),
    status             TEXT NOT NULL
                       CHECK (status IN ('success', 'timeout', 'api_error', 'parse_error', 'error')),
    -- Model output before any rule is applied
    raw_conviction     NUMERIC(5,2) CHECK (raw_conviction BETWEEN 0 AND 100),
    -- Value after rules (e.g. low-quality cap). Only set for successful runs.
    final_conviction   NUMERIC(5,2) CHECK (final_conviction BETWEEN 0 AND 100),
    cap_applied        BOOLEAN NOT NULL DEFAULT FALSE,
    cap_reason         TEXT,
    verdict            TEXT CHECK (verdict IN ('BUY', 'HOLD', 'SELL')),
    trend              TEXT CHECK (trend IN ('uptrend', 'downtrend', 'sideways')),
    reasoning          TEXT,
    error              TEXT,
    latency_ms         INTEGER CHECK (latency_ms >= 0),
    CHECK ((status = 'success') = (final_conviction IS NOT NULL)),
    CHECK (NOT cap_applied OR (cap_reason IS NOT NULL AND final_conviction < raw_conviction)),
    CHECK (status = 'success' OR error IS NOT NULL)
);

CREATE INDEX conviction_runs_latest ON conviction_runs (security_id, run_at DESC);

-- Current conviction per stock: the newest successful run
CREATE VIEW conviction_latest AS
SELECT DISTINCT ON (security_id) *
FROM conviction_runs
WHERE status = 'success'
ORDER BY security_id, run_at DESC;

-- =============================================================================
-- 7. Enrichment jobs (replaces the in-memory job dict, which is lost on restart)
-- =============================================================================

CREATE TABLE enrichment_jobs (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    requested_by  TEXT,                       -- e.g. 'top15', 'legacy', 'retry'
    state         TEXT NOT NULL DEFAULT 'running'
                  CHECK (state IN ('running', 'done', 'failed')),
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at   TIMESTAMPTZ,
    error         TEXT,
    CHECK (finished_at IS NULL OR finished_at >= started_at),
    CHECK ((state = 'running') = (finished_at IS NULL))
);

-- At most one running job at a time (the backend allows one)
CREATE UNIQUE INDEX enrichment_jobs_one_running
    ON enrichment_jobs ((state)) WHERE state = 'running';

CREATE TABLE enrichment_job_items (
    job_id            BIGINT NOT NULL REFERENCES enrichment_jobs(id),
    security_id       BIGINT NOT NULL REFERENCES securities(id),
    attempt           INTEGER NOT NULL DEFAULT 1 CHECK (attempt >= 1),
    status            TEXT NOT NULL DEFAULT 'pending'
                      CHECK (status IN ('pending', 'success', 'failed', 'missing')),
    conviction_run_id BIGINT REFERENCES conviction_runs(id),
    reason            TEXT,
    PRIMARY KEY (job_id, security_id, attempt),
    CHECK (status <> 'success' OR conviction_run_id IS NOT NULL)
);

-- =============================================================================
-- 8. Learning and prediction tracking (typed to match the stored data)
-- =============================================================================

CREATE TABLE predictions (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id          BIGINT NOT NULL REFERENCES securities(id),
    conviction_run_id    BIGINT REFERENCES conviction_runs(id),
    cycle_id             TEXT,
    predicted_direction  TEXT NOT NULL CHECK (predicted_direction IN ('up', 'down', 'flat')),
    conviction_score     NUMERIC(5,2) CHECK (conviction_score BETWEEN 0 AND 100),
    news_sentiment       NUMERIC(6,4),
    top_news_count       INTEGER CHECK (top_news_count >= 0),
    news_model           TEXT,
    analysis_model       TEXT,
    analysis_insight     TEXT,
    price_at_prediction  NUMERIC(14,4) CHECK (price_at_prediction > 0),
    model_name           TEXT,
    prediction_value     NUMERIC(14,6),
    predicted_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX predictions_security_time ON predictions (security_id, predicted_at DESC);

CREATE TABLE prediction_outcomes (
    prediction_id       BIGINT PRIMARY KEY REFERENCES predictions(id),
    evaluated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    price_at_close      NUMERIC(14,4) CHECK (price_at_close > 0),
    price_change_pct    NUMERIC(8,4),
    direction_correct   BOOLEAN,
    accuracy_pct        NUMERIC(6,2) CHECK (accuracy_pct BETWEEN 0 AND 100),
    magnitude_error_pct NUMERIC(8,4),
    actual_return       NUMERIC(8,4),
    prediction_accuracy NUMERIC(6,2) CHECK (prediction_accuracy BETWEEN 0 AND 100)
);

-- One row per stock per day. Named columns, so each signal is typed and checkable.
CREATE TABLE feature_signals (
    security_id                   BIGINT NOT NULL REFERENCES securities(id),
    signal_date                   DATE NOT NULL,
    news_sentiment                NUMERIC(6,4),
    news_count                    INTEGER CHECK (news_count >= 0),
    news_intensity                NUMERIC(8,4),
    earnings_announced            BOOLEAN,
    earnings_surprise             NUMERIC(8,4),
    insider_net_buying            NUMERIC(18,2),
    analyst_buy_pct               NUMERIC(6,3) CHECK (analyst_buy_pct BETWEEN 0 AND 100),
    price_change_pct              NUMERIC(8,4),
    direction_correct             BOOLEAN,
    ownership_pledge_ratio        NUMERIC(6,4),
    ownership_risk_level          TEXT,
    ownership_adjustment          NUMERIC(8,4),
    forensics_account_age         INTEGER,
    forensics_red_flags           TEXT,
    forensics_adjustment          NUMERIC(8,4),
    geo_sector                    TEXT,
    geo_policy_sensitive          BOOLEAN,
    geo_macro_exposure            TEXT,
    geo_adjustment                NUMERIC(8,4),
    credibility_analyst_accuracy  NUMERIC(6,4),
    credibility_peer_momentum     TEXT,
    credibility_score             NUMERIC(6,4),
    credibility_adjustment        NUMERIC(8,4),
    eps_current                   NUMERIC(12,4),
    eps_forecast                  NUMERIC(12,4),
    revenue_growth_yoy            NUMERIC(8,4),
    final_conviction_validated    NUMERIC(5,2) CHECK (final_conviction_validated BETWEEN 0 AND 100),
    validation_flags              TEXT,
    validation_timestamp          TIMESTAMPTZ,
    PRIMARY KEY (security_id, signal_date)
);

CREATE TABLE feature_importance_log (
    id                       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id              BIGINT NOT NULL REFERENCES securities(id),
    news_importance_score        NUMERIC(8,4),
    earnings_importance_score    NUMERIC(8,4),
    insider_importance_score     NUMERIC(8,4),
    analyst_importance_score     NUMERIC(8,4),
    macro_importance_score       NUMERIC(8,4),
    evaluation_period_start  DATE,
    evaluation_period_end    DATE,
    sample_count             INTEGER CHECK (sample_count >= 0),
    accuracy_on_features     NUMERIC(5,4) CHECK (accuracy_on_features BETWEEN 0 AND 1),
    computed_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (evaluation_period_end IS NULL OR evaluation_period_start IS NULL
           OR evaluation_period_end >= evaluation_period_start),
    UNIQUE (security_id, evaluation_period_end)
);

CREATE TABLE model_accuracy (
    id                    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_name            TEXT NOT NULL,
    security_id           BIGINT REFERENCES securities(id),   -- NULL = all stocks
    total_predictions     INTEGER NOT NULL CHECK (total_predictions >= 0),
    directional_correct   INTEGER NOT NULL CHECK (directional_correct >= 0),
    directional_accuracy  NUMERIC(5,4) CHECK (directional_accuracy BETWEEN 0 AND 1),
    measured_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (directional_correct <= total_predictions)
);

-- =============================================================================
-- 9. Data quality
-- =============================================================================

CREATE TABLE data_quality_checks (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    checked_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    check_name   TEXT NOT NULL,
    entity_type  TEXT NOT NULL,
    security_id  BIGINT REFERENCES securities(id),
    status       TEXT NOT NULL CHECK (status IN ('pass', 'warn', 'fail')),
    detail       JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX data_quality_checks_latest
    ON data_quality_checks (check_name, checked_at DESC);

-- =============================================================================
-- 10. Triggers
-- =============================================================================

CREATE FUNCTION touch_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER securities_touch_updated_at
    BEFORE UPDATE ON securities
    FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

-- =============================================================================
-- 11. Seed reference rows
-- =============================================================================

INSERT INTO universe_lists (list_code, description) VALUES
    ('core15',  'Core 15 conviction portfolio (Top 15 tab)'),
    ('legacy36', 'Legacy 36 holdings (Legacy tab)');
