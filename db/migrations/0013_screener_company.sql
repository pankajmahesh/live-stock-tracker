-- 0013_screener_company.sql
-- Company data from screener.in company pages (fetched with tools/screener, cached as JSON, imported by
-- db/import_screener_company.py). Percent values are 0-100. Money is INR crore.
CREATE TABLE screener_company_summary (
    security_id        BIGINT NOT NULL REFERENCES securities(id),
    as_of_date         DATE NOT NULL,
    profit_cagr_3y_pct NUMERIC(10,2),   -- compounded profit growth, 3 years
    sales_cagr_3y_pct  NUMERIC(10,2),   -- compounded sales growth, 3 years
    roe_3y_pct         NUMERIC(10,2),   -- average return on equity, 3 years
    raw_payload_id     BIGINT REFERENCES raw_payloads(id),
    built_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (security_id, as_of_date)
);

CREATE TABLE screener_fundamentals_yearly (
    security_id        BIGINT NOT NULL REFERENCES securities(id),
    fiscal_year_end    DATE NOT NULL,
    free_cash_flow_cr  NUMERIC(16,2),
    roce_pct           NUMERIC(10,2),
    raw_payload_id     BIGINT REFERENCES raw_payloads(id),
    PRIMARY KEY (security_id, fiscal_year_end)
);
