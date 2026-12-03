-- 0017_manual_market_cap.sql
-- Manual inputs can also carry market cap (INR crore). The value column is widened to hold crore figures.
ALTER TABLE manual_inputs DROP CONSTRAINT manual_inputs_field_name_check;
ALTER TABLE manual_inputs ALTER COLUMN value TYPE NUMERIC(18,4);
ALTER TABLE manual_inputs ADD CONSTRAINT manual_inputs_field_name_check CHECK (field_name IN ('roe', 'market_cap_cr'));
