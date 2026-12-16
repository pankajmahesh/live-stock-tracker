-- More line items per fiscal year from the stored Screener pages (profit-loss, balance sheet, cash flow, ratios).
ALTER TABLE annual_history_screener
    ADD COLUMN IF NOT EXISTS operating_profit_cr NUMERIC(16,2),
    ADD COLUMN IF NOT EXISTS opm_pct             NUMERIC(10,2),
    ADD COLUMN IF NOT EXISTS interest_cr         NUMERIC(16,2),
    ADD COLUMN IF NOT EXISTS depreciation_cr     NUMERIC(16,2),
    ADD COLUMN IF NOT EXISTS pbt_cr              NUMERIC(16,2),
    ADD COLUMN IF NOT EXISTS borrowings_cr       NUMERIC(16,2),
    ADD COLUMN IF NOT EXISTS total_assets_cr     NUMERIC(16,2),
    ADD COLUMN IF NOT EXISTS cfo_cr              NUMERIC(16,2),
    ADD COLUMN IF NOT EXISTS fcf_cr              NUMERIC(16,2),
    ADD COLUMN IF NOT EXISTS roce_pct            NUMERIC(10,2),
    ADD COLUMN IF NOT EXISTS debtor_days         NUMERIC(10,2),
    ADD COLUMN IF NOT EXISTS ccc_days            NUMERIC(10,2);
