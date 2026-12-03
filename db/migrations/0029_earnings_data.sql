-- Quarterly results fetched by the earnings agent (moved from SQLite earnings_data)
CREATE TABLE IF NOT EXISTS earnings_data (
    security_id       BIGINT NOT NULL REFERENCES securities(id),
    quarter_end       DATE,
    revenue           NUMERIC(18,2),
    profit            NUMERIC(18,2),
    earnings_per_share NUMERIC(14,4),
    margin            NUMERIC(10,4),
    source            TEXT,
    fetched_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (security_id, quarter_end)
);
