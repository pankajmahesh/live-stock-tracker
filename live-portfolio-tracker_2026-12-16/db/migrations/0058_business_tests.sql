-- "Good business" tests per stock, from stored annual financials. Test 4 (temporary or structural pressure) needs a
-- person to read the filings, so it is stored as NULL with status 'needs review' until it is filled in.
CREATE TABLE IF NOT EXISTS business_tests (
    security_id          BIGINT NOT NULL REFERENCES securities(id),
    as_of_date           DATE NOT NULL,
    years_of_history     INTEGER,
    growth_3y            BOOLEAN,   -- sales and net profit each rose in the last 3 years
    margins_steady       BOOLEAN,   -- operating margin within 3 points over 4 years and not falling
    cash_and_debt_ok     BOOLEAN,   -- operating cash flow positive and borrowings at most equity
    pressure_temporary   BOOLEAN,   -- test 4, filled in from filings (NULL until reviewed)
    rule_id              TEXT NOT NULL,
    computed_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (security_id, as_of_date)
);
