-- One-day price moves above 40% in prices_daily. kind = 'split_like' when the move matches 1/n within 1.5%
-- (a split or a simple bonus); 'unexplained' otherwise (needs a person to check). Raw prices are never changed;
-- back-tests apply the split_like factors when they load prices.
CREATE TABLE IF NOT EXISTS corporate_actions (
    security_id  BIGINT NOT NULL,
    ex_date      DATE NOT NULL,              -- first trading day at the new price
    prev_close   NUMERIC(14,4),
    close_price  NUMERIC(14,4) NOT NULL,
    ratio        NUMERIC(12,6),     -- close / prev_close
    kind         TEXT NOT NULL CHECK (kind IN ('split_like', 'unexplained')),
    factor       NUMERIC(12,6),              -- 1/n for split_like, NULL otherwise
    detected_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (security_id, ex_date)
);
