-- Historical P/E screen (rule hpe_v1): one row per qualifying stock per run.
-- pe_history holds the year-end P/E series used for the chart (price at fiscal year end / that year's EPS).
CREATE TABLE IF NOT EXISTS hpe_screen_daily (
    as_of_date        DATE NOT NULL,
    rule_id           TEXT NOT NULL DEFAULT 'hpe_v1',
    security_id       BIGINT NOT NULL REFERENCES securities(id),
    rank              INTEGER NOT NULL,
    current_pe        NUMERIC,
    hist_median_pe    NUMERIC,
    peg_ratio         NUMERIC,
    opm_pct           NUMERIC,
    eps_cagr_3y_pct   NUMERIC,
    profit_growth_pct NUMERIC,
    roce_latest_pct   NUMERIC,
    roce_3y_ago_pct   NUMERIC,
    pe_history        JSONB NOT NULL,
    computed_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (as_of_date, rule_id, security_id)
);
CREATE INDEX IF NOT EXISTS idx_hpe_screen_rank ON hpe_screen_daily (as_of_date, rule_id, rank);
