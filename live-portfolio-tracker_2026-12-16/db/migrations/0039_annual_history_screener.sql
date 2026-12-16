-- Multi-year annual history from the stored Screener company pages (point-in-time: one row per fiscal year).
-- Replaces the 2021-only annual_financials series for historical tests.
CREATE TABLE IF NOT EXISTS annual_history_screener (
    security_id       BIGINT NOT NULL,
    fiscal_year_end   DATE NOT NULL,
    sales_cr          NUMERIC(16,2),
    net_profit_cr     NUMERIC(16,2),
    equity_capital_cr NUMERIC(16,2),
    reserves_cr       NUMERIC(16,2),
    eps               NUMERIC(12,2),
    face_value        NUMERIC(10,2),      -- face value as shown on the current page (approximation for old years)
    source_as_of      DATE NOT NULL,      -- date of the Screener page the row was read from
    PRIMARY KEY (security_id, fiscal_year_end)
);
