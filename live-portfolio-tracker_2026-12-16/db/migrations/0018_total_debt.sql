-- 0018_total_debt.sql
-- Total debt from the balance sheet (INR crore), per fiscal year. Used to compute debt to equity where
-- the yfinance summary value is missing.
ALTER TABLE annual_financials ADD COLUMN total_debt_cr NUMERIC(16,2);
