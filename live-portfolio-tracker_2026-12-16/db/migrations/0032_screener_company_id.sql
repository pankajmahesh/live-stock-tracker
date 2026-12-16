-- Screener.in internal company id (from the notebook link), used for the live chart endpoint
ALTER TABLE securities ADD COLUMN IF NOT EXISTS screener_id INTEGER;
