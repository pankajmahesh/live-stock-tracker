-- Trendlyne page snapshots for the Top 15 (local use only, see Trendlyne terms).
-- One row per symbol per capture day. Keyed by symbol so it survives securities edits.
CREATE TABLE IF NOT EXISTS trendlyne_snapshots (
    id                  BIGSERIAL PRIMARY KEY,
    symbol              TEXT NOT NULL,
    trendlyne_id        INTEGER NOT NULL,
    page_url            TEXT NOT NULL,
    snapshot_date       DATE NOT NULL,
    captured_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    page_symbol         TEXT,            -- symbol shown on the page, checked against symbol
    page_price          NUMERIC(14,2),
    page_price_as_of    TEXT,            -- date/time text as printed on the page
    market_cap_cr       NUMERIC(14,2),
    roe_pct             NUMERIC(10,2),
    pb_ratio            NUMERIC(10,2),
    pe_ttm              NUMERIC(10,2),
    promoter_pct        NUMERIC(6,2),
    fii_pct             NUMERIC(6,2),
    dii_pct             NUMERIC(6,2),
    eps_estimate        NUMERIC(12,2),
    analyst_target      NUMERIC(14,2),
    analyst_count       INTEGER,
    buy_vote_pct        NUMERIC(6,2),
    technical_score     NUMERIC(6,2),
    raw_fields          JSONB NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (symbol, snapshot_date)
);

CREATE INDEX IF NOT EXISTS idx_trendlyne_snapshots_symbol_date
    ON trendlyne_snapshots (symbol, snapshot_date DESC);
