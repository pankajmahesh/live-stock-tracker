-- 0007_wider_ratio_ranges.sql
-- Growth, margin and return ratios are kept as decimal fractions. The old limit of +/-5 (+/-500%)
-- rejected real values, such as very high growth from a near-zero earlier base. The limit is now
-- +/-50 (+/-5000%). Anything outside that is still rejected as a data error.
-- Extreme values inside the range are flagged by the validation checks, not dropped.
ALTER TABLE fundamental_source_snapshots
    DROP CONSTRAINT IF EXISTS fundamental_snapshots_earnings_growth_check,
    DROP CONSTRAINT IF EXISTS fundamental_snapshots_revenue_growth_check,
    DROP CONSTRAINT IF EXISTS fundamental_snapshots_profit_margin_check,
    DROP CONSTRAINT IF EXISTS fundamental_snapshots_operating_margin_check,
    DROP CONSTRAINT IF EXISTS fundamental_snapshots_roe_check,
    DROP CONSTRAINT IF EXISTS fundamental_snapshots_roa_check,
    ADD CONSTRAINT fundamental_source_earnings_growth_range CHECK (earnings_growth BETWEEN -50 AND 50),
    ADD CONSTRAINT fundamental_source_revenue_growth_range CHECK (revenue_growth BETWEEN -50 AND 50),
    ADD CONSTRAINT fundamental_source_profit_margin_range CHECK (profit_margin BETWEEN -50 AND 50),
    ADD CONSTRAINT fundamental_source_operating_margin_range CHECK (operating_margin BETWEEN -50 AND 50),
    ADD CONSTRAINT fundamental_source_roe_range CHECK (roe BETWEEN -50 AND 50),
    ADD CONSTRAINT fundamental_source_roa_range CHECK (roa BETWEEN -50 AND 50);

ALTER TABLE fundamental_snapshots
    DROP CONSTRAINT IF EXISTS fundamental_snapshots_earnings_growth_check1,
    DROP CONSTRAINT IF EXISTS fundamental_snapshots_revenue_growth_check1,
    DROP CONSTRAINT IF EXISTS fundamental_snapshots_profit_margin_check1,
    DROP CONSTRAINT IF EXISTS fundamental_snapshots_operating_margin_check1,
    DROP CONSTRAINT IF EXISTS fundamental_snapshots_roe_check1,
    DROP CONSTRAINT IF EXISTS fundamental_snapshots_roa_check1,
    ADD CONSTRAINT final_earnings_growth_range CHECK (earnings_growth BETWEEN -50 AND 50),
    ADD CONSTRAINT final_revenue_growth_range CHECK (revenue_growth BETWEEN -50 AND 50),
    ADD CONSTRAINT final_profit_margin_range CHECK (profit_margin BETWEEN -50 AND 50),
    ADD CONSTRAINT final_operating_margin_range CHECK (operating_margin BETWEEN -50 AND 50),
    ADD CONSTRAINT final_roe_range CHECK (roe BETWEEN -50 AND 50),
    ADD CONSTRAINT final_roa_range CHECK (roa BETWEEN -50 AND 50);
