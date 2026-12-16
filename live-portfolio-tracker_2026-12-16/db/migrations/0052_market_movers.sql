-- Snapshots of the Tickertape homepage stock lists (Indian large caps), taken every 30 minutes.
-- Source is an internal endpoint, kept for research only.
CREATE TABLE IF NOT EXISTS market_movers_snapshots (
    captured_at  TIMESTAMPTZ NOT NULL,
    list_type    TEXT NOT NULL,
    rank         INT NOT NULL,
    sid          TEXT,
    ticker       TEXT,
    name         TEXT,
    sector       TEXT,
    price        NUMERIC,
    change_pct   NUMERIC,
    away_pct     NUMERIC,
    turnover     NUMERIC,
    PRIMARY KEY (captured_at, list_type, rank)
);
