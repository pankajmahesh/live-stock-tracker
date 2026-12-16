-- Forward log of frozen rule calls. One row per stock per rule run (as_of_date).
-- Calls are written once and never edited; returns are filled in later by db/forward_log.py score.
CREATE TABLE IF NOT EXISTS signal_forward_log (
    id              BIGSERIAL PRIMARY KEY,
    rule_id         TEXT NOT NULL,            -- e.g. 'value_roe_v1'
    rule_text       TEXT NOT NULL,            -- full frozen rule, stored with every run
    as_of_date      DATE NOT NULL,
    security_id     INTEGER NOT NULL,
    symbol          TEXT NOT NULL,
    call            TEXT NOT NULL CHECK (call IN ('BUY','HOLD','SELL')),
    pb_ratio        NUMERIC(10,3),
    roe_pct         NUMERIC(10,3),
    rank_score      NUMERIC(10,3),            -- combined rank score (lower is better)
    price_at_call   NUMERIC(14,4) NOT NULL,
    ret_3m          NUMERIC(10,4),
    ret_6m          NUMERIC(10,4),
    ret_12m         NUMERIC(10,4),
    bench_3m        NUMERIC(10,4),            -- median return of all scored stocks, same window
    bench_6m        NUMERIC(10,4),
    bench_12m       NUMERIC(10,4),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    scored_at       TIMESTAMPTZ,
    UNIQUE (rule_id, as_of_date, security_id)
);

CREATE INDEX IF NOT EXISTS idx_signal_forward_log_rule_date
    ON signal_forward_log (rule_id, as_of_date);
