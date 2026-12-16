-- 0005_final_fundamentals.sql
-- fundamental_snapshots becomes the final table: one row per stock, no source column.
-- The per-source rows (Google Sheet and yfinance) move to fundamental_source_snapshots,
-- which keeps the raw history. Values in the final table come from stock_final.
ALTER TABLE fundamental_snapshots RENAME TO fundamental_source_snapshots;
ALTER INDEX fundamental_snapshots_latest RENAME TO fundamental_source_snapshots_latest;

CREATE TABLE fundamental_snapshots (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    security_id         BIGINT NOT NULL UNIQUE REFERENCES securities(id),
    as_of_date          DATE NOT NULL,
    market_cap_cr       NUMERIC(16,2) CHECK (market_cap_cr > 0),
    pe_ratio            NUMERIC(10,2),
    pb_ratio            NUMERIC(10,2),
    eps_inr             NUMERIC(12,4),
    revenue_cr          NUMERIC(16,2),
    operating_cf_cr     NUMERIC(16,2),
    fcf_cr              NUMERIC(16,2),
    total_debt_cr       NUMERIC(16,2) CHECK (total_debt_cr >= 0),
    total_cash_cr       NUMERIC(16,2) CHECK (total_cash_cr >= 0),
    roe                 NUMERIC(8,4) CHECK (roe BETWEEN -5 AND 5),
    roa                 NUMERIC(8,4) CHECK (roa BETWEEN -5 AND 5),
    operating_margin    NUMERIC(8,4) CHECK (operating_margin BETWEEN -5 AND 5),
    profit_margin       NUMERIC(8,4) CHECK (profit_margin BETWEEN -5 AND 5),
    revenue_growth      NUMERIC(8,4) CHECK (revenue_growth BETWEEN -5 AND 5),
    earnings_growth     NUMERIC(8,4) CHECK (earnings_growth BETWEEN -5 AND 5),
    debt_to_equity      NUMERIC(10,4) CHECK (debt_to_equity >= 0),
    insider_holding_pct NUMERIC(6,3) CHECK (insider_holding_pct BETWEEN 0 AND 100),
    avg_volume          BIGINT CHECK (avg_volume >= 0),
    built_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);
