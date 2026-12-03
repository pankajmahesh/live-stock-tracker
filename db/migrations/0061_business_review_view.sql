-- Review view: active stocks that fail all three business_v1 data tests.
-- Read-only and reversible (DROP VIEW undoes it). No stock is removed or deactivated, and the forward test is untouched.
CREATE OR REPLACE VIEW v_business_review AS
WITH b AS (
    SELECT DISTINCT ON (security_id) *
    FROM business_tests
    ORDER BY security_id, as_of_date DESC, computed_at DESC
)
SELECT s.id AS security_id, s.symbol, b.years_of_history, b.growth_3y, b.margins_steady, b.cash_and_debt_ok,
       (b.growth_3y = false AND b.margins_steady = false AND b.cash_and_debt_ok = false) AS fails_all_business_tests
FROM securities s
JOIN b ON b.security_id = s.id
WHERE COALESCE(s.is_active, true);
