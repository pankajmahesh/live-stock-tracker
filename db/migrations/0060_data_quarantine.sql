-- Recreate data_quarantine (dropped by 0059, but the gate and the daily close still write to it).
-- Rejected values are kept here with the reason. Nothing is deleted from the source tables.
CREATE TABLE IF NOT EXISTS data_quarantine (
    id              BIGSERIAL PRIMARY KEY,
    symbol          TEXT NOT NULL,
    security_id     BIGINT REFERENCES securities(id),
    source          TEXT NOT NULL,
    reason          TEXT NOT NULL,
    payload         JSONB,
    quarantined_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed        BOOLEAN NOT NULL DEFAULT false,
    reviewed_at     TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_data_quarantine_open ON data_quarantine (reviewed, quarantined_at DESC);
CREATE INDEX IF NOT EXISTS idx_data_quarantine_security ON data_quarantine (security_id);
