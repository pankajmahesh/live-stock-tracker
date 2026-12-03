-- PEG ratio from Screener's headline ratios (P/E divided by growth). NULL when earnings are negative or Screener shows none.
ALTER TABLE screener_top_ratios ADD COLUMN IF NOT EXISTS peg_ratio NUMERIC(10,4);
