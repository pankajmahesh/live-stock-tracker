-- 0004_stock_final.sql
-- One row per stock with the final value for each field.
-- Built by db/build_final.py from the source tables. Rebuilt on demand.
-- field_sources records which source each value came from and its validation status.
CREATE TABLE stock_final (
    security_id         BIGINT PRIMARY KEY REFERENCES securities(id),
    symbol              TEXT NOT NULL,
    company_name        TEXT,
    sector              TEXT,
    industry            TEXT,
    segment             TEXT,
    yahoo_ticker        TEXT,
    price               NUMERIC(14,4) CHECK (price > 0),
    day_change_pct      NUMERIC(8,4),
    volume              BIGINT CHECK (volume >= 0),
    high_52w            NUMERIC(14,4) CHECK (high_52w > 0),
    low_52w             NUMERIC(14,4) CHECK (low_52w > 0),
    market_cap_cr       NUMERIC(16,2) CHECK (market_cap_cr > 0),
    pe_ratio            NUMERIC(10,2),
    pb_ratio            NUMERIC(10,2),
    eps_inr             NUMERIC(12,4),
    revenue_cr          NUMERIC(16,2),
    operating_cf_cr     NUMERIC(16,2),
    fcf_cr              NUMERIC(16,2),
    total_debt_cr       NUMERIC(16,2),
    total_cash_cr       NUMERIC(16,2),
    roe                 NUMERIC(8,4),
    roa                 NUMERIC(8,4),
    operating_margin    NUMERIC(8,4),
    profit_margin       NUMERIC(8,4),
    revenue_growth      NUMERIC(8,4),
    earnings_growth     NUMERIC(8,4),
    debt_to_equity      NUMERIC(10,4),
    insider_holding_pct NUMERIC(6,3),
    avg_volume          BIGINT,
    field_sources       JSONB NOT NULL DEFAULT '{}'::jsonb,
    built_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);
