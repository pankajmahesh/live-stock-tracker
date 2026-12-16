-- Daily snapshot of the Top 15 ranking, so the conviction ranking can be scored forward later.
CREATE TABLE IF NOT EXISTS top15_daily (
    snapshot_date      DATE NOT NULL,
    rank               INTEGER NOT NULL,
    symbol             TEXT NOT NULL,
    conviction_score   NUMERIC(6,2),
    quality_score      NUMERIC(6,2),
    ollama_conviction  NUMERIC(6,2),
    price              NUMERIC(14,4),
    captured_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (snapshot_date, rank)
);
