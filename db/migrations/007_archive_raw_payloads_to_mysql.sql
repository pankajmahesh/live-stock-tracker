-- raw_payloads is an external archive in GoDaddy MySQL, not hot EC2 data.
-- Run only after the MySQL row count and payload-hash samples have been
-- verified.  The reference columns remain valid historical identifiers; these
-- constraints are removed because their referenced records are remote.
ALTER TABLE annual_financials DROP CONSTRAINT IF EXISTS annual_financials_raw_payload_id_fkey;
ALTER TABLE fundamental_source_snapshots DROP CONSTRAINT IF EXISTS fundamental_snapshots_raw_payload_id_fkey;
ALTER TABLE pledge_disclosures DROP CONSTRAINT IF EXISTS pledge_disclosures_raw_payload_id_fkey;
ALTER TABLE screener_company_summary DROP CONSTRAINT IF EXISTS screener_company_summary_raw_payload_id_fkey;
ALTER TABLE screener_fundamentals_yearly DROP CONSTRAINT IF EXISTS screener_fundamentals_yearly_raw_payload_id_fkey;
ALTER TABLE screener_metrics DROP CONSTRAINT IF EXISTS screener_metrics_raw_payload_id_fkey;
TRUNCATE TABLE raw_payloads RESTART IDENTITY;
