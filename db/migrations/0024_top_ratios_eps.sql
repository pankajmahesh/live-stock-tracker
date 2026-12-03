-- Screener.in headline EPS (rupees), parsed from the stored company pages
ALTER TABLE screener_top_ratios ADD COLUMN IF NOT EXISTS eps_inr NUMERIC(14,4);
