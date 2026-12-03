-- 0006_roce.sql
-- ROCE (return on capital employed) as a decimal fraction, like ROE: 0.25 = 25%.
-- ROCE = EBIT / (total assets - current liabilities). Not provided by yfinance's info record;
-- filled from the financial statements when that load is built.
ALTER TABLE fundamental_snapshots ADD COLUMN roce NUMERIC(8,4) CHECK (roce BETWEEN -5 AND 5);
ALTER TABLE fundamental_source_snapshots ADD COLUMN roce NUMERIC(8,4) CHECK (roce BETWEEN -5 AND 5);
ALTER TABLE stock_final ADD COLUMN roce NUMERIC(8,4) CHECK (roce BETWEEN -5 AND 5);
