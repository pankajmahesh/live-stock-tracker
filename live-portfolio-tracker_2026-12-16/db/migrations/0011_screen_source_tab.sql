-- 0011_screen_source_tab.sql
-- screener_metrics can now hold rows from more than one sheet tab (tab 500, tab 130).
-- The same stock may appear in both, so the key includes source_tab.
-- Existing rows come from tab 500.
ALTER TABLE screener_metrics ADD COLUMN source_tab TEXT NOT NULL DEFAULT 'tab500'
    CHECK (source_tab IN ('tab500', 'tab130'));
ALTER TABLE screener_metrics DROP CONSTRAINT screener_metrics_pkey;
ALTER TABLE screener_metrics ADD PRIMARY KEY (security_id, as_of_date, source_tab);
