-- Screener.in headline "Debt to equity", the single source for debt to equity in stock_final
ALTER TABLE screener_top_ratios ADD COLUMN IF NOT EXISTS debt_to_equity NUMERIC(10,4);
