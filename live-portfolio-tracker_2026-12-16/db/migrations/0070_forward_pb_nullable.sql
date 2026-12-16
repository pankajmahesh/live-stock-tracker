-- The bullish forward record has stocks with no P/B on Screener. Store NULL, not an invented value.
ALTER TABLE signal_forward_log ALTER COLUMN pb_ratio DROP NOT NULL;
