-- Conviction history and workflow health (moved from SQLite; empty until written).
-- alerts and entry_targets already exist (migration 0001) and are used as they are.
CREATE TABLE IF NOT EXISTS conviction_history (
    id               BIGSERIAL PRIMARY KEY,
    security_id      BIGINT NOT NULL REFERENCES securities(id),
    conviction_score NUMERIC(8,3),
    technical_score  NUMERIC(8,3),
    screening_score  NUMERIC(8,3),
    dcf_score        NUMERIC(8,3),
    quality_score    NUMERIC(8,3),
    trend            TEXT,
    recorded_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_conviction_history_security ON conviction_history (security_id, recorded_at DESC);
CREATE TABLE IF NOT EXISTS workflow_health (
    id                   BIGSERIAL PRIMARY KEY,
    cycle_id             TEXT,
    security_id          BIGINT REFERENCES securities(id),
    status               TEXT NOT NULL,
    error                TEXT,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    recorded_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_workflow_health_recorded ON workflow_health (recorded_at DESC);
