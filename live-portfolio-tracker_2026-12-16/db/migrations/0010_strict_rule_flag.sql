-- 0010_strict_rule_flag.sql
-- Flag for tab 500 stocks that meet every strict criterion.
--   TRUE  : every criterion passes on stored data
--   FALSE : at least one criterion fails
--   NULL  : no criterion fails, but at least one cannot be checked yet (data missing)
ALTER TABLE screener_metrics
    ADD COLUMN strict_rule_followed BOOLEAN,
    ADD COLUMN strict_rule_checked_at TIMESTAMPTZ,
    ADD COLUMN strict_rule_detail JSONB NOT NULL DEFAULT '{}'::jsonb;
