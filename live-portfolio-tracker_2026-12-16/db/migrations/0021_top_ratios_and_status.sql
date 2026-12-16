-- 0021_top_ratios_and_status.sql
-- screener.in headline ratios (top of company page): the single source for ROE and ROCE.
CREATE TABLE screener_top_ratios (
    security_id     BIGINT NOT NULL REFERENCES securities(id),
    as_of_date      DATE NOT NULL,
    market_cap_cr   NUMERIC(16,2),
    current_price   NUMERIC(14,4),
    stock_pe        NUMERIC(10,2),
    industry_pe     NUMERIC(10,2),
    book_value      NUMERIC(14,4),
    price_to_book   NUMERIC(10,2),
    roe_pct         NUMERIC(8,2),
    roce_pct        NUMERIC(8,2),
    roic_pct        NUMERIC(8,2),
    debt_cr         NUMERIC(16,2),
    promoter_pct    NUMERIC(6,2),
    url             TEXT NOT NULL,
    fetched_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (security_id, as_of_date)
);
-- completeness status on the final table
ALTER TABLE stock_final ADD COLUMN data_status TEXT CHECK (data_status IN ('complete', 'incomplete'));
ALTER TABLE stock_final ADD COLUMN missing_fields TEXT[] NOT NULL DEFAULT '{}';
