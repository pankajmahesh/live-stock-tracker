-- 0009_screener_metrics.sql
-- Screen metrics from the Google Sheet tab 500 (gid 1985147388). One row per stock.
-- Percent columns are named *_pct and hold 0-100, as the sheet shows them.
-- Money: prices in INR, market cap in INR crore.
CREATE TABLE screener_metrics (
    security_id            BIGINT NOT NULL REFERENCES securities(id),
    as_of_date             DATE NOT NULL,
    cmp_inr                NUMERIC(14,4) CHECK (cmp_inr > 0),
    market_cap_cr          NUMERIC(16,2) CHECK (market_cap_cr > 0),
    industry_pe            NUMERIC(10,2),
    pe                     NUMERIC(10,2),
    peg                    NUMERIC(10,2),
    roe_pct                NUMERIC(8,2),
    roe_3y_pct             NUMERIC(8,2),
    roce_pct               NUMERIC(8,2),
    profit_growth_pct      NUMERIC(10,2),
    profit_var_3y_pct      NUMERIC(10,2),
    eps_12m_inr            NUMERIC(12,4),
    eps_var_3y_pct         NUMERIC(10,2),
    return_3y_pct          NUMERIC(10,2),
    promoter_holding_pct   NUMERIC(6,2) CHECK (promoter_holding_pct BETWEEN 0 AND 100),
    pledged_pct            NUMERIC(6,2) CHECK (pledged_pct BETWEEN 0 AND 100),
    dma50_inr              NUMERIC(14,4),
    current_ratio          NUMERIC(10,2),
    opm_pct                NUMERIC(8,2),
    sheet_company_name     TEXT NOT NULL,
    raw_payload_id         BIGINT REFERENCES raw_payloads(id),
    built_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (security_id, as_of_date)
);
