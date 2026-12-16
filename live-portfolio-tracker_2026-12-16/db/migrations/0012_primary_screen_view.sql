-- 0012_primary_screen_view.sql
-- Tab 130 is the refined screen and is the primary source. Tab 500 rows are kept for reference.
CREATE VIEW v_screen_primary AS
SELECT * FROM screener_metrics WHERE source_tab = 'tab130';
