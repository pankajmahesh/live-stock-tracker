-- Rating for each non-financial stock, from the quality_rules_v2 score. One row per stock per day.
-- rating: A (score 70 or more), B (60 to 70), C (50 to 60), D (40 to 50), E (below 40), or NULL when not rated.
CREATE TABLE IF NOT EXISTS stock_ratings (
    security_id   BIGINT NOT NULL REFERENCES securities(id),
    as_of_date    DATE NOT NULL,
    quality_score NUMERIC,
    rating        TEXT,
    rule_id       TEXT NOT NULL,
    reason        TEXT,                    -- why a stock is not rated
    rated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (security_id, as_of_date)
);
