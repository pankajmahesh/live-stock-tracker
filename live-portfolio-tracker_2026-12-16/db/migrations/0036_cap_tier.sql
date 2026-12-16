-- Market-cap tier by rank: top 100 large, next 150 mid, rest small (SEBI convention)
ALTER TABLE stock_final ADD COLUMN IF NOT EXISTS cap_tier TEXT;
