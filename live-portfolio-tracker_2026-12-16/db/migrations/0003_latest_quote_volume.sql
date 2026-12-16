-- 0003_latest_quote_volume.sql
-- v_latest_quote gains volume. New columns are appended, so dependent views keep working.
CREATE OR REPLACE VIEW v_latest_quote AS
SELECT DISTINCT ON (security_id) security_id, quoted_at, price, day_change_pct, source, volume
FROM price_quotes
ORDER BY security_id, quoted_at DESC;
