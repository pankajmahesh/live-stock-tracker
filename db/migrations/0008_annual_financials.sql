-- 0008_annual_financials.sql
-- Annual financial statements per stock and fiscal year, from the company's filings (via yfinance).
-- Money in INR crore. Ratios are computed from these rows, so every ratio can be traced to its inputs.
-- A missing line item stays NULL. Nothing is filled with a default.
CREATE TABLE annual_financials (
    security_id            BIGINT NOT NULL REFERENCES securities(id),
    fiscal_year_end        DATE NOT NULL,
    revenue_cr             NUMERIC(16,2),
    ebit_cr                NUMERIC(16,2),
    net_income_cr          NUMERIC(16,2),
    total_equity_cr        NUMERIC(16,2),
    total_assets_cr        NUMERIC(16,2),
    current_liabilities_cr NUMERIC(16,2),
    operating_cf_cr        NUMERIC(16,2),
    capex_cr               NUMERIC(16,2),
    fcf_cr                 NUMERIC(16,2),
    roe                    NUMERIC(8,4) CHECK (roe BETWEEN -50 AND 50),
    roce                   NUMERIC(8,4) CHECK (roce BETWEEN -50 AND 50),
    raw_payload_id         BIGINT REFERENCES raw_payloads(id),
    fetched_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (security_id, fiscal_year_end)
);
CREATE INDEX annual_financials_security ON annual_financials (security_id, fiscal_year_end DESC);
